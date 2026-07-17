from __future__ import annotations

import json
from dataclasses import asdict, replace
from pathlib import Path

import pytest

from fluent_automation.cases.car_external_aero.contracts import (
    CarGeometryApproval,
    sha256_file,
)
from fluent_automation.cases.car_external_aero.geometry.prepare import (
    PREPARE_SCRIPT,
    combine_role_stls,
    evaluate_preparation_report,
    inspect_ascii_stl_bounds,
    run_geometry_prepare,
)
from fluent_automation.local_ansys.job_schema import AnsysJob
from fluent_automation.local_ansys.policy import RunnerPolicy
from fluent_automation.local_ansys.registry import WorkflowContext
from fluent_automation.local_ansys.spaceclaim.reports import (
    SpaceClaimLaunchReport,
)

BOUNDARY_ROLES = {"car_body", "wheels"}


def _approval(source: Path, audit: Path) -> CarGeometryApproval:
    return CarGeometryApproval(
        schema_version=1,
        case_id="car_external_aero",
        approval_status="approved",
        workflow_contract_version=1,
        source_path=str(source.resolve()),
        source_sha256=sha256_file(source),
        source_unit="mm",
        audit_manifest_sha256=sha256_file(audit),
        approved_route="fluent_fault_tolerant_wrap_v1",
        vehicle_mode="full",
        streamwise_axis="x",
        streamwise_sign=1,
        vertical_axis="y",
        ground_coordinate_mm=-380.0,
        vehicle_length_mm=4065.0,
        frontal_area_m2=1.34,
        body_signatures=("body-a", "body-b"),
        wheel_signatures=("wheel-a", "wheel-b", "wheel-c", "wheel-d"),
        retained_component_signatures=("component-a", "component-b"),
        removed_component_signatures=("old-enclosure-a", "old-enclosure-b"),
        allowed_repairs=(),
    )


def _context(tmp_path: Path) -> tuple[WorkflowContext, Path, Path, Path]:
    install_root = tmp_path / "ANSYS Inc"
    install_root.mkdir()
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    source = inputs / "car.scdoc"
    source.write_bytes(b"car-source")
    audit = inputs / "geometry-manifest.json"
    audit.write_text('{"ok": true}', encoding="utf-8")
    approval_path = inputs / "approved-geometry.json"
    approval_path.write_text(
        json.dumps(asdict(_approval(source, audit))), encoding="utf-8"
    )
    output_root = tmp_path / "results"
    output_root.mkdir()
    run_root = output_root / "prepare"
    for directory in (run_root, run_root / "logs", run_root / "evidence"):
        directory.mkdir()
    job = AnsysJob(
        schema_version=1,
        application="spaceclaim",
        mode="batch",
        workflow="car_external_aero.geometry_prepare",
        inputs={
            "source_geometry": str(source),
            "audit_manifest": str(audit),
            "geometry_approval": str(approval_path),
        },
        output_root=run_root,
        parameters={},
    )
    policy = RunnerPolicy(
        ansys_install_roots=(install_root,),
        input_roots=(inputs,),
        output_root=output_root,
        max_concurrent_jobs=1,
        process_exit_grace_seconds=1,
        allow_owned_process_cleanup=True,
    )
    return (
        WorkflowContext(job=job, policy=policy, run_root=run_root),
        source,
        audit,
        approval_path,
    )


def _valid_report(approval: CarGeometryApproval) -> dict[str, object]:
    return {
        "ok": True,
        "api_version": "V241",
        "route": approval.approved_route,
        "source_sha256": approval.source_sha256,
        "applied_repairs": [],
        "external_fluid_region_target_count": 1,
        "boundary_role_counts": {"car_body": 220, "wheels": 12},
        "retained_body_count": 2,
        "role_stls_exported": True,
        "round_trip_consistent": True,
        "vehicle_bounds_mm": {
            "min": [0.0, -380.0, -850.0],
            "max": [4065.0, 620.0, 850.0],
        },
    }


def test_v241_prepare_script_has_fault_tolerant_surface_contract() -> None:
    source = PREPARE_SCRIPT.read_text(encoding="utf-8")

    assert source.startswith("# Python Script, API Version = V241")
    for required in (
        "spaceclaim_request.json",
        "Document.Open",
        "NamedSelection.Create",
        "SaveAsSnapshot",
        "WindowExportFormat.STL",
        "ExportOptions.Create()",
        "export_options.ExportNames = True",
        "StlExportFormat.Text",
        "StlFileGranularity.SingleFile",
        "Copy.Execute(Selection.Create(reloaded_role_faces[role]))",
        'request["role_surface_snapshot_path"]',
        'Document.Open(\n            request["role_export_snapshot_paths"][role], None\n        )',
        "export_document.MainPart.GetDescendants[IDesignBody]()",
        'request["role_stl_paths"][role]',
        "boundary_manifest_path",
        "reload_report_path",
        "round_trip_consistent",
        "unsupported approved_route",
        'approval["approved_route"] != "fluent_fault_tolerant_wrap_v1"',
        'NamedSelection.Create(Selection.Create(retained_bodies)',
        '"external_fluid_region_target_count": 1',
        'expected_group_names = ["car_body", "vehicle", "wheels"]',
        "len(reloaded_bodies) == len(retained_records)",
        "def master_to_occurrence_transform(value):",
        "DocObjectExtensions.GetTransformToMaster(value).Inverse",
    ):
        assert required in source
    for forbidden in (
        "subprocess",
        "os.system",
        "exec(",
        "eval(",
        "str(value.Moniker)",
        "str(value.GetHashCode())",
        "object_key(",
        "created_key = object_key(fluid_body)",
        "PartExtensions.GetAllBodies",
        "Enclosure.Create",
        "FixDuplicateFaces",
        "export_bodies = dict(",
        'NamedSelection.Create(Selection.Create(fluid_body)',
    ):
        assert forbidden not in source


def test_combine_role_stls_normalizes_multiple_ascii_solids(
    tmp_path: Path,
) -> None:
    car_body = tmp_path / "car-body.stl"
    wheels = tmp_path / "wheels.stl"
    output = tmp_path / "combined.stl"
    car_body.write_text(
        "solid first\nendsolid\nsolid second\nendsolid second\n",
        encoding="utf-8",
    )
    wheels.write_text(
        'solid "wheel<stl unit=MM>"\nendsolid\n', encoding="utf-8"
    )

    combine_role_stls(
        {"car_body": car_body, "wheels": wheels}, output
    )

    assert output.read_text(encoding="utf-8") == (
        "solid car_body_001\n"
        "endsolid car_body_001\n"
        "solid car_body_002\n"
        "endsolid car_body_002\n"
        "solid wheels_001\n"
        "endsolid wheels_001\n"
    )


def test_inspect_ascii_stl_bounds_reads_exported_vertex_extents(
    tmp_path: Path,
) -> None:
    stl = tmp_path / "vehicle.stl"
    stl.write_text(
        "solid vehicle\n"
        "vertex -1.5 -2.0 3.0\n"
        "vertex 4.0 5.5 -6.0\n"
        "endsolid vehicle\n",
        encoding="utf-8",
    )

    assert inspect_ascii_stl_bounds(stl) == {
        "min": [-1.5, -2.0, -6.0],
        "max": [4.0, 5.5, 3.0],
    }


def test_evaluate_preparation_report_requires_exact_roles_and_round_trip(
    tmp_path: Path,
) -> None:
    _context_value, source, audit, _approval_path = _context(tmp_path)
    approval = _approval(source, audit)

    acceptance = evaluate_preparation_report(
        _valid_report(approval),
        approval,
        output_nonempty=True,
        stl_bounds_mm={
            "min": [0.0, -380.0, -850.0],
            "max": [4065.0, 620.0, 850.0],
        },
    )

    assert acceptance["ok"] is True
    assert acceptance["ready_for_meshing"] is True
    assert acceptance["single_external_fluid_region_target"] is True
    assert acceptance["stl_matches_spaceclaim_bounds"] is True
    assert acceptance["approved_dimensions_match"] is True


def test_evaluate_preparation_report_rejects_unapproved_repair(
    tmp_path: Path,
) -> None:
    _context_value, source, audit, _approval_path = _context(tmp_path)
    approval = _approval(source, audit)
    report = _valid_report(approval)
    report["applied_repairs"] = ["stitch:body-a"]

    acceptance = evaluate_preparation_report(
        report, approval, output_nonempty=True
    )

    assert acceptance["ok"] is False
    assert acceptance["repairs_within_approval"] is False


def test_run_geometry_prepare_validates_and_collects_exact_artifacts(
    tmp_path: Path,
) -> None:
    context, source, audit, approval_path = _context(tmp_path)
    approval = _approval(source, audit)

    def fake_launch(**kwargs):
        request = json.loads(
            (context.run_root / "spaceclaim_request.json").read_text(
                encoding="utf-8"
            )
        )
        assert request["operation"] == "car_geometry_prepare"
        assert request["source_path"] == str(source.resolve())
        assert request["audit_manifest_path"] == str(audit.resolve())
        assert request["approval"] == json.loads(json.dumps(asdict(approval)))
        Path(request["prepared_geometry_path"]).write_bytes(b"prepared-scdoc")
        Path(request["role_surface_snapshot_path"]).write_bytes(
            b"role-surface-snapshot"
        )
        for path in request["role_export_snapshot_paths"].values():
            Path(path).write_bytes(b"role-export-snapshot")
        for path in request["role_stl_paths"].values():
            Path(path).write_text(
                'solid "Solid<stl unit=MM>"\n'
                "vertex 0 -380 -850\n"
                "vertex 4065 620 850\n"
                'endsolid "Solid"\n',
                encoding="utf-8",
            )
        Path(request["preparation_report_path"]).write_text(
            json.dumps(_valid_report(approval)), encoding="utf-8"
        )
        Path(request["boundary_manifest_path"]).write_text(
            json.dumps({"roles": sorted(BOUNDARY_ROLES)}), encoding="utf-8"
        )
        Path(request["reload_report_path"]).write_text(
            json.dumps({"round_trip_consistent": True}), encoding="utf-8"
        )
        kwargs["script_output"].write_text("done", encoding="utf-8")
        launch_report = SpaceClaimLaunchReport(
            process_started=True, return_code=0, exit_confirmed=True
        )
        launch_report.write(kwargs["report_path"])
        return launch_report

    result = run_geometry_prepare(context, launch_function=fake_launch)

    assert result.ok is True
    assert result.acceptance["ready_for_meshing"] is True
    assert result.acceptance["source_unchanged"] is True
    assert set(result.artifacts) == {
        "prepared_geometry",
        "role_surface_snapshot",
        "car_body_export_snapshot",
        "wheels_export_snapshot",
        "prepared_stl",
        "car_body_stl",
        "wheels_stl",
        "preparation_report",
        "boundary_manifest",
        "reload_report",
        "launch_report",
        "script_output",
    }
    assert all(Path(path).is_file() for path in result.artifacts.values())
    assert sha256_file(source) == approval.source_sha256
    assert approval_path.is_file()


def test_run_geometry_prepare_rejects_source_hash_change_before_launch(
    tmp_path: Path,
) -> None:
    context, source, _audit, _approval_path = _context(tmp_path)
    source.write_bytes(b"changed-after-approval")
    launched = False

    def never_launch(**_kwargs):
        nonlocal launched
        launched = True

    with pytest.raises(ValueError, match="source_sha256"):
        run_geometry_prepare(context, launch_function=never_launch)

    assert launched is False


def test_half_vehicle_requires_symmetry_role(tmp_path: Path) -> None:
    _context_value, source, audit, _approval_path = _context(tmp_path)
    approval = replace(_approval(source, audit), vehicle_mode="half")
    report = _valid_report(approval)

    assert evaluate_preparation_report(
        report, approval, output_nonempty=True
    )["ok"] is True
