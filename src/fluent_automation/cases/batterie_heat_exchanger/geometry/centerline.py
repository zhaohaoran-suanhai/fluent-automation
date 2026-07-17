from __future__ import annotations

import math
from collections import defaultdict, deque
from collections.abc import Mapping, Sequence

POINT_TOLERANCE_MM = 0.01
RADIUS_TOLERANCE_MM = 0.01
EXPECTED_CARRIER_COUNT = 15
EXPECTED_MAIN_ARC_COUNT = 6
EXPECTED_CONNECTOR_ARC_COUNT = 7
EXPECTED_CYLINDER_COUNT = 2


def _vector(value: object) -> list[float] | None:
    if not isinstance(value, list) or len(value) != 3:
        return None
    if not all(
        isinstance(item, (int, float))
        and not isinstance(item, bool)
        and math.isfinite(float(item))
        for item in value
    ):
        return None
    return [float(item) for item in value]


def _distance(left: Sequence[float], right: Sequence[float]) -> float:
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(left, right, strict=True)))


def _dot(left: Sequence[float], right: Sequence[float]) -> float:
    return sum(a * b for a, b in zip(left, right, strict=True))


def _subtract(left: Sequence[float], right: Sequence[float]) -> list[float]:
    return [a - b for a, b in zip(left, right, strict=True)]


def _cluster_points(
    points: Sequence[Sequence[float]], *, tolerance_mm: float
) -> list[list[float]]:
    clusters: list[list[float]] = []
    for point in points:
        value = [float(item) for item in point]
        if any(_distance(value, existing) <= tolerance_mm for existing in clusters):
            continue
        clusters.append(value)
    return clusters


def _frame(record: Mapping[str, object]) -> dict[str, list[float]] | None:
    raw = record.get("frame")
    if not isinstance(raw, Mapping):
        return None
    values = {
        name: _vector(raw.get(name))
        for name in ("origin_mm", "dir_x", "dir_y", "dir_z")
    }
    if any(value is None for value in values.values()):
        return None
    return {name: value for name, value in values.items() if value is not None}


def _angle_deg(point: Sequence[float], frame: Mapping[str, Sequence[float]]) -> float:
    offset = _subtract(point, frame["origin_mm"])
    x_value = _dot(offset, frame["dir_x"])
    y_value = _dot(offset, frame["dir_y"])
    return math.degrees(math.atan2(y_value, x_value)) % 360.0


def _point_on_torus_path(
    point: Sequence[float],
    *,
    frame: Mapping[str, Sequence[float]],
    path_radius_mm: float,
    tolerance_mm: float,
) -> bool:
    offset = _subtract(point, frame["origin_mm"])
    plane_distance = abs(_dot(offset, frame["dir_z"]))
    x_value = _dot(offset, frame["dir_x"])
    y_value = _dot(offset, frame["dir_y"])
    radial = math.sqrt(x_value * x_value + y_value * y_value)
    return (
        plane_distance <= tolerance_mm
        and abs(radial - path_radius_mm) <= tolerance_mm
    )


def _carrier_boundary_points(
    records: Sequence[Mapping[str, object]], *, tolerance_mm: float
) -> list[list[float]]:
    points: list[list[float]] = []
    for record in records:
        circles = record.get("boundary_circles")
        if not isinstance(circles, list):
            continue
        for circle in circles:
            if not isinstance(circle, Mapping):
                continue
            center = _vector(circle.get("center_mm"))
            if center is not None:
                points.append(center)
    return _cluster_points(points, tolerance_mm=tolerance_mm)


def _surface_sweep_deg(records: Sequence[Mapping[str, object]]) -> float | None:
    first = records[0]
    pipe_radius = first.get("pipe_radius_mm")
    path_radius = first.get("path_radius_mm")
    if not isinstance(pipe_radius, (int, float)) or not isinstance(
        path_radius, (int, float)
    ):
        return None
    area = sum(float(record.get("area_mm2", 0.0)) for record in records)
    denominator = 2.0 * math.pi * float(pipe_radius) * float(path_radius)
    if denominator <= 0.0 or area <= 0.0:
        return None
    return math.degrees(area / denominator)


def _main_arc_selection(
    records: Sequence[Mapping[str, object]],
    endpoints: Sequence[Sequence[float]],
    frame: Mapping[str, Sequence[float]],
) -> dict[str, object] | None:
    if len(endpoints) != 2:
        return None
    angle_a = _angle_deg(endpoints[0], frame)
    angle_b = _angle_deg(endpoints[1], frame)
    ccw_sweep = (angle_b - angle_a) % 360.0
    if ccw_sweep <= 1.0e-9:
        return None
    face_angles: list[float] = []
    for record in records:
        center = _vector(record.get("face_center_mm"))
        if center is not None:
            face_angles.append(_angle_deg(center, frame))
    if not face_angles:
        return None
    ccw_count = sum(
        ((angle - angle_a) % 360.0) <= ccw_sweep for angle in face_angles
    )
    clockwise_count = len(face_angles) - ccw_count
    if ccw_count == clockwise_count:
        return None
    if ccw_count > clockwise_count:
        direction = "ccw"
        sweep = ccw_sweep
        selected_count = ccw_count
        other_count = clockwise_count
    else:
        direction = "cw"
        sweep = 360.0 - ccw_sweep
        selected_count = clockwise_count
        other_count = ccw_count
    return {
        "arc_choice": "face-coverage-long" if sweep > 180.0 else "face-coverage-short",
        "direction_from_endpoint_a": direction,
        "endpoint_a_angle_deg": round(angle_a, 9),
        "endpoint_b_angle_deg": round(angle_b, 9),
        "sweep_angle_deg": round(sweep, 9),
        "face_center_count": len(face_angles),
        "selected_arc_face_count": selected_count,
        "other_arc_face_count": other_count,
    }


def _component_count(adjacency: Mapping[int, set[int]]) -> int:
    remaining = set(adjacency)
    count = 0
    while remaining:
        count += 1
        queue = deque([remaining.pop()])
        while queue:
            node = queue.popleft()
            for neighbor in adjacency[node]:
                if neighbor in remaining:
                    remaining.remove(neighbor)
                    queue.append(neighbor)
    return count


def build_centerline_path(
    inventory: Mapping[str, object],
    measurement: Mapping[str, object],
    *,
    tolerance_mm: float = POINT_TOLERANCE_MM,
) -> dict[str, object]:
    records_raw = inventory.get("records")
    records = (
        [record for record in records_raw if isinstance(record, Mapping)]
        if isinstance(records_raw, list)
        else []
    )
    carriers: dict[str, list[Mapping[str, object]]] = defaultdict(list)
    for record in records:
        signature = record.get("carrier_signature")
        if isinstance(signature, str) and signature:
            carriers[signature].append(record)

    torus_radii = sorted(
        {
            round(float(group[0]["path_radius_mm"]), 9)
            for group in carriers.values()
            if group[0].get("geometry_type") == "Torus"
            and isinstance(group[0].get("path_radius_mm"), (int, float))
        }
    )
    main_radius = torus_radii[-1] if len(torus_radii) >= 2 else None
    connector_signatures = {
        signature
        for signature, group in carriers.items()
        if group[0].get("geometry_type") == "Torus"
        and main_radius is not None
        and abs(float(group[0]["path_radius_mm"]) - main_radius)
        > RADIUS_TOLERANCE_MM
    }
    main_signatures = {
        signature
        for signature, group in carriers.items()
        if group[0].get("geometry_type") == "Torus"
        and main_radius is not None
        and abs(float(group[0]["path_radius_mm"]) - main_radius)
        <= RADIUS_TOLERANCE_MM
    }
    cylinder_signatures = {
        signature
        for signature, group in carriers.items()
        if group[0].get("geometry_type") == "Cylinder"
    }

    connector_points: list[list[float]] = []
    for signature in sorted(connector_signatures):
        connector_points.extend(
            _carrier_boundary_points(
                carriers[signature], tolerance_mm=tolerance_mm
            )
        )
    connector_points = _cluster_points(
        connector_points, tolerance_mm=tolerance_mm
    )

    edge_specs: list[dict[str, object]] = []
    errors: list[str] = []
    for signature in sorted(carriers):
        group = carriers[signature]
        first = group[0]
        geometry_type = first.get("geometry_type")
        frame = _frame(first)
        path_radius_raw = first.get("path_radius_mm")
        endpoints: list[list[float]]
        role: str
        arc_data: dict[str, object] = {}
        if signature in main_signatures:
            role = "main_arc"
            if frame is None or not isinstance(path_radius_raw, (int, float)):
                endpoints = []
            else:
                endpoints = _cluster_points(
                    [
                        point
                        for point in connector_points
                        if _point_on_torus_path(
                            point,
                            frame=frame,
                            path_radius_mm=float(path_radius_raw),
                            tolerance_mm=tolerance_mm,
                        )
                    ],
                    tolerance_mm=tolerance_mm,
                )
                selection = _main_arc_selection(group, endpoints, frame)
                if selection is not None:
                    arc_data = selection
        elif signature in connector_signatures:
            role = "connector_arc"
            endpoints = _carrier_boundary_points(
                group, tolerance_mm=tolerance_mm
            )
            sweep = _surface_sweep_deg(group)
            if sweep is not None:
                arc_data = {
                    "arc_choice": "source-trimmed-surface",
                    "sweep_angle_deg": round(sweep, 9),
                }
                if frame is not None:
                    selection = _main_arc_selection(group, endpoints, frame)
                    if selection is not None:
                        arc_data.update(
                            {
                                "direction_from_endpoint_a": selection[
                                    "direction_from_endpoint_a"
                                ],
                                "endpoint_a_angle_deg": selection[
                                    "endpoint_a_angle_deg"
                                ],
                                "endpoint_b_angle_deg": selection[
                                    "endpoint_b_angle_deg"
                                ],
                                "face_center_count": selection[
                                    "face_center_count"
                                ],
                            }
                        )
        elif signature in cylinder_signatures:
            role = "terminal_straight"
            endpoints = _carrier_boundary_points(
                group, tolerance_mm=tolerance_mm
            )
        else:
            errors.append("unsupported carrier: " + signature)
            continue
        if len(endpoints) != 2:
            errors.append(
                f"carrier {signature} has {len(endpoints)} graph endpoints"
            )
            continue
        if geometry_type == "Cylinder":
            length = _distance(endpoints[0], endpoints[1])
        else:
            sweep = arc_data.get("sweep_angle_deg")
            if not isinstance(path_radius_raw, (int, float)) or not isinstance(
                sweep, (int, float)
            ):
                errors.append("carrier arc selection failed: " + signature)
                continue
            length = float(path_radius_raw) * math.radians(float(sweep))
        edge_specs.append(
            {
                "signature": signature,
                "geometry_type": geometry_type,
                "role": role,
                "frame": first.get("frame"),
                "path_radius_mm": path_radius_raw,
                "pipe_radius_mm": first.get("pipe_radius_mm"),
                "face_patch_count": len(group),
                "endpoints_mm": endpoints,
                "length_mm": round(length, 9),
                **arc_data,
            }
        )

    nodes: list[list[float]] = []

    def node_for(point: Sequence[float]) -> int:
        for index, existing in enumerate(nodes):
            if _distance(point, existing) <= tolerance_mm:
                return index
        nodes.append([float(value) for value in point])
        return len(nodes) - 1

    edges: list[dict[str, object]] = []
    pair_counts: dict[tuple[int, int], int] = defaultdict(int)
    adjacency_edges: dict[int, list[int]] = defaultdict(list)
    adjacency_nodes: dict[int, set[int]] = defaultdict(set)
    for edge in edge_specs:
        endpoints = edge["endpoints_mm"]
        left = node_for(endpoints[0])
        right = node_for(endpoints[1])
        pair = tuple(sorted((left, right)))
        pair_counts[pair] += 1
        edge_index = len(edges)
        enriched = {**edge, "node_ids": [left, right]}
        edges.append(enriched)
        adjacency_edges[left].append(edge_index)
        adjacency_edges[right].append(edge_index)
        adjacency_nodes[left].add(right)
        adjacency_nodes[right].add(left)
    for node_index in range(len(nodes)):
        adjacency_edges[node_index]
        adjacency_nodes[node_index]

    degrees = {node: len(edge_ids) for node, edge_ids in adjacency_edges.items()}
    endpoint_nodes = sorted(node for node, degree in degrees.items() if degree == 1)
    branch_nodes = sorted(node for node, degree in degrees.items() if degree > 2)
    duplicate_count = sum(count - 1 for count in pair_counts.values() if count > 1)
    components = _component_count(adjacency_nodes) if nodes else 0

    terminal_faces = measurement.get("terminal_faces")
    terminal_centers = []
    if isinstance(terminal_faces, list):
        for terminal in terminal_faces:
            if isinstance(terminal, Mapping):
                center = _vector(terminal.get("center_mm"))
                if center is not None:
                    terminal_centers.append(center)
    terminal_matches: list[dict[str, object]] = []
    matched_nodes: set[int] = set()
    for terminal_index, center in enumerate(terminal_centers):
        distances = sorted(
            (_distance(center, nodes[node]), node) for node in endpoint_nodes
        )
        if not distances or distances[0][0] > tolerance_mm:
            continue
        distance, node = distances[0]
        if node in matched_nodes:
            continue
        matched_nodes.add(node)
        terminal_matches.append(
            {
                "terminal_index": terminal_index,
                "node_id": node,
                "distance_mm": round(distance, 12),
            }
        )

    structural_ok = all(
        (
            not errors,
            len(carriers) == EXPECTED_CARRIER_COUNT,
            len(main_signatures) == EXPECTED_MAIN_ARC_COUNT,
            len(connector_signatures) == EXPECTED_CONNECTOR_ARC_COUNT,
            len(cylinder_signatures) == EXPECTED_CYLINDER_COUNT,
            len(edges) == EXPECTED_CARRIER_COUNT,
            components == 1,
            len(endpoint_nodes) == 2,
            not branch_nodes,
            duplicate_count == 0,
            len(terminal_matches) == 2,
        )
    )
    ordered_edges: list[str] = []
    ordered_nodes: list[int] = []
    if structural_ok:
        current = min(endpoint_nodes, key=lambda node: tuple(nodes[node]))
        visited: set[int] = set()
        ordered_nodes.append(current)
        while True:
            candidates = [
                edge_id
                for edge_id in adjacency_edges[current]
                if edge_id not in visited
            ]
            if not candidates:
                break
            if len(candidates) != 1:
                ordered_edges = []
                ordered_nodes = []
                break
            edge_id = candidates[0]
            visited.add(edge_id)
            edge = edges[edge_id]
            ordered_edges.append(str(edge["signature"]))
            left, right = edge["node_ids"]
            current = right if current == left else left
            ordered_nodes.append(current)
        if len(visited) != len(edges):
            ordered_edges = []
            ordered_nodes = []
    ok = structural_ok and len(ordered_edges) == len(edges)
    node_records = [
        {"node_id": index, "point_mm": point, "degree": degrees[index]}
        for index, point in enumerate(nodes)
    ]
    return {
        "ok": ok,
        "measurement_source": "host-graph-from-spaceclaim-v241-evidence",
        "source_sha256": inventory.get("source_sha256"),
        "measurement_path": inventory.get("measurement_path"),
        "tolerance_mm": tolerance_mm,
        "carrier_count": len(carriers),
        "main_arc_count": len(main_signatures),
        "connector_arc_count": len(connector_signatures),
        "cylinder_count": len(cylinder_signatures),
        "edge_count": len(edges),
        "node_count": len(nodes),
        "component_count": components,
        "endpoint_count": len(endpoint_nodes),
        "branch_count": len(branch_nodes),
        "duplicate_edge_count": duplicate_count,
        "terminal_match_count": len(terminal_matches),
        "terminal_matches": terminal_matches,
        "ordered_edge_signatures": ordered_edges,
        "ordered_node_ids": ordered_nodes,
        "total_path_length_mm": round(
            sum(float(edge["length_mm"]) for edge in edges), 9
        ),
        "nodes": node_records,
        "edges": edges,
        "errors": errors,
        "ready_for_centerline_sweep": ok,
        "ready_for_extraction": False,
    }


def centerline_path_is_complete(
    payload: Mapping[str, object],
    *,
    source_sha256: str,
    measurement_path: str,
) -> bool:
    edges = payload.get("edges")
    nodes = payload.get("nodes")
    ordered = payload.get("ordered_edge_signatures")
    if not all(
        (
            payload.get("ok") is True,
            payload.get("measurement_source")
            == "host-graph-from-spaceclaim-v241-evidence",
            payload.get("source_sha256") == source_sha256,
            payload.get("measurement_path") == measurement_path,
            payload.get("carrier_count") == EXPECTED_CARRIER_COUNT,
            payload.get("edge_count") == EXPECTED_CARRIER_COUNT,
            payload.get("node_count") == EXPECTED_CARRIER_COUNT + 1,
            payload.get("component_count") == 1,
            payload.get("endpoint_count") == 2,
            payload.get("branch_count") == 0,
            payload.get("duplicate_edge_count") == 0,
            payload.get("terminal_match_count") == 2,
            payload.get("main_arc_count") == EXPECTED_MAIN_ARC_COUNT,
            payload.get("connector_arc_count")
            == EXPECTED_CONNECTOR_ARC_COUNT,
            payload.get("cylinder_count") == EXPECTED_CYLINDER_COUNT,
            payload.get("ready_for_centerline_sweep") is True,
            payload.get("ready_for_extraction") is False,
            isinstance(edges, list),
            len(edges or ()) == EXPECTED_CARRIER_COUNT,
            isinstance(nodes, list),
            len(nodes or ()) == EXPECTED_CARRIER_COUNT + 1,
            isinstance(ordered, list),
            len(ordered or ()) == EXPECTED_CARRIER_COUNT,
            len(set(ordered or ())) == EXPECTED_CARRIER_COUNT,
            isinstance(payload.get("total_path_length_mm"), (int, float)),
            float(payload.get("total_path_length_mm", 0.0)) > 0.0,
        )
    ):
        return False
    main_edges = [
        edge
        for edge in edges
        if isinstance(edge, Mapping) and edge.get("role") == "main_arc"
    ]
    return len(main_edges) == EXPECTED_MAIN_ARC_COUNT and all(
        edge.get("arc_choice") == "face-coverage-long"
        and isinstance(edge.get("sweep_angle_deg"), (int, float))
        and 180.0 < float(edge["sweep_angle_deg"]) < 360.0
        for edge in main_edges
    )


__all__ = ["build_centerline_path", "centerline_path_is_complete"]
