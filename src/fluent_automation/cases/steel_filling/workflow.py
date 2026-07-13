from __future__ import annotations

import json
import traceback
from collections.abc import Sequence
from contextlib import suppress
from datetime import datetime
from pathlib import Path

from fluent_automation.local_ansys.config import FluentConfig
from fluent_automation.local_ansys.launcher import (
    close_fluent_session,
    launch_fluent_session,
)


def _require_suffix(path: Path, suffix: str) -> None:
    if not path.name.lower().endswith(suffix):
        raise ValueError(f"expected a {suffix} file: {path}")


def _paired_data_path(case_data: Path) -> Path:
    return case_data.with_name(f"{case_data.name[:-len('.cas.h5')]}.dat.h5")


def validate_steel_filling_inputs(
    *,
    template_case: Path | None = None,
    mesh: Path | None = None,
    case_data: Path | None = None,
) -> None:
    if case_data is not None:
        _require_suffix(case_data, ".cas.h5")
        if not case_data.is_file():
            raise FileNotFoundError(case_data)
        paired_data = _paired_data_path(case_data)
        if not paired_data.is_file():
            raise FileNotFoundError(paired_data)
        if template_case is not None or mesh is not None:
            raise ValueError("case_data cannot be combined with template_case or mesh")
        return
    if template_case is None or mesh is None:
        raise ValueError("template_case and mesh are both required")
    _require_suffix(template_case, ".cas.h5")
    _require_suffix(mesh, ".msh.h5")
    if not template_case.is_file():
        raise FileNotFoundError(template_case)
    if not mesh.is_file():
        raise FileNotFoundError(mesh)


def patch_empty_fluid_domain(session) -> None:
    """Patch the only physical fluid cell zone to contain no liquid initially."""
    session.solution.initialization.patch.calculate_patch(
        domain="liquid",
        cell_zones=["fluid"],
        registers=[],
        variable="mp",
        reference_frame="Relative to Cell Zone",
        use_custom_field_function=False,
        custom_field_function_name="",
        value=0.0,
    )


def summarize_vof(
    liquid_vof: Sequence[float],
    cell_volume: Sequence[float],
    *,
    tolerance: float = 1.0e-12,
) -> dict[str, float | int]:
    if len(liquid_vof) != len(cell_volume):
        raise ValueError("liquid VOF and cell-volume arrays must have equal length")
    if not liquid_vof:
        raise ValueError("liquid VOF data is empty")
    values = [float(value) for value in liquid_vof]
    volumes = [float(value) for value in cell_volume]
    return {
        "cell_count": len(values),
        "minimum": min(values),
        "maximum": max(values),
        "interface_cell_count": sum(
            tolerance < value < 1.0 - tolerance for value in values
        ),
        "liquid_volume_m3": sum(
            value * volume for value, volume in zip(values, volumes, strict=True)
        ),
    }


def _cell_scalar_values(session, field_name: str) -> list[float]:
    data = session.fields.field_data.get_scalar_field_data(
        field_name=field_name,
        surfaces=["fluid"],
        node_value=False,
    )
    values = data["fluid"] if isinstance(data, dict) else data
    return [float(value) for value in values]


def capture_fluid_vof_snapshot(session) -> dict[str, float | int]:
    return summarize_vof(
        liquid_vof=_cell_scalar_values(session, "liquid-vof"),
        cell_volume=_cell_scalar_values(session, "cell-volume"),
    )


def acceptance_from_snapshots(
    initial: dict[str, float | int],
    step_2: dict[str, float | int],
    step_10: dict[str, float | int],
    *,
    tolerance: float = 1.0e-12,
) -> dict[str, bool]:
    initial_empty = float(initial["maximum"]) <= tolerance
    interface_after_2 = int(step_2["interface_cell_count"]) > 0
    growth_after_2 = (
        float(step_2["liquid_volume_m3"])
        > float(initial["liquid_volume_m3"]) + tolerance
    )
    growth_by_10 = (
        float(step_10["liquid_volume_m3"])
        > float(step_2["liquid_volume_m3"]) + tolerance
    )
    return {
        "initial_domain_empty": initial_empty,
        "interface_after_2_steps": interface_after_2,
        "liquid_volume_increased_after_2_steps": growth_after_2,
        "liquid_volume_increased_by_10_steps": growth_by_10,
        "ok": initial_empty and interface_after_2 and growth_after_2 and growth_by_10,
    }


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )


def _liquid_inlet_volume_fraction(session) -> float:
    inlet = session.setup.boundary_conditions.velocity_inlet["inlet"]()
    return float(inlet["phase"]["liquid"]["multiphase"]["volume_fraction"]["value"])


def solver_artifact_paths(run_root: Path, timestamp: str) -> dict[str, Path]:
    evidence_dir = run_root / "evidence"
    solver_dir = run_root / "solver"
    return {
        "checkpoint": evidence_dir / "solver_checkpoint.json",
        "acceptance": evidence_dir / "acceptance.json",
        "transcript": evidence_dir / "transcripts" / f"solver-{timestamp}.trn",
        "initialized_base": solver_dir / "steel-filling-initialized",
        "step_2_base": solver_dir / "steel-filling-step-00002",
        "step_10_base": solver_dir / "steel-filling-step-00010",
    }


def _launch_solver(cwd: Path, report_path: Path | None = None):
    return launch_fluent_session(
        config=FluentConfig.from_env(),
        mode="solver",
        cwd=cwd,
        ui_mode="no_gui_or_graphics",
        start_timeout=60,
        report_path=report_path,
    )


def run_steel_filling_solver(
    template_case: Path,
    mesh: Path,
    run_root: Path,
    iterations: int = 20,
) -> int:
    template_case = template_case.resolve()
    mesh = mesh.resolve()
    run_root = run_root.resolve()
    paths = solver_artifact_paths(run_root, f"{datetime.now():%Y%m%d_%H%M%S}")
    checkpoint = paths["checkpoint"]
    acceptance_path = paths["acceptance"]
    transcript = paths["transcript"]
    result: dict[str, object] = {
        "ok": False,
        "stage": "launch",
        "template_case": str(template_case),
        "mesh": str(mesh),
        "time_step_size_s": 0.001,
        "iterations_per_step": iterations,
        "started_at": datetime.now().isoformat(timespec="seconds"),
    }
    _write_json(checkpoint, result)

    session = None
    launch_report = None
    launch_report_path = run_root / "evidence" / "launch_report.json"
    transcript_started = False
    try:
        validate_steel_filling_inputs(template_case=template_case, mesh=mesh)
        if type(iterations) is not int or iterations <= 0:
            raise ValueError("iterations must be a positive integer")
        paths["initialized_base"].parent.mkdir(parents=True, exist_ok=True)
        transcript.parent.mkdir(parents=True, exist_ok=True)

        session, launch_report = _launch_solver(run_root, launch_report_path)
        result["launch_kwargs"] = launch_report.launch_kwargs
        session.tui.file.start_transcript(transcript.as_posix())
        transcript_started = True

        result["stage"] = "read-template-and-replace-mesh"
        _write_json(checkpoint, result)
        session.tui.file.read_case(template_case.as_posix())
        session.tui.file.replace_mesh(mesh.as_posix())
        session.tui.mesh.check()

        inlet_liquid_vof = _liquid_inlet_volume_fraction(session)
        result["inlet_liquid_volume_fraction"] = inlet_liquid_vof
        if abs(inlet_liquid_vof - 1.0) > 1.0e-12:
            raise RuntimeError(
                f"inlet liquid volume fraction must be 1, got {inlet_liquid_vof}"
            )

        result["stage"] = "hybrid-initialize-and-patch"
        _write_json(checkpoint, result)
        session.tui.solve.initialize.hyb_initialization()
        patch_empty_fluid_domain(session)
        initial = capture_fluid_vof_snapshot(session)
        result["initial"] = initial
        if float(initial["maximum"]) > 1.0e-12:
            raise RuntimeError(f"initial fluid domain is not empty of liquid: {initial}")

        session.solution.run_calculation.transient_controls.time_step_size = 0.001
        session.solution.run_calculation.transient_controls.max_iter_per_time_step = iterations
        session.tui.file.write_case_data(paths["initialized_base"].as_posix())

        result["stage"] = "run-2-steps"
        _write_json(checkpoint, result)
        session.tui.solve.dual_time_iterate(2, iterations)
        step_2 = capture_fluid_vof_snapshot(session)
        result["step_2"] = step_2
        if int(step_2["interface_cell_count"]) <= 0:
            raise RuntimeError(f"no liquid interface after 2 steps: {step_2}")
        if float(step_2["liquid_volume_m3"]) <= float(initial["liquid_volume_m3"]):
            raise RuntimeError(f"liquid volume did not increase after 2 steps: {step_2}")
        session.tui.file.write_case_data(paths["step_2_base"].as_posix())

        result["stage"] = "run-to-10-steps"
        _write_json(checkpoint, result)
        session.tui.solve.dual_time_iterate(8, iterations)
        step_10 = capture_fluid_vof_snapshot(session)
        result["step_10"] = step_10
        acceptance = acceptance_from_snapshots(initial, step_2, step_10)
        acceptance.update(
            snapshots={"initial": initial, "step_2": step_2, "step_10": step_10},
            inlet_liquid_volume_fraction=inlet_liquid_vof,
            time_step_size_s=0.001,
            iterations_per_step=iterations,
        )
        _write_json(acceptance_path, acceptance)
        if not acceptance["ok"]:
            raise RuntimeError(f"corrected filling acceptance failed: {acceptance}")

        final_base = paths["step_10_base"]
        session.tui.file.write_case_data(final_base.as_posix())
        result.update(
            ok=True,
            stage="complete",
            acceptance=str(acceptance_path),
            output_case=str(final_base.with_suffix(".cas.h5")),
            output_data=str(final_base.with_suffix(".dat.h5")),
            finished_at=datetime.now().isoformat(timespec="seconds"),
        )
        _write_json(checkpoint, result)
        return 0
    except Exception as exc:
        result.update(
            ok=False,
            error=f"{type(exc).__name__}: {exc}",
            traceback=traceback.format_exc(),
            finished_at=datetime.now().isoformat(timespec="seconds"),
        )
        _write_json(checkpoint, result)
        return 1
    finally:
        if session is not None:
            if transcript_started:
                with suppress(Exception):
                    session.tui.file.stop_transcript()
            if launch_report is not None:
                with suppress(Exception):
                    close_fluent_session(
                        session, launch_report, report_path=launch_report_path
                    )


def _stats(values) -> dict[str, float | int] | None:
    try:
        numbers = [float(value) for value in values]
    except (TypeError, ValueError):
        return None
    if not numbers:
        return None
    return {"count": len(numbers), "minimum": min(numbers), "maximum": max(numbers)}


def reload_audit_acceptance(
    *,
    multiphase: object,
    inlet_liquid_vof: float,
    phase_fields: Sequence[str],
    field_stats: dict[str, object],
) -> dict[str, bool]:
    multiphase_values = multiphase if isinstance(multiphase, dict) else {}
    vof_model_enabled = multiphase_values.get("models") == "vof"
    two_phases = multiphase_values.get("number_of_phases") == 2
    inlet_liquid_vof_is_one = abs(inlet_liquid_vof - 1.0) <= 1.0e-12
    liquid_stats = field_stats.get("liquid-vof@fluid")
    liquid_vof_field_readable = "liquid-vof" in phase_fields and bool(liquid_stats)
    return {
        "vof_model_enabled": vof_model_enabled,
        "two_phases": two_phases,
        "inlet_liquid_vof_is_one": inlet_liquid_vof_is_one,
        "liquid_vof_field_readable": liquid_vof_field_readable,
        "ok": (
            vof_model_enabled
            and two_phases
            and inlet_liquid_vof_is_one
            and liquid_vof_field_readable
        ),
    }


def audit_steel_filling_result(case_data: Path, output: Path) -> dict[str, object]:
    case_data = case_data.resolve()
    output = output.resolve()
    validate_steel_filling_inputs(case_data=case_data)
    launch_report_path = output.with_name(f"{output.stem}_launch_report.json")
    session, launch_report = _launch_solver(output.parent, launch_report_path)
    try:
        session.tui.file.read_case_data(case_data.as_posix())
        inlet = session.setup.boundary_conditions.velocity_inlet["inlet"]()
        inlet_vof = float(
            inlet["phase"]["liquid"]["multiphase"]["volume_fraction"]["value"]
        )
        models = {
            "multiphase": session.setup.models.multiphase(),
            "viscous": session.setup.models.viscous(),
        }
        fields = session.fields.field_info.get_scalar_fields_info()
        surfaces = session.fields.field_info.get_surfaces_info()
        phase_fields = [
            name
            for name in fields
            if "volume-fraction" in name.lower() or "vof" in name.lower()
        ]
        field_stats: dict[str, object] = {}
        for field in phase_fields:
            for surface in ("fluid", "inlet", "outlet", "wall_in"):
                if surface not in surfaces:
                    continue
                with suppress(Exception):
                    data = session.fields.field_data.get_scalar_field_data(
                        field_name=field,
                        surfaces=[surface],
                        node_value=False,
                    )
                    values = data[surface] if isinstance(data, dict) else data
                    field_stats[f"{field}@{surface}"] = _stats(values)
        acceptance = reload_audit_acceptance(
            multiphase=models["multiphase"],
            inlet_liquid_vof=inlet_vof,
            phase_fields=phase_fields,
            field_stats=field_stats,
        )
        payload: dict[str, object] = {
            **acceptance,
            "models": models,
            "inlet": inlet,
            "inlet_liquid_volume_fraction": inlet_vof,
            "phase_fields": phase_fields,
            "field_stats": field_stats,
            "surface_names": sorted(surfaces),
        }
        _write_json(output, payload)
        return payload
    finally:
        with suppress(Exception):
            close_fluent_session(session, launch_report, report_path=launch_report_path)
