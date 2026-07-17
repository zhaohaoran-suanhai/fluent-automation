from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

from fluent_automation.local_ansys.registry import (
    WorkflowContext,
    WorkflowRegistry,
    WorkflowResult,
    WorkflowSpec,
)
from fluent_automation.local_ansys.spaceclaim.config import SpaceClaimConfig
from fluent_automation.local_ansys.spaceclaim.launcher import launch_spaceclaim_script
from fluent_automation.local_ansys.spaceclaim.reports import SpaceClaimLaunchReport

DOCTOR_SCRIPT = Path(__file__).resolve().parent / "scripts" / "doctor.py"
GEOMETRY_OPS_DOCTOR_SCRIPT = (
    Path(__file__).resolve().parent / "scripts" / "geometry_ops_doctor.py"
)
GEOMETRY_OPS_CHECKS = frozenset(
    {
        "create_body",
        "measure_circle",
        "measure_cylinder",
        "measure_distance",
        "selection",
        "named_selection",
        "save_snapshot",
        "reload_snapshot",
    }
)
PREPROCESS_DOCTOR_SCRIPT = (
    Path(__file__).resolve().parent / "scripts" / "preprocess_doctor.py"
)
PREPROCESS_CHECKS = frozenset(
    {
        "create_hollow_tube",
        "measure_hollow_tube",
        "stitch_problem_probe",
        "fill_caps",
        "volume_extract",
        "name_boundaries",
        "save_snapshot",
        "reload_snapshot",
        "point_containment",
    }
)
SWEEP_DOCTOR_SCRIPT = (
    Path(__file__).resolve().parent / "scripts" / "sweep_doctor.py"
)
SWEEP_CHECKS = frozenset(
    {
        "create_profile",
        "create_trajectory",
        "sweep_composite_path",
        "measure_swept_body",
        "name_boundaries",
        "save_snapshot",
        "reload_snapshot",
        "point_containment",
    }
)


def run_spaceclaim_doctor(
    context: WorkflowContext,
    *,
    launch_function: Callable[..., SpaceClaimLaunchReport] = launch_spaceclaim_script,
) -> WorkflowResult:
    result_path = context.run_root / "artifacts" / "spaceclaim-doctor.json"
    script_output = context.run_root / "logs" / "spaceclaim-script.log"
    launch_report = context.run_root / "evidence" / "spaceclaim-launch-report.json"
    request_path = context.run_root / "spaceclaim_request.json"
    request_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "operation": "doctor",
                "result_path": str(result_path.resolve()),
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    launch_function(
        config=SpaceClaimConfig.from_env(),
        script_path=DOCTOR_SCRIPT,
        run_root=context.run_root,
        script_output=script_output,
        report_path=launch_report,
        install_roots=context.policy.ansys_install_roots,
    )
    result = json.loads(result_path.read_text(encoding="utf-8"))
    ok = bool(result.get("ok")) and result.get("api_version") == "V241"
    acceptance = {
        "ok": ok,
        "api_version": result.get("api_version"),
        "application_version": result.get("application_version"),
    }
    return WorkflowResult(
        ok=ok,
        acceptance=acceptance,
        artifacts={
            "doctor": str(result_path),
            "launch_report": str(launch_report),
            "script_output": str(script_output),
        },
    )


def run_spaceclaim_geometry_ops_doctor(
    context: WorkflowContext,
    *,
    launch_function: Callable[..., SpaceClaimLaunchReport] = launch_spaceclaim_script,
) -> WorkflowResult:
    result_path = (
        context.run_root
        / "artifacts"
        / "spaceclaim-geometry-ops-doctor.json"
    )
    scdoc_path = (
        context.run_root
        / "artifacts"
        / "spaceclaim-geometry-ops-doctor.scdoc"
    )
    script_output = context.run_root / "logs" / "spaceclaim-script.log"
    launch_report = (
        context.run_root / "evidence" / "spaceclaim-launch-report.json"
    )
    request_path = context.run_root / "spaceclaim_request.json"
    request_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "operation": "geometry_ops_doctor",
                "result_path": str(result_path.resolve()),
                "scdoc_path": str(scdoc_path.resolve()),
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    launch_function(
        config=SpaceClaimConfig.from_env(),
        script_path=GEOMETRY_OPS_DOCTOR_SCRIPT,
        run_root=context.run_root,
        script_output=script_output,
        report_path=launch_report,
        install_roots=context.policy.ansys_install_roots,
    )
    result = json.loads(result_path.read_text(encoding="utf-8"))
    checks = result.get("checks")
    checks = checks if isinstance(checks, dict) else {}
    exact_checks = set(checks) == GEOMETRY_OPS_CHECKS
    checks_passed = sum(value is True for value in checks.values())
    scdoc_nonempty = scdoc_path.is_file() and scdoc_path.stat().st_size > 0
    ok = all(
        (
            result.get("ok") is True,
            result.get("api_version") == "V241",
            exact_checks,
            checks_passed == len(GEOMETRY_OPS_CHECKS),
            scdoc_nonempty,
        )
    )
    acceptance = {
        "ok": ok,
        "api_version": result.get("api_version"),
        "checks_passed": checks_passed,
        "checks_total": len(GEOMETRY_OPS_CHECKS),
    }
    return WorkflowResult(
        ok=ok,
        acceptance=acceptance,
        artifacts={
            "doctor": str(result_path),
            "scdoc": str(scdoc_path),
            "launch_report": str(launch_report),
            "script_output": str(script_output),
        },
    )


def run_spaceclaim_preprocess_doctor(
    context: WorkflowContext,
    *,
    launch_function: Callable[..., SpaceClaimLaunchReport] = launch_spaceclaim_script,
) -> WorkflowResult:
    result_path = (
        context.run_root / "artifacts" / "spaceclaim-preprocess-doctor.json"
    )
    scdoc_path = (
        context.run_root / "artifacts" / "spaceclaim-preprocess-doctor.scdoc"
    )
    script_output = context.run_root / "logs" / "spaceclaim-script.log"
    launch_report = context.run_root / "evidence" / "spaceclaim-launch-report.json"
    request_path = context.run_root / "spaceclaim_request.json"
    request_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "operation": "preprocess_doctor",
                "result_path": str(result_path.resolve()),
                "scdoc_path": str(scdoc_path.resolve()),
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    launch_function(
        config=SpaceClaimConfig.from_env(),
        script_path=PREPROCESS_DOCTOR_SCRIPT,
        run_root=context.run_root,
        script_output=script_output,
        report_path=launch_report,
        install_roots=context.policy.ansys_install_roots,
    )
    result = json.loads(result_path.read_text(encoding="utf-8"))
    checks = result.get("checks")
    checks = checks if isinstance(checks, dict) else {}
    exact_checks = set(checks) == PREPROCESS_CHECKS
    checks_passed = sum(value is True for value in checks.values())
    scdoc_nonempty = scdoc_path.is_file() and scdoc_path.stat().st_size > 0
    ok = all(
        (
            result.get("ok") is True,
            result.get("api_version") == "V241",
            exact_checks,
            checks_passed == len(PREPROCESS_CHECKS),
            scdoc_nonempty,
        )
    )
    acceptance = {
        "ok": ok,
        "api_version": result.get("api_version"),
        "checks_passed": checks_passed,
        "checks_total": len(PREPROCESS_CHECKS),
    }
    return WorkflowResult(
        ok=ok,
        acceptance=acceptance,
        artifacts={
            "doctor": str(result_path),
            "scdoc": str(scdoc_path),
            "launch_report": str(launch_report),
            "script_output": str(script_output),
        },
    )


def run_spaceclaim_sweep_doctor(
    context: WorkflowContext,
    *,
    launch_function: Callable[..., SpaceClaimLaunchReport] = launch_spaceclaim_script,
) -> WorkflowResult:
    result_path = (
        context.run_root / "artifacts" / "spaceclaim-sweep-doctor.json"
    )
    scdoc_path = (
        context.run_root / "artifacts" / "spaceclaim-sweep-doctor.scdoc"
    )
    script_output = context.run_root / "logs" / "spaceclaim-script.log"
    launch_report = context.run_root / "evidence" / "spaceclaim-launch-report.json"
    request_path = context.run_root / "spaceclaim_request.json"
    request_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "operation": "sweep_doctor",
                "result_path": str(result_path.resolve()),
                "scdoc_path": str(scdoc_path.resolve()),
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    launch_function(
        config=SpaceClaimConfig.from_env(),
        script_path=SWEEP_DOCTOR_SCRIPT,
        run_root=context.run_root,
        script_output=script_output,
        report_path=launch_report,
        install_roots=context.policy.ansys_install_roots,
    )
    result = json.loads(result_path.read_text(encoding="utf-8"))
    checks = result.get("checks")
    checks = checks if isinstance(checks, dict) else {}
    exact_checks = set(checks) == SWEEP_CHECKS
    checks_passed = sum(value is True for value in checks.values())
    scdoc_nonempty = scdoc_path.is_file() and scdoc_path.stat().st_size > 0
    ok = all(
        (
            result.get("ok") is True,
            result.get("api_version") == "V241",
            exact_checks,
            checks_passed == len(SWEEP_CHECKS),
            scdoc_nonempty,
        )
    )
    acceptance = {
        "ok": ok,
        "api_version": result.get("api_version"),
        "checks_passed": checks_passed,
        "checks_total": len(SWEEP_CHECKS),
    }
    return WorkflowResult(
        ok=ok,
        acceptance=acceptance,
        artifacts={
            "doctor": str(result_path),
            "scdoc": str(scdoc_path),
            "launch_report": str(launch_report),
            "script_output": str(script_output),
        },
    )


def register_spaceclaim_workflows(registry: WorkflowRegistry) -> None:
    registry.register(
        WorkflowSpec(
            name="doctor.spaceclaim",
            application="spaceclaim",
            mode="batch",
            input_fields=frozenset(),
            parameter_fields=frozenset(),
            handler=run_spaceclaim_doctor,
        )
    )
    registry.register(
        WorkflowSpec(
            name="doctor.spaceclaim.geometry_ops",
            application="spaceclaim",
            mode="batch",
            input_fields=frozenset(),
            parameter_fields=frozenset(),
            handler=run_spaceclaim_geometry_ops_doctor,
        )
    )
    registry.register(
        WorkflowSpec(
            name="doctor.spaceclaim.preprocess",
            application="spaceclaim",
            mode="batch",
            input_fields=frozenset(),
            parameter_fields=frozenset(),
            handler=run_spaceclaim_preprocess_doctor,
        )
    )
    registry.register(
        WorkflowSpec(
            name="doctor.spaceclaim.sweep",
            application="spaceclaim",
            mode="batch",
            input_fields=frozenset(),
            parameter_fields=frozenset(),
            handler=run_spaceclaim_sweep_doctor,
        )
    )


__all__ = [
    "GEOMETRY_OPS_DOCTOR_SCRIPT",
    "PREPROCESS_CHECKS",
    "PREPROCESS_DOCTOR_SCRIPT",
    "SWEEP_CHECKS",
    "SWEEP_DOCTOR_SCRIPT",
    "register_spaceclaim_workflows",
    "run_spaceclaim_doctor",
    "run_spaceclaim_geometry_ops_doctor",
    "run_spaceclaim_preprocess_doctor",
    "run_spaceclaim_sweep_doctor",
]
