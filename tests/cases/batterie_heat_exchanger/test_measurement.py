from __future__ import annotations

import json
from pathlib import Path

from fluent_automation.cases.batterie_heat_exchanger.geometry.audit import (
    sha256_file,
)
from fluent_automation.cases.batterie_heat_exchanger.geometry.measurement import (
    MEASUREMENT_SCRIPT,
    run_geometry_measurement,
)
from fluent_automation.local_ansys.job_schema import AnsysJob
from fluent_automation.local_ansys.policy import RunnerPolicy
from fluent_automation.local_ansys.registry import WorkflowContext
from fluent_automation.local_ansys.spaceclaim.reports import (
    SpaceClaimLaunchReport,
)

VIEW_KEYS = (
    "view_trimetric_path",
    "view_front_path",
    "view_right_path",
    "view_top_path",
    "view_annular_candidates_path",
    "view_review_terminals_path",
    "view_review_inner_component_1_path",
    "view_review_inner_component_2_path",
    "view_review_first_blocking_caps_path",
    "view_review_all_caps_path",
    "view_review_centerline_surfaces_path",
)
REVIEW_GROUP_NAMES = (
    "review_terminal_1",
    "review_terminal_2",
    "review_inner_component_1",
    "review_inner_component_2",
    "review_planar_candidates",
    "review_first_blocking_caps",
)


def make_context(tmp_path: Path) -> tuple[WorkflowContext, Path]:
    install_root = tmp_path / "ANSYS Inc"
    install_root.mkdir()
    input_root = tmp_path / "inputs"
    input_root.mkdir()
    source = input_root / "Batterie circ Ø400 200ht.stp"
    source.write_bytes(b"ISO-10303-21;\nSI_UNIT(.MILLI.,.METRE.);\nEND;")
    output_root = tmp_path / "results"
    output_root.mkdir()
    run_root = output_root / "measurement"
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
        workflow="batterie_heat_exchanger.geometry_measure",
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


def measurement_payload(*, ready: bool) -> dict[str, object]:
    return {
        "ok": True,
        "measurement_source": "spaceclaim-v241",
        "source_unit": "mm",
        "raw_measurements_complete": True,
        "connected_coil_count": 1,
        "connected_inner_wall_count": 1 if ready else 2,
        "true_terminal_count": 2,
        "unclassified_interface_count": 0 if ready else 4,
        "inner_diameter_mm": 13.5,
        "outer_diameter_mm": 16.25,
        "wall_thickness_mm": 1.375,
        "dimension_consistency_ok": True,
        "terminal_faces": [
            {"signature": "terminal-a"},
            {"signature": "terminal-b"},
        ],
    }


def review_manifest(request: dict[str, object]) -> dict[str, object]:
    return {
        "ok": True,
        "source_sha256": request["source_sha256"],
        "measurement_path": request["measurement_path"],
        "group_member_counts": {
            name: index + 1 for index, name in enumerate(REVIEW_GROUP_NAMES)
        },
        "review_order": list(REVIEW_GROUP_NAMES),
        "forbidden_actions": [
            "Stitch",
            "Combine",
            "Fill",
            "Volume Extract",
            "Delete",
        ],
    }


def cap_occupancy(
    request: dict[str, object], *, ambiguous: bool = False
) -> dict[str, object]:
    records = []
    for index in range(12):
        records.append(
            {
                "signature": f"cap-{index + 1:02d}",
                "diameter_mm": 13.5,
                "area_mm2": 143.1388,
                "center_mm": [float(index % 2), 0.0, float(index // 2)],
                "normal": [1.0, 0.0, 0.0],
                "adjacent_geometry_types": ["Cylinder"],
                "probes": [
                    {
                        "offset_mm": 0.34375,
                        "plus_inside": False,
                        "minus_inside": True,
                    },
                    {
                        "offset_mm": 0.6875,
                        "plus_inside": False,
                        "minus_inside": True,
                    },
                ],
                "classification": (
                    "ambiguous" if ambiguous and index == 0 else "void_to_solid"
                ),
            }
        )
    return {
        "ok": True,
        "measurement_source": "spaceclaim-v241-point-containment",
        "source_sha256": request["source_sha256"],
        "measurement_path": request["measurement_path"],
        "candidate_count": 12,
        "probe_offsets_mm": [0.34375, 0.6875],
        "distribution": {"column_count": 2, "level_counts": [6, 6]},
        "records": records,
    }


def centerline_surface_inventory(
    request: dict[str, object], *, wrong_radius: bool = False
) -> dict[str, object]:
    pipe_radius = 9.0 if wrong_radius else 8.125
    records = []
    for index in range(2):
        records.append(
            {
                "face_key": f"face-{index + 1:03d}",
                "carrier_signature": "torus-carrier-001",
                "geometry_type": "Torus",
                "area_mm2": 1000.0,
                "face_center_mm": [150.0, float(index), 0.0],
                "frame": {
                    "origin_mm": [0.0, 0.0, 0.0],
                    "dir_x": [1.0, 0.0, 0.0],
                    "dir_y": [0.0, 1.0, 0.0],
                    "dir_z": [0.0, 0.0, 1.0],
                },
                "pipe_radius_mm": pipe_radius,
                "path_radius_mm": 150.0,
                "boundary_circles": [
                    {
                        "center_mm": [150.0, 0.0, 0.0],
                        "diameter_mm": 16.25,
                    },
                    {
                        "center_mm": [-150.0, 0.0, 0.0],
                        "diameter_mm": 16.25,
                    },
                ],
            }
        )
    return {
        "ok": True,
        "measurement_source": "spaceclaim-v241-centerline-surfaces",
        "source_sha256": request["source_sha256"],
        "measurement_path": request["measurement_path"],
        "pipe_outer_radius_mm": 8.125,
        "record_count": len(records),
        "records": records,
    }


def fake_centerline_builder(
    inventory: dict[str, object], measurement: dict[str, object]
) -> dict[str, object]:
    edges = []
    for index in range(15):
        is_main = index < 6
        edges.append(
            {
                "signature": f"edge-{index:02d}",
                "role": "main_arc" if is_main else "connector",
                "arc_choice": "face-coverage-long" if is_main else None,
                "sweep_angle_deg": 320.0 if is_main else 180.0,
            }
        )
    return {
        "ok": True,
        "measurement_source": "host-graph-from-spaceclaim-v241-evidence",
        "source_sha256": inventory["source_sha256"],
        "measurement_path": inventory["measurement_path"],
        "carrier_count": 15,
        "main_arc_count": 6,
        "connector_arc_count": 7,
        "cylinder_count": 2,
        "edge_count": 15,
        "node_count": 16,
        "component_count": 1,
        "endpoint_count": 2,
        "branch_count": 0,
        "duplicate_edge_count": 0,
        "terminal_match_count": 2,
        "ordered_edge_signatures": [f"edge-{index:02d}" for index in range(15)],
        "ordered_node_ids": list(range(16)),
        "total_path_length_mm": 7200.0,
        "nodes": [
            {"node_id": index, "point_mm": [float(index), 0.0, 0.0]}
            for index in range(16)
        ],
        "edges": edges,
        "ready_for_centerline_sweep": True,
        "ready_for_extraction": False,
    }


def fake_launcher(
    context: WorkflowContext,
    *,
    ready: bool,
    omit_artifact_key: str | None = None,
    ambiguous_cap: bool = False,
    wrong_inventory_radius: bool = False,
):
    def launch(**kwargs):
        request = json.loads(
            (context.run_root / "spaceclaim_request.json").read_text(
                encoding="utf-8"
            )
        )
        assert set(request) == {
            "schema_version",
            "operation",
            "source_path",
            "source_sha256",
            "measurement_path",
            "measurement_scdoc_path",
            "review_manifest_path",
            "review_scdoc_path",
            "cap_occupancy_path",
            "centerline_surface_inventory_path",
            *VIEW_KEYS,
        }
        assert request["operation"] == "coil_measurement"
        Path(request["measurement_path"]).write_text(
            json.dumps(measurement_payload(ready=ready)), encoding="utf-8"
        )
        Path(request["measurement_scdoc_path"]).write_bytes(b"SCDOC")
        Path(request["review_manifest_path"]).write_text(
            json.dumps(review_manifest(request)), encoding="utf-8"
        )
        Path(request["review_scdoc_path"]).write_bytes(b"REVIEW-SCDOC")
        Path(request["cap_occupancy_path"]).write_text(
            json.dumps(cap_occupancy(request, ambiguous=ambiguous_cap)),
            encoding="utf-8",
        )
        Path(request["centerline_surface_inventory_path"]).write_text(
            json.dumps(
                centerline_surface_inventory(
                    request, wrong_radius=wrong_inventory_radius
                )
            ),
            encoding="utf-8",
        )
        for key in VIEW_KEYS:
            if key != omit_artifact_key:
                Path(request[key]).write_bytes(b"PNG")
        kwargs["script_output"].write_text(
            "measurement complete", encoding="utf-8"
        )
        report = SpaceClaimLaunchReport(return_code=0, exit_confirmed=True)
        report.write(kwargs["report_path"])
        return report

    return launch


def test_measurement_script_uses_v241_measurement_and_topology_apis() -> None:
    source = MEASUREMENT_SCRIPT.read_text(encoding="utf-8")

    assert source.startswith("# Python Script, API Version = V241")
    for required in (
        "MeasureHelper.CircleDiameter",
        "MeasureHelper.CylinderDiameter",
        "MeasureHelper.MinDistanceBetweenObjects",
        "Selection.Create",
        "ConvertToAdjacent",
        "GetDescendants",
        "SaveAsSnapshot",
        "StitchFaces",
    ):
        assert required in source
    for forbidden in (
        '*record["center_mm"]',
        '*record["normal"]',
        "screenshot",
        "CheckLicense",
        "ANSYSLMD",
        "subprocess",
        "os.system",
        "exec(",
        "eval(",
        'request["source_path"], "w"',
    ):
        assert forbidden not in source


def test_measurement_script_keeps_ironpython_27_compatible_sequence_building() -> None:
    source = MEASUREMENT_SCRIPT.read_text(encoding="utf-8")

    assert 'values.extend(record["center_mm"])' in source
    assert 'values.extend(record["normal"])' in source


def test_measurement_uses_measured_edge_distance_for_v241_coincidence() -> None:
    source = MEASUREMENT_SCRIPT.read_text(encoding="utf-8")

    assert "Selection.Create(left_edge).IsCoincident(" not in source
    assert "left_edge.IsCoincident(" not in source
    assert (
        "MeasureHelper.MinDistanceBetweenObjects(left_edge, right_edge)"
        in source
    )
    assert "COINCIDENCE_TOLERANCE_MM" in source


def test_measurement_script_builds_non_mutating_manual_review_package() -> None:
    source = MEASUREMENT_SCRIPT.read_text(encoding="utf-8")

    assert (
        "from SpaceClaim.Api.V241.Scripting.Commands import "
        "NamedSelection, StitchFaces"
    ) in source
    assert "    NamedSelection,\n" not in source
    for required in (
        *REVIEW_GROUP_NAMES,
        "NamedSelection.Create",
        'request["review_manifest_path"]',
        'request["review_scdoc_path"]',
        'request["view_review_terminals_path"]',
        'request["view_review_inner_component_1_path"]',
        'request["view_review_inner_component_2_path"]',
        'request["view_review_first_blocking_caps_path"]',
        '"group_member_counts"',
        '"review_order"',
        '"forbidden_actions"',
        'SaveAsSnapshot(request["review_scdoc_path"])',
    ):
        assert required in source
    for forbidden in (
        "StitchFaces.Fix",
        "Fill.Execute",
        "VolumeExtract.Create",
        "CombineBodies",
    ):
        assert forbidden not in source


def test_measurement_script_frames_each_manual_review_selection() -> None:
    source = MEASUREMENT_SCRIPT.read_text(encoding="utf-8")
    function_source = source.split("def export_review_view", 1)[1].split(
        "request_path =", 1
    )[0]

    assert "Selection.Create(values).SetActive()" in function_source
    assert "window.ZoomSelection()" in function_source
    assert "window.ZoomExtents()" not in function_source


def test_measurement_script_probes_all_caps_without_mutating_geometry() -> None:
    source = MEASUREMENT_SCRIPT.read_text(encoding="utf-8")

    for required in (
        "from SpaceClaim.Api.V241.Geometry import Point",
        "ContainsPoint",
        "PROBE_OFFSET_FACTORS",
        "wall_value * factor",
        'request["cap_occupancy_path"]',
        'request["view_review_all_caps_path"]',
        '"spaceclaim-v241-point-containment"',
        '"void_to_solid"',
        '"void_to_void"',
        '"solid_to_solid"',
        '"ambiguous"',
        '"adjacent_geometry_types"',
        '"probe_offsets_mm"',
        '"distribution"',
    ):
        assert required in source
    for forbidden in (
        "Delete.Execute",
        "StitchFaces.Fix",
        "Fill.Execute",
        "VolumeExtract.Create",
        "CombineBodies",
    ):
        assert forbidden not in source


def test_measurement_script_inventories_centerline_surfaces_read_only() -> None:
    source = MEASUREMENT_SCRIPT.read_text(encoding="utf-8")

    for required in (
        'geometry_type == "Cylinder"',
        'geometry_type == "Torus"',
        "geometry.Frame",
        "geometry.Radius",
        "geometry.MajorRadius",
        "geometry.MinorRadius",
        "transform * frame.Origin",
        "transform * frame.DirX",
        "transform * frame.DirY",
        "transform * frame.DirZ",
        '"boundary_circles"',
        '"face_key"',
        '"carrier_signature"',
        '"face_center_mm"',
        'request["centerline_surface_inventory_path"]',
        'request["view_review_centerline_surfaces_path"]',
        '"spaceclaim-v241-centerline-surfaces"',
    ):
        assert required in source
    for forbidden in (
        "Delete.Execute",
        "StitchFaces.Fix",
        "Fill.Execute",
        "VolumeExtract.Create",
        "CombineBodies",
        "Sweep",
        "Pull.Execute",
    ):
        assert forbidden not in source


def test_measurement_copies_source_and_keeps_unresolved_topology_not_ready(
    tmp_path: Path,
) -> None:
    context, source = make_context(tmp_path)
    original_hash = sha256_file(source)

    result = run_geometry_measurement(
        context,
        launch_function=fake_launcher(context, ready=False),
        centerline_builder=fake_centerline_builder,
    )

    assert result.ok is True
    assert result.acceptance["evidence_ok"] is True
    assert result.acceptance["ready_for_extraction"] is False
    assert result.acceptance["review_package_complete"] is True
    assert result.acceptance["cap_occupancy_complete"] is True
    assert result.acceptance["cap_candidate_count"] == 12
    assert result.acceptance["cap_classification_counts"] == {
        "void_to_solid": 12
    }
    assert result.acceptance["cap_distribution"] == {
        "column_count": 2,
        "level_counts": [6, 6],
    }
    assert result.acceptance["centerline_surface_inventory_complete"] is True
    assert result.acceptance["centerline_path_complete"] is True
    assert result.acceptance["ready_for_centerline_sweep"] is True
    assert Path(result.artifacts["centerline_path"]).is_file()
    assert result.acceptance["source_unchanged"] is True
    assert sha256_file(source) == original_hash
    source_copy = Path(result.artifacts["source_copy"])
    assert source_copy.read_bytes() == source.read_bytes()
    assert all(Path(path).is_file() for path in result.artifacts.values())


def test_measurement_never_approves_extraction_during_read_only_audit(
    tmp_path: Path,
) -> None:
    context, _source = make_context(tmp_path)

    result = run_geometry_measurement(
        context,
        launch_function=fake_launcher(context, ready=True),
        centerline_builder=fake_centerline_builder,
    )

    assert result.ok is True
    assert result.acceptance["topology_ready_for_extraction"] is True
    assert result.acceptance["ready_for_extraction"] is False
    assert result.acceptance["true_terminal_count"] == 2


def test_measurement_rejects_incomplete_review_package(tmp_path: Path) -> None:
    context, _source = make_context(tmp_path)

    result = run_geometry_measurement(
        context,
        launch_function=fake_launcher(
            context,
            ready=False,
            omit_artifact_key="view_review_first_blocking_caps_path",
        ),
        centerline_builder=fake_centerline_builder,
    )

    assert result.ok is False
    assert result.acceptance["evidence_ok"] is True
    assert result.acceptance["review_package_complete"] is False


def test_measurement_rejects_ambiguous_cap_occupancy(tmp_path: Path) -> None:
    context, _source = make_context(tmp_path)

    result = run_geometry_measurement(
        context,
        launch_function=fake_launcher(
            context, ready=False, ambiguous_cap=True
        ),
        centerline_builder=fake_centerline_builder,
    )

    assert result.ok is False
    assert result.acceptance["evidence_ok"] is True
    assert result.acceptance["cap_occupancy_complete"] is False


def test_measurement_rejects_wrong_centerline_surface_radius(
    tmp_path: Path,
) -> None:
    context, _source = make_context(tmp_path)

    result = run_geometry_measurement(
        context,
        launch_function=fake_launcher(
            context, ready=False, wrong_inventory_radius=True
        ),
        centerline_builder=fake_centerline_builder,
    )

    assert result.ok is False
    assert (
        result.acceptance["centerline_surface_inventory_complete"] is False
    )
    assert result.acceptance["ready_for_extraction"] is False


def test_measurement_fails_for_non_spaceclaim_measurement_provenance(
    tmp_path: Path,
) -> None:
    context, _source = make_context(tmp_path)

    def invalid_launch(**kwargs):
        request = json.loads(
            (context.run_root / "spaceclaim_request.json").read_text(
                encoding="utf-8"
            )
        )
        payload = measurement_payload(ready=True)
        payload["measurement_source"] = "manual"
        Path(request["measurement_path"]).write_text(
            json.dumps(payload), encoding="utf-8"
        )
        Path(request["measurement_scdoc_path"]).write_bytes(b"SCDOC")
        Path(request["review_manifest_path"]).write_text(
            json.dumps(review_manifest(request)), encoding="utf-8"
        )
        Path(request["review_scdoc_path"]).write_bytes(b"REVIEW-SCDOC")
        Path(request["cap_occupancy_path"]).write_text(
            json.dumps(cap_occupancy(request)), encoding="utf-8"
        )
        Path(request["centerline_surface_inventory_path"]).write_text(
            json.dumps(centerline_surface_inventory(request)),
            encoding="utf-8",
        )
        for key in VIEW_KEYS:
            Path(request[key]).write_bytes(b"PNG")
        kwargs["script_output"].write_text(
            "measurement invalid", encoding="utf-8"
        )
        report = SpaceClaimLaunchReport(return_code=0, exit_confirmed=True)
        report.write(kwargs["report_path"])
        return report

    result = run_geometry_measurement(
        context,
        launch_function=invalid_launch,
        centerline_builder=fake_centerline_builder,
    )

    assert result.ok is False
    assert result.acceptance["evidence_ok"] is False
    assert result.acceptance["ready_for_extraction"] is False


def test_measurement_rejects_incomplete_centerline_path(tmp_path: Path) -> None:
    context, _source = make_context(tmp_path)

    def broken_builder(
        inventory: dict[str, object], measurement: dict[str, object]
    ) -> dict[str, object]:
        payload = fake_centerline_builder(inventory, measurement)
        payload["ok"] = False
        payload["ready_for_centerline_sweep"] = False
        payload["branch_count"] = 1
        return payload

    result = run_geometry_measurement(
        context,
        launch_function=fake_launcher(context, ready=False),
        centerline_builder=broken_builder,
    )

    assert result.ok is False
    assert result.acceptance["centerline_path_complete"] is False
    assert result.acceptance["ready_for_centerline_sweep"] is False
    assert result.acceptance["ready_for_extraction"] is False
