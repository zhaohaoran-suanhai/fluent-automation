from __future__ import annotations

import json
import math
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

from fluent_automation.cases.car_external_aero.contracts import (
    load_car_geometry_approval,
)
from fluent_automation.cases.car_external_aero.solver import (
    audit_car_solver_setup,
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

EXPECTED_REPORT_DEFINITIONS = frozenset(
    {"drag", "lift", "cd", "cl", "inlet-mass-flow", "outlet-mass-flow"}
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
    data_path = _paired_data_path(case_data)
    if not _nonempty(data_path):
        raise FileNotFoundError(data_path)
    if type(expected_iterations) is not int or expected_iterations != 200:
        raise ValueError("expected_iterations must be exactly 200")
    return data_path


def _field_stats(values: object) -> dict[str, float | int] | None:
    if isinstance(values, Mapping):
        numbers: list[float] = []
        for child in values.values():
            stats = _field_stats(child)
            if stats:
                numbers.extend([float(stats["minimum"]), float(stats["maximum"])])
    elif isinstance(values, Sequence) and not isinstance(values, (str, bytes)):
        try:
            numbers = [float(value) for value in values]
        except (TypeError, ValueError):
            return None
    else:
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


def _report_definition_names(session) -> set[str]:
    definitions = session.solution.report_definitions
    names: set[str] = set()
    for kind in ("flux", "force", "drag", "lift"):
        names.update(getattr(definitions, kind).get_object_names())
    return names


def _read_iteration_state(rp_vars) -> dict[str, object]:
    state: dict[str, object] = {}
    for name in rp_vars.allowed_values():
        if not isinstance(name, str) or "iter" not in name.lower():
            continue
        try:
            state[name] = rp_vars(name)
        except Exception:
            continue
    return state


def _read_monitor_iteration_state(
    monitors,
) -> tuple[int, dict[str, dict[str, int]]]:
    position = -1
    state: dict[str, dict[str, int]] = {}
    for name in monitors.get_monitor_set_names():
        try:
            x_axis, _ = monitors.get_monitor_set_data(name)
            values = [int(value) for value in x_axis]
        except Exception:
            continue
        if not values:
            continue
        state[name] = {
            "count": len(values),
            "first_iteration": values[0],
            "last_iteration": values[-1],
        }
        position = max(position, values[-1])
    return position, state


def reload_acceptance(
    *,
    setup: Mapping[str, object],
    iteration_position: int,
    expected_iterations: int,
    data_valid: bool,
    field_stats: Mapping[str, object],
    report_definitions: set[str],
    launch_connected: bool,
    exit_confirmed: bool,
) -> dict[str, object]:
    setup_exact = setup.get("contract_exact") is True
    iteration_position_ok = (
        iteration_position == expected_iterations == 200
    )
    pressure = field_stats.get("pressure@external-fluid")
    pressure_field_readable = (
        isinstance(pressure, Mapping)
        and type(pressure.get("count")) is int
        and int(pressure["count"]) > 0
    )
    report_definitions_exact = report_definitions == set(
        EXPECTED_REPORT_DEFINITIONS
    )
    ok = all(
        (
            setup_exact,
            iteration_position_ok,
            data_valid,
            pressure_field_readable,
            report_definitions_exact,
            launch_connected,
            exit_confirmed,
        )
    )
    return {
        "ok": ok,
        "ready_for_reload": ok,
        "setup_exact": setup_exact,
        "iteration_position_ok": iteration_position_ok,
        "iteration_position": iteration_position,
        "expected_iterations": expected_iterations,
        "data_valid": data_valid,
        "pressure_field_readable": pressure_field_readable,
        "report_definitions_exact": report_definitions_exact,
        "report_definitions": sorted(report_definitions),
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


def run_car_reload_audit(
    case_data: Path,
    approval_path: Path,
    run_root: Path,
    expected_iterations: int,
) -> dict[str, object]:
    case_data = case_data.resolve()
    approval_path = approval_path.resolve()
    run_root = run_root.resolve()
    data_path = validate_reload_inputs(case_data, expected_iterations)
    approval = load_car_geometry_approval(approval_path)
    evidence = run_root / "evidence"
    launch_report_path = evidence / "launch_report.json"
    audit_path = evidence / "reload-audit.json"
    session = None
    launch_report = None
    setup: dict[str, object] = {}
    iteration_position = -1
    data_valid = False
    field_stats: dict[str, object] = {}
    report_definitions: set[str] = set()
    iteration_state: dict[str, object] = {}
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
            setup = audit_car_solver_setup(session, approval)
            data_valid = bool(session.scheme.scheme_eval("(data-valid?)"))
            pressure = session.fields.solution_variable_data.get_data(
                variable_name="SV_P",
                zone_names=["external-fluid"],
                domain_name="mixture",
            )
            field_stats["pressure@external-fluid"] = _field_stats(
                pressure["external-fluid"]
            )
            report_definitions = _report_definition_names(session)
            iteration_position, iteration_state = (
                _read_monitor_iteration_state(session.monitors)
            )
        except Exception as exc:
            raise JobExecutionError(
                JobStage.ARTIFACT_VALIDATION, str(exc)
            ) from exc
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
            report_definitions=report_definitions,
            launch_connected=bool(launch_report and launch_report.connected),
            exit_confirmed=bool(launch_report and launch_report.exit_confirmed),
        )
        payload: dict[str, object] = {
            "ok": acceptance["ok"],
            "case": str(case_data),
            "data": str(data_path),
            "setup": setup,
            "field_stats": field_stats,
            "report_definitions": sorted(report_definitions),
            "iteration_state": iteration_state,
            "acceptance": acceptance,
            "artifacts": {
                "reload_audit": str(audit_path),
                "launch_report": str(launch_report_path),
            },
        }
        _write_json(audit_path, payload)
        return payload


__all__ = [
    "EXPECTED_REPORT_DEFINITIONS",
    "reload_acceptance",
    "run_car_reload_audit",
    "validate_reload_inputs",
]
