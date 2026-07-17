import json
from pathlib import Path

import pytest

from fluent_automation.cases.batterie_heat_exchanger.geometry.audit import (
    AUDIT_SCRIPT,
    run_geometry_audit,
    sha256_file,
)
from fluent_automation.local_ansys.job_schema import AnsysJob
from fluent_automation.local_ansys.policy import RunnerPolicy
from fluent_automation.local_ansys.registry import WorkflowContext
from fluent_automation.local_ansys.spaceclaim.reports import (
    SpaceClaimLaunchReport,
)

VIEW_KEYS = ("view_trimetric_path", "view_front_path", "view_right_path", "view_top_path")


def test_v241_audit_script_has_fixed_read_only_contract() -> None:
    source = AUDIT_SCRIPT.read_text(encoding="utf-8")

    assert source.startswith("# Python Script, API Version = V241")
    for required in (
        "spaceclaim_request.json",
        "os.getcwd()",
        "Document.Open",
        "SaveAsSnapshot",
        "Window.ActiveWindow",
        "ZoomExtents",
        "window.Export",
        'request["source_path"]',
        'request["manifest_path"]',
        'request["candidates_path"]',
        'getattr(parent, "Name", None)',
        "MajorReleaseNumber",
        "MinorReleaseNumber",
        "ServicePack",
    ):
        assert required in source
    for forbidden in (
        "subprocess",
        "os.system",
        "exec(",
        "eval(",
        "CheckLicense",
        "ANSYSLMD",
        "source_path], \"w\"",
    ):
        assert forbidden not in source


def make_context(tmp_path: Path, suffix: str = ".stp") -> tuple[WorkflowContext, Path]:
    install_root = tmp_path / "ANSYS Inc"
    install_root.mkdir()
    input_root = tmp_path / "inputs"
    input_root.mkdir()
    source = input_root / f"Batterie circ Ø400 200ht{suffix}"
    source.write_bytes(b"ISO-10303-21;\nEND-ISO-10303-21;")
    output_root = tmp_path / "results"
    output_root.mkdir()
    run_root = output_root / "audit"
    for directory in (run_root, run_root / "logs", run_root / "artifacts", run_root / "evidence"):
        directory.mkdir()
    job = AnsysJob(
        schema_version=1,
        application="spaceclaim",
        mode="batch",
        workflow="batterie_heat_exchanger.geometry_audit",
        inputs={"source_geometry": str(source)},
        output_root=run_root,
        parameters={},
    )
    policy = RunnerPolicy(
        ansys_install_roots=(install_root,),
        input_roots=(input_root,),
        output_root=output_root,
        max_concurrent_jobs=1,
        process_exit_grace_seconds=1,
        allow_owned_process_cleanup=True,
    )
    return WorkflowContext(job=job, policy=policy, run_root=run_root), source


def write_fake_audit_artifacts(request: dict[str, object]) -> None:
    Path(str(request["audit_scdoc_path"])).write_bytes(b"SCDOC")
    Path(str(request["manifest_path"])).write_text(
        json.dumps(
            {
                "ok": True,
                "source_unit": "mm",
                "body_count": 7,
                "component_count": 2,
                "face_count": 42,
                "edge_count": 84,
                "surface_type_counts": {"Plane": 2, "Cylinder": 40},
            }
        ),
        encoding="utf-8",
    )
    Path(str(request["candidates_path"])).write_text(
        json.dumps({"candidates": [{"candidate_id": "opening-001"}]}),
        encoding="utf-8",
    )
    for key in VIEW_KEYS:
        Path(str(request[key])).write_bytes(b"PNG")


def successful_fake_launcher(context: WorkflowContext):
    def fake_launch(**kwargs):
        request = json.loads(
            (context.run_root / "spaceclaim_request.json").read_text(encoding="utf-8")
        )
        write_fake_audit_artifacts(request)
        kwargs["script_output"].write_text("audit complete", encoding="utf-8")
        report = SpaceClaimLaunchReport(return_code=0, exit_confirmed=True)
        report.write(kwargs["report_path"])
        return report

    return fake_launch


def test_sha256_file_is_stable(tmp_path: Path) -> None:
    source = tmp_path / "source.step"
    source.write_bytes(b"geometry")

    assert sha256_file(source) == sha256_file(source)
    assert len(sha256_file(source)) == 64


def test_geometry_audit_copies_source_and_remains_pending_review(tmp_path: Path) -> None:
    context, source = make_context(tmp_path)
    original_hash = sha256_file(source)

    result = run_geometry_audit(
        context, launch_function=successful_fake_launcher(context)
    )

    request = json.loads(
        (context.run_root / "spaceclaim_request.json").read_text(encoding="utf-8")
    )
    source_copy = Path(str(request["source_path"]))
    assert source_copy.parent == context.run_root / "input"
    assert source_copy.read_bytes() == source.read_bytes()
    assert sha256_file(source) == original_hash
    assert result.ok is True
    assert result.acceptance["truth_status"] == "pending_review"
    assert result.acceptance["ready_for_extraction"] is False
    assert result.acceptance["source_unchanged"] is True
    assert result.acceptance["manifest_body_count"] == 7
    assert result.acceptance["candidate_opening_count"] == 1
    assert result.acceptance["required_views_nonempty"] is True
    assert all(Path(path).is_file() for path in result.artifacts.values())


@pytest.mark.parametrize("missing_key", ("manifest_path", "candidates_path", "view_top_path"))
def test_geometry_audit_fails_when_required_evidence_is_missing(
    tmp_path: Path, missing_key: str
) -> None:
    context, _source = make_context(tmp_path)

    def incomplete_launch(**kwargs):
        request = json.loads(
            (context.run_root / "spaceclaim_request.json").read_text(encoding="utf-8")
        )
        write_fake_audit_artifacts(request)
        Path(str(request[missing_key])).unlink()
        kwargs["script_output"].write_text("audit incomplete", encoding="utf-8")
        report = SpaceClaimLaunchReport(return_code=0, exit_confirmed=True)
        report.write(kwargs["report_path"])
        return report

    result = run_geometry_audit(context, launch_function=incomplete_launch)

    assert result.ok is False
    assert result.acceptance["ok"] is False
    assert result.acceptance["ready_for_extraction"] is False


def test_geometry_audit_fails_for_wrong_units_or_script_error(tmp_path: Path) -> None:
    context, _source = make_context(tmp_path)

    def invalid_launch(**kwargs):
        request = json.loads(
            (context.run_root / "spaceclaim_request.json").read_text(encoding="utf-8")
        )
        write_fake_audit_artifacts(request)
        Path(str(request["manifest_path"])).write_text(
            json.dumps({"ok": False, "source_unit": "m", "body_count": 7, "error": "bad"}),
            encoding="utf-8",
        )
        kwargs["script_output"].write_text("audit invalid", encoding="utf-8")
        report = SpaceClaimLaunchReport(return_code=0, exit_confirmed=True)
        report.write(kwargs["report_path"])
        return report

    result = run_geometry_audit(context, launch_function=invalid_launch)

    assert result.ok is False
    assert result.acceptance["source_unit_is_mm"] is False
    assert result.acceptance["script_reported_ok"] is False


def test_geometry_audit_allows_zero_candidates_without_claiming_readiness(
    tmp_path: Path,
) -> None:
    context, _source = make_context(tmp_path)

    def no_candidates_launch(**kwargs):
        request = json.loads(
            (context.run_root / "spaceclaim_request.json").read_text(encoding="utf-8")
        )
        write_fake_audit_artifacts(request)
        Path(str(request["candidates_path"])).write_text(
            json.dumps({"candidates": []}), encoding="utf-8"
        )
        kwargs["script_output"].write_text("audit complete", encoding="utf-8")
        report = SpaceClaimLaunchReport(return_code=0, exit_confirmed=True)
        report.write(kwargs["report_path"])
        return report

    result = run_geometry_audit(context, launch_function=no_candidates_launch)

    assert result.ok is True
    assert result.acceptance["candidate_opening_count"] == 0
    assert result.acceptance["ready_for_extraction"] is False
