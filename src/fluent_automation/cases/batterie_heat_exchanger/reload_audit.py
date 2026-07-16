from __future__ import annotations

import json
import math
import sys
from pathlib import Path

from fluent_automation.cases.batterie_heat_exchanger.solver import (
    audit_isothermal_setup,
)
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


def _nonempty(path: Path) -> bool:
    return path.is_file() and path.stat().st_size > 0


def _paired_data_path(case_data: Path) -> Path:
    return case_data.with_name(f"{case_data.name[:-7]}.dat.h5")


def validate_reload_inputs(case_data: Path, expected_iterations: int) -> Path:
    case_data = case_data.resolve()
    if not case_data.name.lower().endswith(".cas.h5"):
        raise ValueError(f"expected a .cas.h5 file: {case_data}")
    if not _nonempty(case_data):
        raise FileNotFoundError(case_data)
    data = _paired_data_path(case_data)
    if not _nonempty(data):
        raise FileNotFoundError(data)
    if type(expected_iterations) is not int or not 1 <= expected_iterations <= 10:
        raise ValueError("expected_iterations must be an integer from 1 through 10")
    return data


def _stats(values: object) -> dict[str, float | int] | None:
    try:
        numbers = [float(value) for value in values]  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if not numbers or not all(math.isfinite(value) for value in numbers):
        return None
    return {
        "count": len(numbers),
        "minimum": min(numbers),
        "maximum": max(numbers),
    }


def _exact_setup(setup: dict[str, object]) -> bool:
    return all(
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


def reload_acceptance(
    *,
    setup: dict[str, object],
    iteration_position: int,
    expected_iterations: int,
    data_valid: bool,
    field_stats: dict[str, object],
    launch_connected: bool,
    exit_confirmed: bool,
) -> dict[str, object]:
    exact_setup = _exact_setup(setup)
    iteration_position_ok = iteration_position == expected_iterations
    pressure_field_readable = bool(field_stats.get("pressure@fluid"))
    ok = all(
        (
            exact_setup,
            iteration_position_ok,
            data_valid,
            pressure_field_readable,
            launch_connected,
            exit_confirmed,
        )
    )
    return {
        "ok": ok,
        "ready_for_reload": ok,
        "exact_setup": exact_setup,
        "iteration_position_ok": iteration_position_ok,
        "iteration_position": iteration_position,
        "expected_iterations": expected_iterations,
        "data_valid": data_valid,
        "pressure_field_readable": pressure_field_readable,
        "launch_connected": launch_connected,
        "exit_confirmed": exit_confirmed,
    }


def _write_json(path: Path, payload: object) -> None:
    with job_stage_errors(JobStage.ARTIFACT_VALIDATION):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False, default=str),
            encoding="utf-8",
        )


def run_batterie_reload_audit(
    case_data: Path, run_root: Path, expected_iterations: int
) -> dict[str, object]:
    case_data = case_data.resolve()
    run_root = run_root.resolve()
    data_path = validate_reload_inputs(case_data, expected_iterations)
    evidence = run_root / "evidence"
    launch_report_path = evidence / "launch_report.json"
    audit_path = evidence / "reload-audit.json"
    session = None
    launch_report = None
    setup: dict[str, object] = {}
    iteration_position = -1
    data_valid = False
    field_stats: dict[str, object] = {}
    try:
        session, launch_report = launch_fluent_session(
            config=FluentConfig.from_env(),
            mode="solver",
            cwd=run_root,
            ui_mode="no_gui_or_graphics",
            start_timeout=60,
            report_path=launch_report_path,
        )
        try:
            session.file.read_case_data(file_name=case_data.as_posix())
        except Exception as exc:
            raise JobExecutionError(JobStage.FILE_READ, str(exc)) from exc
        try:
            setup = audit_isothermal_setup(session)
            iteration_position = int(session.rp_vars("number-of-iterations"))
            data_valid = bool(session.scheme.scheme_eval("(data-valid?)"))
            data = session.fields.solution_variable_data.get_data(
                variable_name="SV_P",
                zone_names=["fluid"],
                domain_name="mixture",
            )
            field_stats["pressure@fluid"] = _stats(data["fluid"])
        except Exception as exc:
            raise JobExecutionError(JobStage.ARTIFACT_VALIDATION, str(exc)) from exc
    finally:
        if session is not None and launch_report is not None:
            primary_error = sys.exc_info()[1]
            try:
                close_fluent_session(
                    session, launch_report, report_path=launch_report_path
                )
            except Exception:
                if primary_error is None:
                    raise

    with job_stage_errors(JobStage.ARTIFACT_VALIDATION):
        acceptance = reload_acceptance(
            setup=setup,
            iteration_position=iteration_position,
            expected_iterations=expected_iterations,
            data_valid=data_valid,
            field_stats=field_stats,
            launch_connected=bool(launch_report and launch_report.connected),
            exit_confirmed=bool(launch_report and launch_report.exit_confirmed),
        )
        payload: dict[str, object] = {
            "ok": acceptance["ok"],
            "case": str(case_data),
            "data": str(data_path),
            "setup": setup,
            "field_stats": field_stats,
            "acceptance": acceptance,
        }
        _write_json(audit_path, payload)
        return payload


__all__ = [
    "audit_isothermal_setup",
    "reload_acceptance",
    "run_batterie_reload_audit",
    "validate_reload_inputs",
]
