from __future__ import annotations

import json
import math
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

from fluent_automation.local_ansys.config import FluentConfig
from fluent_automation.local_ansys.errors import (
    JobExecutionError,
    JobStage,
    job_stage_errors,
)
from fluent_automation.local_ansys.launcher import (
    close_fluent_session,
    launch_fluent_session,
)

FATAL_TRANSCRIPT_MARKERS = ("divergence", "floating point", "solver error")


def validate_solver_inputs(mesh: Path, iterations: int) -> None:
    if not mesh.name.lower().endswith(".msh.h5"):
        raise ValueError(f"expected a .msh.h5 file: {mesh}")
    if not mesh.is_file() or mesh.stat().st_size <= 0:
        raise FileNotFoundError(mesh)
    if type(iterations) is not int or not 1 <= iterations <= 10:
        raise ValueError("iterations must be an integer from 1 through 10")


def parse_solver_transcript(text: str) -> dict[str, object]:
    number = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
    separator = r"[^\S\r\n]+"
    row = re.compile(
        rf"^[ \t]*(\d+){separator}({number}){separator}({number})"
        rf"{separator}({number}){separator}({number})(?:[^\S\r\n]|$)",
        re.MULTILINE,
    )
    matches = list(row.finditer(text))
    residuals: dict[str, float] = {}
    last_iteration: int | None = None
    if matches:
        values = matches[-1].groups()
        last_iteration = int(values[0])
        residuals = {
            "continuity": float(values[1]),
            "x_velocity": float(values[2]),
            "y_velocity": float(values[3]),
            "z_velocity": float(values[4]),
        }
    lowered = text.lower()
    fatal_markers = [
        marker for marker in FATAL_TRANSCRIPT_MARKERS if marker in lowered
    ]
    mass_flow: dict[str, float] = {}
    for report_name, boundary_name, result_name in (
        ("inlet-mass-flow", "inlet", "inlet_kg_s"),
        ("outlet-mass-flow", "outlet", "outlet_kg_s"),
    ):
        match = re.search(
            rf"^\s*{re.escape(report_name)}\s*$.*?"
            rf"^\s*{re.escape(boundary_name)}\s+({number})\s*$",
            text,
            flags=re.IGNORECASE | re.MULTILINE | re.DOTALL,
        )
        if match:
            mass_flow[result_name] = float(match.group(1))
    return {
        "iteration_count": len(matches),
        "last_iteration": last_iteration,
        "last_residuals": residuals,
        "finite_residuals": bool(residuals)
        and all(math.isfinite(value) for value in residuals.values()),
        "mass_flow": mass_flow,
        "fatal_markers": fatal_markers,
    }


def solver_artifact_paths(run_root: Path, iterations: int) -> dict[str, Path]:
    stem = f"batterie-isothermal-step-{iterations:05d}"
    evidence = run_root / "evidence"
    solver = run_root / "solver"
    return {
        "case": solver / f"{stem}.cas.h5",
        "data": solver / f"{stem}.dat.h5",
        "base": solver / stem,
        "checkpoint": evidence / "solver-checkpoint.json",
        "acceptance": evidence / "acceptance.json",
        "transcript": evidence / "solver-transcript.trn",
        "setup_audit": evidence / "setup-audit.json",
        "mass_flow_audit": evidence / "mass-flow-audit.json",
        "launch_report": evidence / "launch_report.json",
    }


def _nonempty(path: Path) -> bool:
    return path.is_file() and path.stat().st_size > 0


def _write_json(path: Path, payload: object) -> None:
    with job_stage_errors(JobStage.ARTIFACT_VALIDATION):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False, default=str),
            encoding="utf-8",
        )


def _zone_names_by_type(group) -> tuple[list[str], dict[str, str]]:
    names: list[str] = []
    zone_types: dict[str, str] = {}
    for zone_type in group.child_names:
        collection = getattr(group, zone_type)
        try:
            object_names = list(collection.get_object_names())
        except Exception:
            continue
        for name in object_names:
            if name not in zone_types:
                names.append(name)
                zone_types[name] = zone_type
    return names, zone_types


def _setting_value(value):
    return value() if callable(value) else value


def audit_isothermal_setup(session) -> dict[str, object]:
    cell_zone_names, _ = _zone_names_by_type(session.setup.cell_zone_conditions)
    _, boundary_zone_types = _zone_names_by_type(session.setup.boundary_conditions)
    fluid = session.setup.cell_zone_conditions.fluid["fluid"]
    inlet = session.setup.boundary_conditions.velocity_inlet["inlet"]
    outlet = session.setup.boundary_conditions.pressure_outlet["outlet"]
    wall = session.setup.boundary_conditions.wall["wall"]
    wall_state = wall()
    wall_momentum = wall_state.get("momentum", {})
    wall_moving = bool(wall_momentum.get("moving", False))
    wall_shear_bc = str(wall_momentum.get("shear_bc", "")).lower().replace(
        " ", "-"
    )
    return {
        "solver_type": _setting_value(session.setup.general.solver.type),
        "time": _setting_value(session.setup.general.solver.time),
        "material": _setting_value(fluid.material),
        "viscous_model": _setting_value(session.setup.models.viscous.model),
        "energy_enabled": _setting_value(session.setup.models.energy.enabled),
        "cell_zone_names": cell_zone_names,
        "boundary_zone_types": {
            name: boundary_zone_types.get(name)
            for name in ("inlet", "outlet", "wall")
        },
        "inlet_velocity_m_s": _setting_value(inlet.momentum.velocity.value),
        "outlet_gauge_pressure_pa": _setting_value(
            outlet.momentum.gauge_pressure.value
        ),
        "wall_moving": wall_moving,
        "wall_shear_bc": wall_shear_bc,
    }


def configure_isothermal_case(session) -> dict[str, object]:
    session.setup.general.solver.type = "pressure-based"
    session.setup.general.solver.time = "steady"
    session.setup.models.viscous.model = "laminar"
    session.setup.models.energy.enabled = False
    session.setup.materials.database.copy_by_name(
        type="fluid", name="water-liquid"
    )
    session.setup.cell_zone_conditions.fluid["fluid"].material = "water-liquid"
    inlet = session.setup.boundary_conditions.velocity_inlet["inlet"]
    inlet.momentum.velocity.value = 0.05
    outlet = session.setup.boundary_conditions.pressure_outlet["outlet"]
    outlet.momentum.gauge_pressure.value = 0.0
    return audit_isothermal_setup(session)


def _latest_transcript(run_root: Path) -> Path | None:
    candidates = sorted(
        run_root.glob("fluent-*.trn"),
        key=lambda path: path.stat().st_mtime,
    )
    return candidates[-1] if candidates else None


def _report_scalar(values: object, name: str) -> float:
    if not isinstance(values, dict):
        raise TypeError("report computation did not return a mapping")
    value = values[name]
    if isinstance(value, (list, tuple)):
        if not value:
            raise ValueError(f"report {name} returned no values")
        value = value[0]
    return float(value)


def run_batterie_isothermal_solver(
    mesh: Path, run_root: Path, iterations: int
) -> dict[str, object]:
    mesh = mesh.resolve()
    run_root = run_root.resolve()
    validate_solver_inputs(mesh, iterations)
    paths = solver_artifact_paths(run_root, iterations)
    paths["case"].parent.mkdir(parents=True, exist_ok=True)
    paths["checkpoint"].parent.mkdir(parents=True, exist_ok=True)
    result: dict[str, object] = {
        "ok": False,
        "stage": "launch",
        "mesh": str(mesh),
        "iterations": iterations,
        "started_at": datetime.now().isoformat(timespec="seconds"),
    }
    _write_json(paths["checkpoint"], result)

    session = None
    launch_report = None
    setup: dict[str, object] = {}
    mass_flow: dict[str, object] = {}
    initialized = False
    try:
        session, launch_report = launch_fluent_session(
            config=FluentConfig.from_env(),
            mode="solver",
            cwd=run_root,
            ui_mode="no_gui_or_graphics",
            start_timeout=60,
            report_path=paths["launch_report"],
            extra_launch_kwargs={"start_transcript": True},
        )
        result["stage"] = "read-and-check-mesh"
        _write_json(paths["checkpoint"], result)
        try:
            session.file.read_mesh(file_name=mesh.as_posix())
            session.tui.mesh.check()
        except JobExecutionError:
            raise
        except Exception as exc:
            raise JobExecutionError(JobStage.FILE_READ, str(exc)) from exc

        result["stage"] = "configure"
        _write_json(paths["checkpoint"], result)
        try:
            setup = configure_isothermal_case(session)
        except JobExecutionError:
            raise
        except Exception as exc:
            raise JobExecutionError(JobStage.PHYSICS_SETUP, str(exc)) from exc
        _write_json(paths["setup_audit"], setup)

        try:
            report_definitions = session.solution.report_definitions
            report_definitions.flux["inlet-mass-flow"] = {
                "report_type": "flux-massflow",
                "boundaries": ["inlet"],
            }
            report_definitions.flux["outlet-mass-flow"] = {
                "report_type": "flux-massflow",
                "boundaries": ["outlet"],
            }
        except JobExecutionError:
            raise
        except Exception as exc:
            raise JobExecutionError(JobStage.PHYSICS_SETUP, str(exc)) from exc

        result["stage"] = "initialize"
        _write_json(paths["checkpoint"], result)
        try:
            session.tui.solve.initialize.hyb_initialization()
            initialized = True

            result["stage"] = "iterate"
            _write_json(paths["checkpoint"], result)
            session.solution.run_calculation.iterate(iter_count=iterations)
            report_values = report_definitions.compute(
                report_defs=["inlet-mass-flow", "outlet-mass-flow"]
            )
            if isinstance(report_values, dict):
                mass_flow = {
                    "inlet_kg_s": _report_scalar(
                        report_values, "inlet-mass-flow"
                    ),
                    "outlet_kg_s": _report_scalar(
                        report_values, "outlet-mass-flow"
                    ),
                }
        except JobExecutionError:
            raise
        except Exception as exc:
            raise JobExecutionError(JobStage.SOLVER_EXECUTION, str(exc)) from exc

        result["stage"] = "write-case-data"
        _write_json(paths["checkpoint"], result)
        try:
            session.tui.file.write_case_data(paths["base"].as_posix())
        except JobExecutionError:
            raise
        except Exception as exc:
            raise JobExecutionError(JobStage.ARTIFACT_VALIDATION, str(exc)) from exc
    finally:
        if session is not None and launch_report is not None:
            primary_error = sys.exc_info()[1]
            try:
                close_fluent_session(
                    session,
                    launch_report,
                    report_path=paths["launch_report"],
                )
            except Exception:
                if primary_error is None:
                    raise

    with job_stage_errors(JobStage.ARTIFACT_VALIDATION):
        native_transcript = _latest_transcript(run_root)
        transcript_text = ""
        if native_transcript is not None and native_transcript.is_file():
            shutil.copy2(native_transcript, paths["transcript"])
            transcript_text = paths["transcript"].read_text(
                encoding="utf-8", errors="replace"
            )
        transcript = parse_solver_transcript(transcript_text)
        if not mass_flow:
            parsed_mass_flow = transcript.get("mass_flow")
            if isinstance(parsed_mass_flow, dict):
                mass_flow = dict(parsed_mass_flow)
        _write_json(paths["mass_flow_audit"], mass_flow)
        acceptance = solver_acceptance(
            setup=setup,
            transcript=transcript,
            mass_flow=mass_flow,
            initialized=initialized,
            requested_iterations=iterations,
            case_path=paths["case"],
            data_path=paths["data"],
        )
        _write_json(paths["acceptance"], acceptance)
        result.update(
            ok=acceptance["ok"],
            stage="complete" if acceptance["ok"] else "acceptance-failed",
            acceptance=acceptance,
            finished_at=datetime.now().isoformat(timespec="seconds"),
        )
        _write_json(paths["checkpoint"], result)
        return result


def solver_acceptance(
    *,
    setup: dict[str, object],
    transcript: dict[str, object],
    mass_flow: dict[str, object],
    initialized: bool,
    requested_iterations: int,
    case_path: Path,
    data_path: Path,
) -> dict[str, object]:
    exact_setup = all(
        (
            setup.get("solver_type") == "pressure-based",
            setup.get("time") == "steady",
            setup.get("material") == "water-liquid",
            setup.get("viscous_model") == "laminar",
            setup.get("energy_enabled") is False,
            setup.get("cell_zone_names") == ["fluid"],
            setup.get("boundary_zone_types")
            == {
                "inlet": "velocity_inlet",
                "outlet": "pressure_outlet",
                "wall": "wall",
            },
            setup.get("inlet_velocity_m_s") == 0.05,
            setup.get("outlet_gauge_pressure_pa") == 0.0,
            setup.get("wall_moving") is False,
            setup.get("wall_shear_bc") == "no-slip",
        )
    )
    iteration_count_ok = transcript.get("iteration_count") == requested_iterations
    residuals_finite = transcript.get("finite_residuals") is True
    no_fatal_markers = transcript.get("fatal_markers") == []
    try:
        flows = (float(mass_flow["inlet_kg_s"]), float(mass_flow["outlet_kg_s"]))
        mass_flows_finite = all(math.isfinite(value) for value in flows)
    except (KeyError, TypeError, ValueError):
        mass_flows_finite = False
    case_data_nonempty = _nonempty(case_path) and _nonempty(data_path)
    ok = all(
        (
            exact_setup,
            initialized,
            iteration_count_ok,
            residuals_finite,
            mass_flows_finite,
            no_fatal_markers,
            case_data_nonempty,
        )
    )
    return {
        "ok": ok,
        "ready_for_solver_smoke": ok,
        "ready_for_pressure_drop_accuracy": False,
        "ready_for_heat_transfer_accuracy": False,
        "convergence_required": False,
        "exact_setup": exact_setup,
        "initialized": initialized,
        "iteration_count_ok": iteration_count_ok,
        "residuals_finite": residuals_finite,
        "mass_flows_finite": mass_flows_finite,
        "no_fatal_markers": no_fatal_markers,
        "case_data_nonempty": case_data_nonempty,
    }


__all__ = [
    "configure_isothermal_case",
    "audit_isothermal_setup",
    "parse_solver_transcript",
    "run_batterie_isothermal_solver",
    "solver_acceptance",
    "solver_artifact_paths",
    "validate_solver_inputs",
]
