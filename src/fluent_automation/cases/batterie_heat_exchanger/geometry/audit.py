from __future__ import annotations

import hashlib
import json
import shutil
from collections.abc import Callable
from pathlib import Path

from fluent_automation.local_ansys.registry import WorkflowContext, WorkflowResult
from fluent_automation.local_ansys.spaceclaim.config import SpaceClaimConfig
from fluent_automation.local_ansys.spaceclaim.launcher import launch_spaceclaim_script
from fluent_automation.local_ansys.spaceclaim.reports import SpaceClaimLaunchReport

AUDIT_SCRIPT = (
    Path(__file__).resolve().parent / "spaceclaim_scripts" / "audit_geometry.py"
)
VIEW_NAMES = ("trimetric", "front", "right", "top")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_json(path: Path) -> dict[str, object]:
    if not path.is_file() or path.stat().st_size == 0:
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def run_geometry_audit(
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
    copy_hash = sha256_file(source_copy)

    views_root = context.run_root / "artifacts" / "views"
    views_root.mkdir(parents=True, exist_ok=True)
    audit_scdoc = context.run_root / "artifacts" / "audit.scdoc"
    manifest_path = context.run_root / "artifacts" / "geometry_manifest.json"
    candidates_path = context.run_root / "artifacts" / "candidate_openings.json"
    view_paths = {
        name: views_root / f"{name}.png"
        for name in VIEW_NAMES
    }
    script_output = context.run_root / "logs" / "spaceclaim-script.log"
    launch_report = context.run_root / "evidence" / "spaceclaim-launch-report.json"
    request_path = context.run_root / "spaceclaim_request.json"
    request = {
        "schema_version": 1,
        "operation": "geometry_audit",
        "source_path": str(source_copy.resolve()),
        "audit_scdoc_path": str(audit_scdoc.resolve()),
        "manifest_path": str(manifest_path.resolve()),
        "candidates_path": str(candidates_path.resolve()),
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
        script_path=AUDIT_SCRIPT,
        run_root=context.run_root,
        script_output=script_output,
        report_path=launch_report,
        install_roots=context.policy.ansys_install_roots,
    )

    source_hash_after = sha256_file(source)
    manifest = _read_json(manifest_path)
    candidates = _read_json(candidates_path)
    candidate_items = candidates.get("candidates", [])
    if not isinstance(candidate_items, list):
        candidate_items = []
    required_paths = (
        source_copy,
        audit_scdoc,
        manifest_path,
        candidates_path,
        *view_paths.values(),
        script_output,
        launch_report,
    )
    required_evidence = all(
        path.is_file() and path.stat().st_size > 0 for path in required_paths
    )
    body_count = manifest.get("body_count")
    positive_body_count = type(body_count) is int and body_count > 0
    source_unit_is_mm = manifest.get("source_unit") == "mm"
    script_reported_ok = bool(manifest.get("ok")) and not manifest.get("error")
    source_unchanged = (
        source_hash_before == source_hash_after == copy_hash
    )
    views_nonempty = all(
        path.is_file() and path.stat().st_size > 0 for path in view_paths.values()
    )
    ok = all(
        (
            required_evidence,
            positive_body_count,
            source_unit_is_mm,
            script_reported_ok,
            source_unchanged,
            views_nonempty,
        )
    )
    acceptance = {
        "ok": ok,
        "truth_status": "pending_review",
        "ready_for_extraction": False,
        "source_unchanged": source_unchanged,
        "source_sha256": source_hash_before,
        "source_copy_sha256": copy_hash,
        "source_unit_is_mm": source_unit_is_mm,
        "script_reported_ok": script_reported_ok,
        "manifest_body_count": body_count,
        "candidate_opening_count": len(candidate_items),
        "required_views_nonempty": views_nonempty,
        "required_evidence_complete": required_evidence,
    }
    artifacts = {
        "source_copy": str(source_copy),
        "audit_scdoc": str(audit_scdoc),
        "manifest": str(manifest_path),
        "candidate_openings": str(candidates_path),
        **{f"view_{name}": str(path) for name, path in view_paths.items()},
        "script_output": str(script_output),
        "launch_report": str(launch_report),
    }
    return WorkflowResult(ok=ok, acceptance=acceptance, artifacts=artifacts)


__all__ = ["run_geometry_audit", "sha256_file"]
