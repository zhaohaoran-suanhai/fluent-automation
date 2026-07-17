from __future__ import annotations

import json
import shutil
from collections.abc import Callable, Mapping
from pathlib import Path

from fluent_automation.cases.car_external_aero.contracts import sha256_file
from fluent_automation.local_ansys.registry import WorkflowContext, WorkflowResult
from fluent_automation.local_ansys.spaceclaim.config import SpaceClaimConfig
from fluent_automation.local_ansys.spaceclaim.launcher import launch_spaceclaim_script
from fluent_automation.local_ansys.spaceclaim.reports import SpaceClaimLaunchReport

AUDIT_SCRIPT = (
    Path(__file__).resolve().parent
    / "spaceclaim_scripts"
    / "audit_geometry.py"
)
VIEW_NAMES = (
    "isometric",
    "front",
    "rear",
    "left",
    "right",
    "top",
    "bottom",
)


def _read_json(path: Path) -> dict[str, object]:
    if not path.is_file() or path.stat().st_size <= 0:
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _positive_int(value: object) -> bool:
    return type(value) is int and value > 0


def _audit_acceptance(
    manifest: Mapping[str, object],
    *,
    source_hash: str,
    copy_hash: str,
    source_hash_after: str,
    required_paths: tuple[Path, ...],
    view_paths: Mapping[str, Path],
    body_view_paths: tuple[Path, ...],
) -> dict[str, object]:
    source_unchanged = source_hash == copy_hash == source_hash_after
    required_evidence = all(
        path.is_file() and path.stat().st_size > 0 for path in required_paths
    )
    views_nonempty = all(
        path.is_file() and path.stat().st_size > 0 for path in view_paths.values()
    )
    body_count = manifest.get("body_count")
    body_views_nonempty = (
        _positive_int(body_count)
        and len(body_view_paths) == body_count
        and all(path.is_file() and path.stat().st_size > 0 for path in body_view_paths)
    )
    source_unit_supported = manifest.get("source_unit") in {"mm", "m"}
    script_reported_ok = all(
        (
            manifest.get("ok") is True,
            manifest.get("api_version") == "V241",
            not manifest.get("error"),
        )
    )
    mechanical_ok = all(
        (
            required_evidence,
            views_nonempty,
            body_views_nonempty,
            source_unchanged,
            source_unit_supported,
            script_reported_ok,
            _positive_int(body_count),
        )
    )
    return {
        "ok": mechanical_ok,
        "truth_status": "pending_review",
        "manual_review_required": True,
        "ready_for_geometry_prepare": False,
        "source_unchanged": source_unchanged,
        "source_sha256": source_hash,
        "source_copy_sha256": copy_hash,
        "source_unit_supported": source_unit_supported,
        "script_reported_ok": script_reported_ok,
        "manifest_body_count": body_count,
        "required_views_nonempty": views_nonempty,
        "required_body_views_nonempty": body_views_nonempty,
        "required_evidence_complete": required_evidence,
    }


def run_geometry_audit(
    context: WorkflowContext,
    *,
    launch_function: Callable[..., SpaceClaimLaunchReport] = launch_spaceclaim_script,
) -> WorkflowResult:
    source = Path(str(context.job.inputs["source_geometry"])).resolve()
    if source.suffix.lower() != ".scdoc":
        raise ValueError("source_geometry must be a .scdoc file")
    if not source.is_file() or source.stat().st_size <= 0:
        raise FileNotFoundError(source)

    source_hash_before = sha256_file(source)
    input_root = context.run_root / "input"
    input_root.mkdir(parents=True, exist_ok=True)
    source_copy = input_root / "source-copy.scdoc"
    shutil.copy2(source, source_copy)
    copy_hash = sha256_file(source_copy)

    artifacts_root = context.run_root / "artifacts"
    views_root = artifacts_root / "views"
    views_root.mkdir(parents=True, exist_ok=True)
    audit_scdoc = artifacts_root / "audit.scdoc"
    manifest_path = artifacts_root / "geometry_manifest.json"
    component_inventory_path = artifacts_root / "component_inventory.json"
    body_views_root = artifacts_root / "body_views"
    body_views_root.mkdir(parents=True, exist_ok=True)
    body_view_manifest_path = artifacts_root / "body_view_manifest.json"
    view_paths = {name: views_root / f"{name}.png" for name in VIEW_NAMES}
    script_output = context.run_root / "logs" / "spaceclaim-script.log"
    launch_report = context.run_root / "evidence" / "spaceclaim-launch-report.json"
    request_path = context.run_root / "spaceclaim_request.json"
    request = {
        "schema_version": 1,
        "operation": "car_geometry_audit",
        "source_path": str(source_copy.resolve()),
        "audit_scdoc_path": str(audit_scdoc.resolve()),
        "manifest_path": str(manifest_path.resolve()),
        "component_inventory_path": str(component_inventory_path.resolve()),
        "body_views_root": str(body_views_root.resolve()),
        "body_view_manifest_path": str(body_view_manifest_path.resolve()),
        "view_paths": {
            name: str(path.resolve()) for name, path in view_paths.items()
        },
    }
    request_path.write_text(
        json.dumps(request, indent=2, ensure_ascii=False),
        encoding="utf-8",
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
    body_view_manifest = _read_json(body_view_manifest_path)
    raw_body_views = body_view_manifest.get("body_views", [])
    body_view_paths = (
        tuple(Path(str(path)) for path in raw_body_views)
        if isinstance(raw_body_views, list)
        else ()
    )
    required_paths = (
        source_copy,
        audit_scdoc,
        manifest_path,
        component_inventory_path,
        body_view_manifest_path,
        *view_paths.values(),
        script_output,
        launch_report,
    )
    acceptance = _audit_acceptance(
        manifest,
        source_hash=source_hash_before,
        copy_hash=copy_hash,
        source_hash_after=source_hash_after,
        required_paths=required_paths,
        view_paths=view_paths,
        body_view_paths=body_view_paths,
    )
    artifacts = {
        "source_copy": str(source_copy),
        "audit_scdoc": str(audit_scdoc),
        "manifest": str(manifest_path),
        "component_inventory": str(component_inventory_path),
        "body_view_manifest": str(body_view_manifest_path),
        **{
            f"body_view_{index:03d}": str(path)
            for index, path in enumerate(body_view_paths, start=1)
        },
        **{f"view_{name}": str(path) for name, path in view_paths.items()},
        "script_output": str(script_output),
        "launch_report": str(launch_report),
    }
    return WorkflowResult(
        ok=bool(acceptance["ok"]),
        acceptance=acceptance,
        artifacts=artifacts,
    )


__all__ = ["AUDIT_SCRIPT", "VIEW_NAMES", "run_geometry_audit"]
