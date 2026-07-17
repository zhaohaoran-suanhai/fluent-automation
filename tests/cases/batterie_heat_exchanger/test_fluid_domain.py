from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import pytest

from fluent_automation.cases.batterie_heat_exchanger.geometry.fluid_domain import (
    BUILD_FLUID_CHECKS,
    BUILD_FLUID_SCRIPT,
    build_sweep_spec,
    run_fluid_domain_build,
)
from fluent_automation.local_ansys.job_schema import AnsysJob
from fluent_automation.local_ansys.policy import RunnerPolicy
from fluent_automation.local_ansys.registry import WorkflowContext
from fluent_automation.local_ansys.spaceclaim.reports import SpaceClaimLaunchReport


def write_approval(path: Path, source_hash: str) -> Path:
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "case_id": "batterie_heat_exchanger",
                "approval_status": "approved",
                "source_sha256": source_hash,
                "workflow_contract_version": 1,
                "approved_route": "centerline-sweep-d20-v1",
                "approved_evidence": {"true_terminal_count": 2},
            }
        ),
        encoding="utf-8",
    )
    return path


def line_path(edge_count: int = 15) -> dict[str, object]:
    nodes = [
        {"node_id": index, "point_mm": [float(index * 20), 0.0, 0.0]}
        for index in range(edge_count + 1)
    ]
    edges = []
    signatures = []
    for index in range(edge_count):
        signature = f"line-{index}"
        signatures.append(signature)
        edges.append(
            {
                "signature": signature,
                "geometry_type": "Cylinder",
                "role": "terminal_straight",
                "endpoints_mm": [
                    nodes[index]["point_mm"],
                    nodes[index + 1]["point_mm"],
                ],
                "length_mm": 20.0,
                "node_ids": [index, index + 1],
            }
        )
    return {
        "ok": True,
        "ready_for_centerline_sweep": True,
        "source_sha256": "source-hash",
        "measurement_path": "measurement.json",
        "ordered_edge_signatures": signatures,
        "ordered_node_ids": list(range(edge_count + 1)),
        "total_path_length_mm": float(edge_count * 20),
        "edges": edges,
        "nodes": nodes,
    }


def test_build_sweep_spec_preserves_order_and_uses_inner_radius() -> None:
    spec = build_sweep_spec(line_path(), inner_diameter_mm=20.0)

    assert spec["ok"] is True
    assert spec["profile_radius_mm"] == 10.0
    assert spec["segment_count"] == 15
    assert spec["segments"][0]["start_mm"] == [0.0, 0.0, 0.0]
    assert spec["segments"][-1]["end_mm"] == [300.0, 0.0, 0.0]
    assert spec["start_tangent"] == [1.0, 0.0, 0.0]
    assert math.isclose(
        spec["expected_volume_mm3"], math.pi * 10.0**2 * 300.0
    )


def test_build_sweep_spec_reverses_arc_axis_for_clockwise_traversal() -> None:
    path = {
        "ok": True,
        "ready_for_centerline_sweep": True,
        "ordered_edge_signatures": ["arc"],
        "ordered_node_ids": [0, 1],
        "total_path_length_mm": math.pi * 25.0,
        "nodes": [
            {"node_id": 0, "point_mm": [25.0, 0.0, 0.0]},
            {"node_id": 1, "point_mm": [-25.0, 0.0, 0.0]},
        ],
        "edges": [
            {
                "signature": "arc",
                "geometry_type": "Torus",
                "endpoints_mm": [[25.0, 0.0, 0.0], [-25.0, 0.0, 0.0]],
                "length_mm": math.pi * 25.0,
                "direction_from_endpoint_a": "cw",
                "frame": {
                    "origin_mm": [0.0, 0.0, 0.0],
                    "dir_z": [0.0, 0.0, 1.0],
                },
            }
        ],
    }

    spec = build_sweep_spec(path, inner_diameter_mm=20.0)

    assert spec["segments"][0]["axis"] == [-0.0, -0.0, -1.0]


def test_build_fluid_script_has_fixed_spaceclaim_contract() -> None:
    source = BUILD_FLUID_SCRIPT.read_text(encoding="utf-8")

    assert source.startswith("# Python Script, API Version = V241")
    for required in (
        "SketchCircle.Create",
        "CurveSegment.Create",
        "CurveSegment.CreateArc",
        "DesignCurve.Create",
        "Sweep.Execute",
        "SweepNormalTrajectory",
        "Delete.Execute",
        '"fluid"',
        '"inlet"',
        '"outlet"',
        '"wall"',
        "SaveAsSnapshot",
        "Document.Open",
        "ContainsPoint",
        "WindowExportFormat.Png",
        "InteractionMode.Solid",
    ):
        assert required in source
    for check_name in BUILD_FLUID_CHECKS:
        assert f'run_check("{check_name}"' in source
    for forbidden in (
        "CheckLicense",
        "ANSYSLMD",
        "subprocess",
        "os.system",
        "exec(",
        "eval(",
        'f"',
        "f'",
    ):
        assert forbidden not in source


def test_run_fluid_domain_build_requires_hard_acceptance(tmp_path: Path) -> None:
    source = tmp_path / "coil.stp"
    source.write_text("source", encoding="utf-8")
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    measurement_path = tmp_path / "coil_measurement.json"
    measurement_path.write_text(
        json.dumps(
            {
                "source_sha256": source_hash,
                "inner_diameter_mm": 20.0,
            }
        ),
        encoding="utf-8",
    )
    inventory_path = tmp_path / "centerline_surface_inventory.json"
    inventory_path.write_text(
        json.dumps({"source_sha256": source_hash}), encoding="utf-8"
    )
    approval_path = write_approval(tmp_path / "approved_geometry.json", source_hash)
    output_root = tmp_path / "results"
    run_root = output_root / "build"
    for directory in (
        run_root,
        run_root / "logs",
        run_root / "artifacts",
        run_root / "evidence",
    ):
        directory.mkdir(parents=True, exist_ok=True)
    install_root = tmp_path / "ANSYS Inc"
    install_root.mkdir()
    context = WorkflowContext(
        job=AnsysJob(
            schema_version=1,
            application="spaceclaim",
            mode="batch",
            workflow="batterie_heat_exchanger.geometry_build_fluid",
            inputs={
                "source_geometry": str(source),
                "measurement": str(measurement_path),
                "centerline_surface_inventory": str(inventory_path),
                "geometry_approval": str(approval_path),
            },
            output_root=run_root,
            parameters={},
        ),
        policy=RunnerPolicy(
            ansys_install_roots=(install_root,),
            input_roots=(tmp_path,),
            output_root=output_root,
            max_concurrent_jobs=1,
            process_exit_grace_seconds=1,
            allow_owned_process_cleanup=True,
        ),
        run_root=run_root,
    )
    path = line_path()
    path["source_sha256"] = source_hash
    path["measurement_path"] = str(measurement_path.resolve())

    def fake_builder(inventory, measurement):
        return path

    def fake_validator(payload, **kwargs):
        return True

    def fake_launch(**kwargs):
        request = json.loads(
            (run_root / "spaceclaim_request.json").read_text(encoding="utf-8")
        )
        assert request["operation"] == "batterie_build_fluid"
        assert request["sweep_spec"]["segment_count"] == 15
        Path(request["result_path"]).write_text(
            json.dumps(
                {
                    "ok": True,
                    "api_version": "V241",
                    "ready_for_meshing": True,
                    "checks": {name: True for name in BUILD_FLUID_CHECKS},
                    "measurements": {
                        "measured_volume_mm3": request["sweep_spec"][
                            "expected_volume_mm3"
                        ]
                    },
                }
            ),
            encoding="utf-8",
        )
        Path(request["scdoc_path"]).write_bytes(b"SCDOC")
        Path(request["view_path"]).write_bytes(b"PNG")
        kwargs["script_output"].write_text("done", encoding="utf-8")
        report = SpaceClaimLaunchReport(return_code=0, exit_confirmed=True)
        report.write(kwargs["report_path"])
        return report

    result = run_fluid_domain_build(
        context,
        launch_function=fake_launch,
        centerline_builder=fake_builder,
        centerline_validator=fake_validator,
        trusted_approval_path=approval_path,
    )

    assert result.ok is True
    assert result.acceptance["ready_for_meshing"] is True
    assert result.acceptance["source_unchanged"] is True
    assert result.acceptance["checks_passed"] == 10
    assert result.acceptance["segment_count"] == 15
    assert result.acceptance["geometry_approval_valid"] is True
    assert result.acceptance["approval_source_sha256"] == source_hash
    assert result.acceptance["approval_contract_version"] == 1
    assert result.acceptance["approved_route"] == "centerline-sweep-d20-v1"
    assert set(result.artifacts) == {
        "centerline_path",
        "build_report",
        "scdoc",
        "view",
        "launch_report",
        "script_output",
    }


def test_run_fluid_domain_build_rejects_changed_source_before_launch(
    tmp_path: Path,
) -> None:
    source = tmp_path / "coil.stp"
    source.write_text("source", encoding="utf-8")
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    measurement = tmp_path / "measurement.json"
    measurement.write_text(
        json.dumps({"source_sha256": source_hash, "inner_diameter_mm": 20.0}),
        encoding="utf-8",
    )
    inventory = tmp_path / "inventory.json"
    inventory.write_text(json.dumps({"source_sha256": source_hash}), encoding="utf-8")
    approval = write_approval(tmp_path / "approval.json", "0" * 64)
    output_root = tmp_path / "results"
    run_root = output_root / "build"
    for directory in (run_root, run_root / "logs", run_root / "artifacts", run_root / "evidence"):
        directory.mkdir(parents=True, exist_ok=True)
    install_root = tmp_path / "ANSYS Inc"
    install_root.mkdir()
    context = WorkflowContext(
        job=AnsysJob(
            schema_version=1,
            application="spaceclaim",
            mode="batch",
            workflow="batterie_heat_exchanger.geometry_build_fluid",
            inputs={
                "source_geometry": str(source),
                "measurement": str(measurement),
                "centerline_surface_inventory": str(inventory),
                "geometry_approval": str(approval),
            },
            output_root=run_root,
            parameters={},
        ),
        policy=RunnerPolicy(
            ansys_install_roots=(install_root,),
            input_roots=(tmp_path,),
            output_root=output_root,
            max_concurrent_jobs=1,
            process_exit_grace_seconds=1,
            allow_owned_process_cleanup=True,
        ),
        run_root=run_root,
    )
    launched = False

    def forbidden_launch(**kwargs):
        nonlocal launched
        launched = True
        raise AssertionError(kwargs)

    with pytest.raises(ValueError, match="source_sha256"):
        run_fluid_domain_build(
            context,
            launch_function=forbidden_launch,
            trusted_approval_path=approval,
        )

    assert launched is False


def test_run_fluid_domain_build_rejects_self_approved_manifest_before_launch(
    tmp_path: Path,
) -> None:
    source = tmp_path / "new.stp"
    source.write_bytes(b"new source")
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    approval = write_approval(tmp_path / "self-approved.json", source_hash)
    run_root = tmp_path / "results" / "build"
    for directory in (run_root, run_root / "logs", run_root / "artifacts", run_root / "evidence"):
        directory.mkdir(parents=True, exist_ok=True)
    context = WorkflowContext(
        job=AnsysJob(
            schema_version=1,
            application="spaceclaim",
            mode="batch",
            workflow="batterie_heat_exchanger.geometry_build_fluid",
            inputs={
                "source_geometry": str(source),
                "measurement": str(tmp_path / "measurement.json"),
                "centerline_surface_inventory": str(tmp_path / "inventory.json"),
                "geometry_approval": str(approval),
            },
            output_root=run_root,
            parameters={},
        ),
        policy=RunnerPolicy(
            ansys_install_roots=(tmp_path,),
            input_roots=(tmp_path,),
            output_root=tmp_path / "results",
            max_concurrent_jobs=1,
            process_exit_grace_seconds=1,
            allow_owned_process_cleanup=True,
        ),
        run_root=run_root,
    )
    launched = False

    def forbidden_launch(**kwargs):
        nonlocal launched
        launched = True
        raise AssertionError(kwargs)

    with pytest.raises(ValueError, match="trusted approval"):
        run_fluid_domain_build(context, launch_function=forbidden_launch)

    assert launched is False
