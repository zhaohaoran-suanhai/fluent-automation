from __future__ import annotations

import copy
import math

from fluent_automation.cases.batterie_heat_exchanger.geometry.centerline import (
    _main_arc_selection,
    build_centerline_path,
    centerline_path_is_complete,
)


def point(radius: float, angle_deg: float, z: float) -> list[float]:
    angle = math.radians(angle_deg)
    return [radius * math.cos(angle), radius * math.sin(angle), z]


def record(
    *,
    face_key: str,
    carrier: str,
    geometry_type: str,
    center: list[float],
    endpoints: list[list[float]],
    path_radius: float | None,
    area_mm2: float,
) -> dict[str, object]:
    return {
        "face_key": face_key,
        "carrier_signature": carrier,
        "geometry_type": geometry_type,
        "area_mm2": area_mm2,
        "face_center_mm": center,
        "frame": {
            "origin_mm": [0.0, 0.0, center[2]],
            "dir_x": [1.0, 0.0, 0.0],
            "dir_y": [0.0, 1.0, 0.0],
            "dir_z": [0.0, 0.0, 1.0],
        },
        "pipe_radius_mm": 11.0,
        "path_radius_mm": path_radius,
        "boundary_circles": [
            {"center_mm": value, "diameter_mm": 22.0}
            for value in endpoints
        ],
    }


def synthetic_inventory() -> tuple[dict[str, object], dict[str, object]]:
    records: list[dict[str, object]] = []
    levels = [0.0, 50.0, 100.0, 150.0, 200.0, 250.0]
    a = {z: point(200.0, 320.0, z) for z in levels}
    b = {z: point(200.0, 0.0, z) for z in levels}

    for level_index, z in enumerate(levels):
        carrier = f"main-{level_index}"
        for patch_index, angle in enumerate((10.0, 90.0, 180.0, 270.0, 310.0)):
            records.append(
                record(
                    face_key=f"{carrier}-face-{patch_index}",
                    carrier=carrier,
                    geometry_type="Torus",
                    center=point(200.0, angle, z),
                    endpoints=[],
                    path_radius=200.0,
                    area_mm2=100.0,
                )
            )

    small_edges = [
        ("terminal-elbow-low", [170.0, -150.0, 0.0], a[0.0], 90.0),
        ("return-b-1", b[0.0], b[50.0], 180.0),
        ("return-a-1", a[50.0], a[100.0], 180.0),
        ("return-b-2", b[100.0], b[150.0], 180.0),
        ("return-a-2", a[150.0], a[200.0], 180.0),
        ("return-b-3", b[200.0], b[250.0], 180.0),
        ("terminal-elbow-high", a[250.0], [170.0, -150.0, 250.0], 90.0),
    ]
    for carrier, start, end, sweep_deg in small_edges:
        area = (
            2.0
            * math.pi
            * 11.0
            * 25.0
            * math.radians(sweep_deg)
        )
        records.append(
            record(
                face_key=carrier + "-face",
                carrier=carrier,
                geometry_type="Torus",
                center=[0.0, 0.0, (start[2] + end[2]) / 2.0],
                endpoints=[start, end],
                path_radius=25.0,
                area_mm2=area,
            )
        )

    terminals = [
        [200.0, -150.0, 0.0],
        [200.0, -150.0, 250.0],
    ]
    cylinder_edges = [
        ("cylinder-low", terminals[0], [170.0, -150.0, 0.0]),
        ("cylinder-high", [170.0, -150.0, 250.0], terminals[1]),
    ]
    for carrier, start, end in cylinder_edges:
        length = math.dist(start, end)
        records.append(
            record(
                face_key=carrier + "-face",
                carrier=carrier,
                geometry_type="Cylinder",
                center=[
                    (start[0] + end[0]) / 2.0,
                    (start[1] + end[1]) / 2.0,
                    (start[2] + end[2]) / 2.0,
                ],
                endpoints=[start, end],
                path_radius=None,
                area_mm2=2.0 * math.pi * 11.0 * length,
            )
        )

    inventory = {
        "ok": True,
        "measurement_source": "spaceclaim-v241-centerline-surfaces",
        "source_sha256": "source-hash",
        "measurement_path": "C:/results/coil_measurement.json",
        "pipe_outer_radius_mm": 11.0,
        "record_count": len(records),
        "records": records,
    }
    measurement = {
        "source_sha256": "source-hash",
        "outer_diameter_mm": 22.0,
        "terminal_faces": [
            {"center_mm": terminals[0], "signature": "terminal-low"},
            {"center_mm": terminals[1], "signature": "terminal-high"},
        ],
    }
    return inventory, measurement


def test_builds_single_ordered_15_carrier_path() -> None:
    inventory, measurement = synthetic_inventory()

    path = build_centerline_path(inventory, measurement)

    assert path["ok"] is True
    assert path["carrier_count"] == 15
    assert path["edge_count"] == 15
    assert path["node_count"] == 16
    assert path["component_count"] == 1
    assert path["endpoint_count"] == 2
    assert path["branch_count"] == 0
    assert path["duplicate_edge_count"] == 0
    assert path["terminal_match_count"] == 2
    assert len(path["ordered_edge_signatures"]) == 15
    main_edges = [
        edge for edge in path["edges"] if edge["role"] == "main_arc"
    ]
    assert len(main_edges) == 6
    assert all(edge["sweep_angle_deg"] == 320.0 for edge in main_edges)
    assert all(edge["arc_choice"] == "face-coverage-long" for edge in main_edges)
    assert path["total_path_length_mm"] > 7000.0
    assert centerline_path_is_complete(
        path,
        source_sha256="source-hash",
        measurement_path="C:/results/coil_measurement.json",
    )


def test_rejects_a_branch_added_to_the_carrier_graph() -> None:
    inventory, measurement = synthetic_inventory()
    broken = copy.deepcopy(inventory)
    broken["records"].append(
        record(
            face_key="branch-face",
            carrier="branch-cylinder",
            geometry_type="Cylinder",
            center=[225.0, 0.0, 0.0],
            endpoints=[[200.0, 0.0, 0.0], [250.0, 0.0, 0.0]],
            path_radius=None,
            area_mm2=2.0 * math.pi * 11.0 * 50.0,
        )
    )
    broken["record_count"] = len(broken["records"])

    path = build_centerline_path(broken, measurement)

    assert path["ok"] is False
    assert path["branch_count"] == 1
    assert path["endpoint_count"] == 3
    assert path["ordered_edge_signatures"] == []


def test_rejects_terminal_centers_that_do_not_match_graph_endpoints() -> None:
    inventory, measurement = synthetic_inventory()
    measurement["terminal_faces"][1]["center_mm"] = [999.0, 0.0, 0.0]

    path = build_centerline_path(inventory, measurement)

    assert path["ok"] is False
    assert path["terminal_match_count"] == 1


def test_face_coverage_disambiguates_a_semicircle_direction() -> None:
    frame = {
        "origin_mm": [0.0, 0.0, 0.0],
        "dir_x": [1.0, 0.0, 0.0],
        "dir_y": [0.0, 1.0, 0.0],
        "dir_z": [0.0, 0.0, 1.0],
    }
    endpoints = [[25.0, 0.0, 0.0], [-25.0, 0.0, 0.0]]

    upper = _main_arc_selection(
        [{"face_center_mm": [0.0, 25.0, 0.0]}], endpoints, frame
    )
    lower = _main_arc_selection(
        [{"face_center_mm": [0.0, -25.0, 0.0]}], endpoints, frame
    )

    assert upper is not None
    assert upper["direction_from_endpoint_a"] == "ccw"
    assert upper["sweep_angle_deg"] == 180.0
    assert lower is not None
    assert lower["direction_from_endpoint_a"] == "cw"
    assert lower["sweep_angle_deg"] == 180.0
