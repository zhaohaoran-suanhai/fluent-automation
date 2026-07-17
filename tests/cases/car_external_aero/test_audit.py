from __future__ import annotations

import json
from pathlib import Path

import pytest

from fluent_automation.cases.car_external_aero.contracts import sha256_file
from fluent_automation.cases.car_external_aero.geometry.audit import (
    AUDIT_SCRIPT,
    VIEW_NAMES,
    run_geometry_audit,
)
from fluent_automation.local_ansys.job_schema import AnsysJob
from fluent_automation.local_ansys.policy import RunnerPolicy
from fluent_automation.local_ansys.registry import WorkflowContext
from fluent_automation.local_ansys.spaceclaim.reports import (
    SpaceClaimLaunchReport,
)


def _make_context(tmp_path: Path) -> tuple[WorkflowContext, Path]:
    install_root = tmp_path / "ANSYS Inc"
    install_root.mkdir()
    input_root = tmp_path / "inputs"
    input_root.mkdir()
    source = input_root / "car_model_final.scdoc"
    source.write_bytes(b"native-spaceclaim-document")
    output_root = tmp_path / "results"
    output_root.mkdir()
    run_root = output_root / "audit"
    for directory in (
        run_root,
        run_root / "logs",
        run_root / "artifacts",
        run_root / "evidence",
    ):
        directory.mkdir()
    job = AnsysJob(
        schema_version=1,
        application="spaceclaim",
        mode="batch",
        workflow="car_external_aero.geometry_audit",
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


def _write_fake_artifacts(
    request: dict[str, object], *, source_unit: str = "mm"
) -> None:
    Path(str(request["audit_scdoc_path"])).write_bytes(b"audit-scdoc")
    Path(str(request["manifest_path"])).write_text(
        json.dumps(
            {
                "ok": True,
                "api_version": "V241",
                "source_unit": source_unit,
                "body_count": 8,
                "solid_body_count": 8,
                "surface_body_count": 0,
                "face_count": 120,
                "edge_count": 240,
                "open_edge_count": 0,
                "non_manifold_edge_count": 0,
                "bounding_box_mm": {
                    "min": [0.0, -900.0, 0.0],
                    "max": [4500.0, 900.0, 1500.0],
                },
                "candidate_streamwise_axis": "x",
                "candidate_vertical_axis": None,
                "candidate_vertical_axes": ["y", "z"],
                "candidate_vertical_axis_requires_review": True,
                "minimum_coordinate_mm": 0.0,
                "components": [],
                "warnings": [],
                "error": None,
            }
        ),
        encoding="utf-8",
    )
    Path(str(request["component_inventory_path"])).write_text(
        json.dumps({"components": [], "bodies": []}),
        encoding="utf-8",
    )
    body_view_root = Path(str(request["body_views_root"]))
    body_view_root.mkdir(parents=True, exist_ok=True)
    body_views = []
    for index in range(8):
        view = body_view_root / f"body-{index + 1:03d}.png"
        view.write_bytes(b"PNG")
        body_views.append(str(view))
    Path(str(request["body_view_manifest_path"])).write_text(
        json.dumps({"ok": True, "body_views": body_views}),
        encoding="utf-8",
    )
    view_paths = request["view_paths"]
    assert isinstance(view_paths, dict)
    for path in view_paths.values():
        Path(str(path)).write_bytes(b"PNG")


def _successful_launcher(context: WorkflowContext):
    def fake_launch(**kwargs):
        request = json.loads(
            (context.run_root / "spaceclaim_request.json").read_text(
                encoding="utf-8"
            )
        )
        _write_fake_artifacts(request)
        kwargs["script_output"].write_text("audit complete", encoding="utf-8")
        report = SpaceClaimLaunchReport(
            process_started=True,
            return_code=0,
            exit_confirmed=True,
        )
        report.write(kwargs["report_path"])
        return report

    return fake_launch


def test_v241_audit_script_has_fixed_read_only_contract() -> None:
    source = AUDIT_SCRIPT.read_text(encoding="utf-8")

    assert source.startswith("# Python Script, API Version = V241")
    for required in (
        "spaceclaim_request.json",
        "os.getcwd()",
        "Document.Open",
        "SaveAsSnapshot",
        "Export",
        'request["source_path"]',
        'request["manifest_path"]',
        'request["component_inventory_path"]',
        'request["body_view_manifest_path"]',
        "stable_signature",
        "body_signatures",
        "open_edge_count",
        "non_manifold_edge_count",
        "root.Groups",
        "SetVisibility",
        "candidate_vertical_axes",
        "CalculateProjectedArea.Execute",
        "Plane.Create",
        "from SpaceClaim.Api.V241.Geometry import (",
        "projection_directions",
        "projected.Success",
        "projection_command_import_error",
        "frontal_area_candidates",
        "face_inventory",
        "wheel_candidates",
        "master_identity_bounds_mm",
        "transform_to_master_bounds_mm",
        "master_to_occurrence_bounds_mm",
        "DocObjectExtensions.GetTransformToMaster(value).Inverse",
        "def master_to_occurrence_transform(value):",
        "bounds = transform_diagnostics[\"master_to_occurrence_bounds_mm\"]",
        "transform_to_master_bounds = box_payload(",
        '"transform_to_master_bounds_mm": transform_to_master_bounds',
    ):
        assert required in source
    for forbidden in (
        "subprocess",
        "os.system",
        "exec(",
        "eval(",
        "CheckLicense",
        "ANSYSLMD",
        '"candidate_vertical_axis": "z"',
        "MeasureHelper.ProjectedArea(",
    ):
        assert forbidden not in source


def test_audit_copies_native_scdoc_and_remains_manual(tmp_path: Path) -> None:
    context, source = _make_context(tmp_path)
    source_hash = sha256_file(source)

    result = run_geometry_audit(
        context,
        launch_function=_successful_launcher(context),
    )

    request = json.loads(
        (context.run_root / "spaceclaim_request.json").read_text(encoding="utf-8")
    )
    source_copy = Path(str(request["source_path"]))
    assert source_copy == context.run_root / "input" / "source-copy.scdoc"
    assert source_copy.read_bytes() == source.read_bytes()
    assert sha256_file(source) == source_hash
    assert result.ok is True
    assert result.acceptance["truth_status"] == "pending_review"
    assert result.acceptance["manual_review_required"] is True
    assert result.acceptance["ready_for_geometry_prepare"] is False
    assert result.acceptance["source_unchanged"] is True
    assert result.acceptance["source_sha256"] == source_hash
    assert result.acceptance["manifest_body_count"] == 8
    assert result.acceptance["required_body_views_nonempty"] is True
    assert set(VIEW_NAMES) == set(request["view_paths"])
    assert all(Path(path).is_file() for path in result.artifacts.values())


@pytest.mark.parametrize("missing_view", VIEW_NAMES)
def test_audit_fails_when_a_required_view_is_missing(
    tmp_path: Path, missing_view: str
) -> None:
    context, _source = _make_context(tmp_path)

    def incomplete_launch(**kwargs):
        request = json.loads(
            (context.run_root / "spaceclaim_request.json").read_text(
                encoding="utf-8"
            )
        )
        _write_fake_artifacts(request)
        Path(str(request["view_paths"][missing_view])).unlink()
        kwargs["script_output"].write_text("incomplete", encoding="utf-8")
        report = SpaceClaimLaunchReport(
            process_started=True, return_code=0, exit_confirmed=True
        )
        report.write(kwargs["report_path"])
        return report

    result = run_geometry_audit(context, launch_function=incomplete_launch)

    assert result.ok is False
    assert result.acceptance["required_views_nonempty"] is False


def test_audit_rejects_unknown_units_and_script_errors(tmp_path: Path) -> None:
    context, _source = _make_context(tmp_path)

    def invalid_launch(**kwargs):
        request = json.loads(
            (context.run_root / "spaceclaim_request.json").read_text(
                encoding="utf-8"
            )
        )
        _write_fake_artifacts(request, source_unit="inch")
        manifest_path = Path(str(request["manifest_path"]))
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest.update(ok=False, error="unsupported unit")
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        kwargs["script_output"].write_text("invalid", encoding="utf-8")
        report = SpaceClaimLaunchReport(
            process_started=True, return_code=0, exit_confirmed=True
        )
        report.write(kwargs["report_path"])
        return report

    result = run_geometry_audit(context, launch_function=invalid_launch)

    assert result.ok is False
    assert result.acceptance["source_unit_supported"] is False
    assert result.acceptance["script_reported_ok"] is False
