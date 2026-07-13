from __future__ import annotations

import argparse
import json
import traceback
from collections.abc import Sequence
from contextlib import suppress
from datetime import datetime
from pathlib import Path

from fluent_automation.config import FluentConfig
from fluent_automation.runtime.launcher import close_fluent_session, launch_fluent_session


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
    return float(
        inlet["phase"]["liquid"]["multiphase"]["volume_fraction"]["value"]
    )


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


def _launch_solver(report_path: Path | None = None):
    config = FluentConfig.from_env()
    return launch_fluent_session(
        config=config,
        mode="solver",
        cwd=Path.cwd(),
        ui_mode="no_gui_or_graphics",
        start_timeout=60,
        report_path=report_path,
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run the validated steel-filling workflow with staged VOF gates."
    )
    parser.add_argument("--template-case", type=Path, required=True)
    parser.add_argument("--mesh", type=Path, required=True)
    parser.add_argument("--run-root", type=Path, required=True)
    parser.add_argument("--iterations", type=int, default=20)
    args = parser.parse_args()

    template_case = args.template_case.resolve()
    mesh = args.mesh.resolve()
    run_root = args.run_root.resolve()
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
        "iterations_per_step": args.iterations,
        "started_at": datetime.now().isoformat(timespec="seconds"),
    }
    _write_json(checkpoint, result)

    session = None
    launch_report = None
    launch_report_path = run_root / "evidence" / "launch_report.json"
    transcript_started = False
    try:
        if not template_case.is_file():
            raise FileNotFoundError(template_case)
        if not mesh.is_file():
            raise FileNotFoundError(mesh)
        paths["initialized_base"].parent.mkdir(parents=True, exist_ok=True)
        transcript.parent.mkdir(parents=True, exist_ok=True)

        session, launch_report = _launch_solver(launch_report_path)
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
        session.solution.run_calculation.transient_controls.max_iter_per_time_step = (
            args.iterations
        )
        session.tui.file.write_case_data(paths["initialized_base"].as_posix())

        result["stage"] = "run-2-steps"
        _write_json(checkpoint, result)
        session.tui.solve.dual_time_iterate(2, args.iterations)
        step_2 = capture_fluid_vof_snapshot(session)
        result["step_2"] = step_2
        if int(step_2["interface_cell_count"]) <= 0:
            raise RuntimeError(f"no liquid interface after 2 steps: {step_2}")
        if float(step_2["liquid_volume_m3"]) <= float(initial["liquid_volume_m3"]):
            raise RuntimeError(f"liquid volume did not increase after 2 steps: {step_2}")
        session.tui.file.write_case_data(paths["step_2_base"].as_posix())

        result["stage"] = "run-to-10-steps"
        _write_json(checkpoint, result)
        session.tui.solve.dual_time_iterate(8, args.iterations)
        step_10 = capture_fluid_vof_snapshot(session)
        result["step_10"] = step_10
        acceptance = acceptance_from_snapshots(initial, step_2, step_10)
        acceptance.update(
            snapshots={"initial": initial, "step_2": step_2, "step_10": step_10},
            inlet_liquid_volume_fraction=inlet_liquid_vof,
            time_step_size_s=0.001,
            iterations_per_step=args.iterations,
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


if __name__ == "__main__":
    raise SystemExit(main())
