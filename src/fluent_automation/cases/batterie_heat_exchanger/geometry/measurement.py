from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from pathlib import Path

from fluent_automation.cases.batterie_heat_exchanger.geometry.audit import (
    sha256_file,
)
from fluent_automation.cases.batterie_heat_exchanger.geometry.contracts import (
    evaluate_measurement_report,
)
from fluent_automation.local_ansys.registry import WorkflowContext, WorkflowResult
from fluent_automation.local_ansys.spaceclaim.config import SpaceClaimConfig
from fluent_automation.local_ansys.spaceclaim.launcher import launch_spaceclaim_script
from fluent_automation.local_ansys.spaceclaim.reports import SpaceClaimLaunchReport

MEASUREMENT_SCRIPT = (
    Path(__file__).resolve().parent
    / "spaceclaim_scripts"
    / "measure_coil.py"
)
VIEW_NAMES = ("trimetric", "front", "right", "top", "annular_candidates")


def _read_json(path: Path) -> dict[str, object]:
    if not path.is_file() or path.stat().st_size == 0:
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def run_geometry_measurement(
    context: WorkflowContext,
    *,
    launch_function: Callable[..., SpaceClaimLaunchReport] = launch_spaceclaim_script,
) -> WorkflowResult:
    source = Path(str(context.job.inputs["source_geometry"])).resolve()
    source_hash_before = sha256_file(source)
    input_root = context.run_root / "input"
    input_root.mkdir(parents=True, exist_ok=True)
    source_copy = input_root / f"source-copy{source.suffix.lower()}"
    shutil.copy2(source, source_copy)
    source_copy_hash = sha256_file(source_copy)

    artifacts_root = context.run_root / "artifacts"
    views_root = artifacts_root / "views"
    views_root.mkdir(parents=True, exist_ok=True)
    measurement_path = artifacts_root / "coil_measurement.json"
    measurement_scdoc = artifacts_root / "measured-source.scdoc"
    view_paths = {
        name: views_root / f"{name}.png" for name in VIEW_NAMES
    }
    script_output = context.run_root / "logs" / "spaceclaim-script.log"
    launch_report = (
        context.run_root / "evidence" / "spaceclaim-launch-report.json"
    )
    request_path = context.run_root / "spaceclaim_request.json"
    request = {
        "schema_version": 1,
        "operation": "coil_measurement",
        "source_path": str(source_copy.resolve()),
        "source_sha256": source_hash_before,
        "measurement_path": str(measurement_path.resolve()),
        "measurement_scdoc_path": str(measurement_scdoc.resolve()),
        **{
            f"view_{name}_path": str(path.resolve())
            for name, path in view_paths.items()
        },
    }
    request_path.write_text(
        json.dumps(request, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    launch_function(
        config=SpaceClaimConfig.from_env(),
        script_path=MEASUREMENT_SCRIPT,
        run_root=context.run_root,
        script_output=script_output,
        report_path=launch_report,
        install_roots=context.policy.ansys_install_roots,
    )

    source_hash_after = sha256_file(source)
    source_unchanged = (
        source_hash_before == source_hash_after == source_copy_hash
    )
    measurement = _read_json(measurement_path)
    gate = evaluate_measurement_report(measurement)
    required_paths = (
        source_copy,
        measurement_path,
        measurement_scdoc,
        script_output,
        launch_report,
        *view_paths.values(),
    )
    required_evidence_complete = all(
        path.is_file() and path.stat().st_size > 0 for path in required_paths
    )
    ok = all(
        (
            source_unchanged,
            required_evidence_complete,
            gate["evidence_ok"] is True,
        )
    )
    acceptance = {
        "ok": ok,
        **gate,
        "source_unchanged": source_unchanged,
        "source_sha256": source_hash_before,
        "source_copy_sha256": source_copy_hash,
        "required_evidence_complete": required_evidence_complete,
    }
    artifacts = {
        "source_copy": str(source_copy),
        "measurement": str(measurement_path),
        "measurement_scdoc": str(measurement_scdoc),
        "script_output": str(script_output),
        "launch_report": str(launch_report),
        **{f"view_{name}": str(path) for name, path in view_paths.items()},
    }
    return WorkflowResult(ok=ok, acceptance=acceptance, artifacts=artifacts)


__all__ = ["MEASUREMENT_SCRIPT", "run_geometry_measurement"]
