# Python Script, API Version = V241
# ruff: noqa
import json
import os

from SpaceClaim.Api.V241 import (
    Application,
    Document,
    IComponent,
    IDesignBody,
    Window,
    WindowExportFormat,
)
from SpaceClaim.Api.V241.Geometry import Point
from SpaceClaim.Api.V241.Scripting.Commands import NamedSelection, StitchFaces
from SpaceClaim.Api.V241.Scripting.Extensions import DocObjectExtensions
from SpaceClaim.Api.V241.Scripting.Helpers import MeasureHelper, ViewHelper
from SpaceClaim.Api.V241.Scripting.Selection import Selection


LENGTH_TO_MM = 1000.0
COINCIDENCE_TOLERANCE_MM = 1.0e-6
CAP_COUNT = 12
PROBE_OFFSET_FACTORS = (0.25, 0.5)
CENTERLINE_RADIUS_TOLERANCE_MM = 0.01
REVIEW_GROUP_NAMES = (
    "review_terminal_1",
    "review_terminal_2",
    "review_inner_component_1",
    "review_inner_component_2",
    "review_planar_candidates",
    "review_first_blocking_caps",
)


def write_json(path, payload):
    with open(path, "w") as stream:
        json.dump(payload, stream, indent=2, ensure_ascii=True)


def type_name(value):
    return value.GetType().Name if value is not None else "None"


def object_key(value):
    try:
        return str(value.Moniker)
    except Exception:
        return str(value.GetHashCode())


def unique_objects(values):
    by_key = {}
    for value in values:
        by_key[object_key(value)] = value
    return [by_key[key] for key in sorted(by_key)]


def xyz(value, scale):
    return [float(value.X) * scale, float(value.Y) * scale, float(value.Z) * scale]


def median(values):
    ordered = sorted(values)
    count = len(ordered)
    if count == 0:
        return None
    middle = count // 2
    if count % 2:
        return float(ordered[middle])
    return (float(ordered[middle - 1]) + float(ordered[middle])) / 2.0


def all_equal(values):
    if not values:
        return False
    first = values[0]
    return all(value == first for value in values)


def circle_diameter_mm(edge):
    value = MeasureHelper.CircleDiameter(Selection.Create(edge))
    if value is None:
        return None
    return float(value) * LENGTH_TO_MM


def cylinder_diameter_mm(face):
    value = MeasureHelper.CylinderDiameter(Selection.Create(face))
    if value is None:
        return None
    return float(value) * LENGTH_TO_MM


def face_center_and_normal(face):
    shape = face.Master.Shape
    geometry = shape.Geometry
    transform = DocObjectExtensions.GetTransformToMaster(face)
    box = shape.GetBoundingBox(transform, True)
    return (
        xyz(box.Center, LENGTH_TO_MM),
        xyz(transform * geometry.Frame.DirZ, 1.0),
    )


def adjacent_cylinder(face, edge):
    candidates = []
    for adjacent in edge.Faces:
        if object_key(adjacent) == object_key(face):
            continue
        if type_name(adjacent.Master.Shape.Geometry) == "Cylinder":
            candidates.append(adjacent)
    return candidates[0] if len(candidates) == 1 else None


def coincident_annular_faces(left, right):
    left_edges = list(left.Edges)
    right_edges = list(right.Edges)
    if len(left_edges) != 2 or len(right_edges) != 2:
        return False
    unmatched = list(right_edges)
    for left_edge in left_edges:
        matched = None
        for right_edge in unmatched:
            left_diameter = circle_diameter_mm(left_edge)
            right_diameter = circle_diameter_mm(right_edge)
            gap = MeasureHelper.MinDistanceBetweenObjects(left_edge, right_edge)
            distance_mm = float(gap.Distance) * LENGTH_TO_MM
            if (
                left_diameter is not None
                and right_diameter is not None
                and abs(left_diameter - right_diameter)
                <= COINCIDENCE_TOLERANCE_MM
                and abs(distance_mm) <= COINCIDENCE_TOLERANCE_MM
            ):
                matched = right_edge
                break
        if matched is None:
            return False
        unmatched.remove(matched)
    return len(unmatched) == 0


def geometric_signature(record):
    values = [
        record["inner_diameter_mm"],
        record["outer_diameter_mm"],
    ]
    values.extend(record["center_mm"])
    values.extend(record["normal"])
    return "|".join(
        "{0:.15g}".format(float(value)) for value in values
    )


def cap_signature(diameter_mm, center_mm, normal):
    values = [diameter_mm]
    values.extend(center_mm)
    values.extend(normal)
    return "|".join(
        "{0:.15g}".format(float(value)) for value in values
    )


def offset_point(center_mm, normal, offset_mm, direction):
    return Point.Create(
        (float(center_mm[0]) + direction * float(normal[0]) * offset_mm)
        / LENGTH_TO_MM,
        (float(center_mm[1]) + direction * float(normal[1]) * offset_mm)
        / LENGTH_TO_MM,
        (float(center_mm[2]) + direction * float(normal[2]) * offset_mm)
        / LENGTH_TO_MM,
    )


def classify_probe_pairs(pairs):
    if all(not plus and not minus for plus, minus in pairs):
        return "void_to_void"
    if all(plus and minus for plus, minus in pairs):
        return "solid_to_solid"
    if all(plus != minus for plus, minus in pairs):
        return "void_to_solid"
    return "ambiguous"


def cap_distribution(records):
    unique_counts = []
    for axis in range(3):
        unique_counts.append(
            len(set(round(record["center_mm"][axis], 9) for record in records))
        )
    level_axis = max(range(3), key=lambda axis: unique_counts[axis])
    columns = {}
    for record in records:
        key = tuple(
            round(record["center_mm"][axis], 9)
            for axis in range(3)
            if axis != level_axis
        )
        columns.setdefault(key, []).append(record)
    return {
        "level_axis": ("x", "y", "z")[level_axis],
        "column_count": len(columns),
        "level_counts": sorted(len(values) for values in columns.values()),
    }


def geometry_frame_record(face, geometry):
    transform = DocObjectExtensions.GetTransformToMaster(face)
    frame = geometry.Frame
    return {
        "origin_mm": xyz(transform * frame.Origin, LENGTH_TO_MM),
        "dir_x": xyz(transform * frame.DirX, 1.0),
        "dir_y": xyz(transform * frame.DirY, 1.0),
        "dir_z": xyz(transform * frame.DirZ, 1.0),
    }


def boundary_circle_records(face, expected_diameter_mm):
    records = []
    for edge in face.Edges:
        geometry = edge.Master.Shape.Geometry
        if type_name(geometry) != "Circle":
            continue
        diameter_mm = circle_diameter_mm(edge)
        if (
            diameter_mm is None
            or abs(diameter_mm - expected_diameter_mm)
            > CENTERLINE_RADIUS_TOLERANCE_MM * 2.0
        ):
            continue
        transform = DocObjectExtensions.GetTransformToMaster(edge)
        records.append(
            {
                "center_mm": xyz(
                    transform * geometry.Frame.Origin, LENGTH_TO_MM
                ),
                "diameter_mm": diameter_mm,
            }
        )
    unique = {}
    for record in records:
        signature = "|".join(
            "{0:.12g}".format(float(value))
            for value in record["center_mm"] + [record["diameter_mm"]]
        )
        unique[signature] = record
    return [unique[key] for key in sorted(unique)]


def canonical_direction(values):
    result = [float(value) for value in values]
    for value in result:
        if abs(value) <= 1.0e-12:
            continue
        if value < 0.0:
            return [-item for item in result]
        break
    return result


def centerline_carrier_signature(record):
    values = [record["geometry_type"], record["pipe_radius_mm"]]
    if record["path_radius_mm"] is not None:
        values.append(record["path_radius_mm"])
    values.extend(record["frame"]["origin_mm"])
    values.extend(canonical_direction(record["frame"]["dir_z"]))
    return "|".join(
        str(value) if isinstance(value, str) else "{0:.15g}".format(float(value))
        for value in values
    )


def build_centerline_surface_inventory(
    bodies, outer_diameter_mm, source_sha256, measurement_path
):
    expected_radius_mm = outer_diameter_mm / 2.0
    records = []
    selected_faces = []
    errors = []
    for body in bodies:
        for face in body.Faces:
            geometry = face.Master.Shape.Geometry
            geometry_type = type_name(geometry)
            if geometry_type == "Cylinder":
                pipe_radius_mm = float(geometry.Radius) * LENGTH_TO_MM
                path_radius_mm = None
            elif geometry_type == "Torus":
                pipe_radius_mm = float(geometry.MinorRadius) * LENGTH_TO_MM
                path_radius_mm = float(geometry.MajorRadius) * LENGTH_TO_MM
            else:
                continue
            if (
                abs(pipe_radius_mm - expected_radius_mm)
                > CENTERLINE_RADIUS_TOLERANCE_MM
            ):
                continue
            try:
                record = {
                    "face_key": object_key(face),
                    "geometry_type": geometry_type,
                    "area_mm2": float(face.Master.Shape.Area) * 1000000.0,
                    "face_center_mm": xyz(
                        face.Master.Shape.GetBoundingBox(
                            DocObjectExtensions.GetTransformToMaster(face),
                            True,
                        ).Center,
                        LENGTH_TO_MM,
                    ),
                    "frame": geometry_frame_record(face, geometry),
                    "pipe_radius_mm": pipe_radius_mm,
                    "path_radius_mm": path_radius_mm,
                    "boundary_circles": boundary_circle_records(
                        face, outer_diameter_mm
                    ),
                }
                record["carrier_signature"] = (
                    centerline_carrier_signature(record)
                )
                records.append(record)
                selected_faces.append(face)
            except Exception as error:
                errors.append(
                    geometry_type + " surface inventory failed: " + str(error)
                )
    records = sorted(records, key=lambda record: record["face_key"])
    return (
        {
            "ok": bool(records) and not errors,
            "measurement_source": "spaceclaim-v241-centerline-surfaces",
            "source_sha256": source_sha256,
            "measurement_path": measurement_path,
            "pipe_outer_radius_mm": expected_radius_mm,
            "record_count": len(records),
            "records": records,
            "errors": errors,
        },
        unique_objects(selected_faces),
    )


def build_curved_components(seed_faces):
    components = []
    face_to_component = {}
    remaining = dict((object_key(face), face) for face in seed_faces)
    while remaining:
        start_key = sorted(remaining)[0]
        start = remaining.pop(start_key)
        queue = [start]
        component = []
        visited = set()
        while queue:
            face = queue.pop(0)
            key = object_key(face)
            if key in visited:
                continue
            visited.add(key)
            component.append(face)
            for edge in face.Edges:
                for adjacent in edge.Faces:
                    geometry_name = type_name(adjacent.Master.Shape.Geometry)
                    adjacent_key = object_key(adjacent)
                    if geometry_name == "Plane" or adjacent_key in visited:
                        continue
                    queue.append(adjacent)
                    if adjacent_key in remaining:
                        remaining.pop(adjacent_key)
        index = len(components)
        components.append(component)
        for face in component:
            face_to_component[object_key(face)] = index
        for key in list(remaining):
            if key in visited:
                remaining.pop(key)
    return components, face_to_component


def connected_component_count(node_count, links):
    if node_count == 0:
        return 0
    adjacency = dict((index, set()) for index in range(node_count))
    for left, right in links:
        adjacency[left].add(right)
        adjacency[right].add(left)
    remaining = set(adjacency)
    count = 0
    while remaining:
        count += 1
        queue = [remaining.pop()]
        while queue:
            node = queue.pop(0)
            for neighbor in adjacency[node]:
                if neighbor in remaining:
                    remaining.remove(neighbor)
                    queue.append(neighbor)
    return count


def create_review_group(name, values):
    if not values:
        raise ValueError("review group is empty: " + name)
    result = NamedSelection.Create(
        Selection.Create(values), Selection.Empty(), name
    )
    group = result.CreatedNamedSelection
    if group is None or group.Name != name:
        raise ValueError("review group was not created: " + name)
    return group


def export_review_view(window, values, output_path):
    Selection.Clear()
    Selection.Create(values).SetActive()
    ViewHelper.SetProjection(ViewHelper.ViewProjection.Trimetric, True, False)
    window.ZoomSelection()
    window.RefreshRendering()
    window.Export(WindowExportFormat.Png, output_path)


request_path = os.path.join(os.getcwd(), "spaceclaim_request.json")
with open(request_path) as stream:
    request = json.load(stream)

version = Application.Version
report = {
    "ok": False,
    "operation": "coil_measurement",
    "measurement_source": "spaceclaim-v241",
    "application_version": "{0}.{1}.{2}".format(
        version.MajorReleaseNumber,
        version.MinorReleaseNumber,
        version.ServicePack,
    ),
    "api_version": "V241",
    "source_path": request["source_path"],
    "source_sha256": request["source_sha256"],
    "source_unit": "unknown",
    "warnings": [],
}

try:
    with open(request["source_path"], "rb") as stream:
        unit_header = stream.read(1024 * 1024)
    if "SI_UNIT(.MILLI.,.METRE.)" in unit_header:
        report["source_unit"] = "mm"
    else:
        report["warnings"].append("millimetre STEP marker not found")

    document = Document.Open(request["source_path"], None)
    document.SaveAsSnapshot(request["measurement_scdoc_path"])
    root = document.MainPart
    bodies = list(root.Bodies)
    bodies.extend(list(root.GetDescendants[IDesignBody]()))
    bodies = unique_objects(bodies)
    components = list(root.Components)
    components.extend(list(root.GetDescendants[IComponent]()))
    components = unique_objects(components)

    annular_faces = []
    annular_records = []
    inner_seed_faces = []
    inner_face_by_annular_key = {}
    single_circle_planar = []
    wall_distances = []
    inner_diameters = []
    outer_diameters = []

    for body_index, body in enumerate(bodies):
        for face_index, face in enumerate(body.Faces):
            if type_name(face.Master.Shape.Geometry) != "Plane":
                continue
            circular = []
            for edge in face.Edges:
                if type_name(edge.Master.Shape.Geometry) == "Circle":
                    diameter = circle_diameter_mm(edge)
                    if diameter is not None:
                        circular.append((diameter, edge))
            if len(circular) == 1 and len(list(face.Edges)) == 1:
                center, normal = face_center_and_normal(face)
                single_circle_planar.append(
                    {
                        "face": face,
                        "edge": circular[0][1],
                        "body": body,
                        "diameter_mm": circular[0][0],
                        "center_mm": center,
                        "normal": normal,
                    }
                )
                continue
            if len(circular) != 2 or len(list(face.Edges)) != 2:
                continue
            circular.sort(key=lambda item: item[0])
            inner_diameter, inner_edge = circular[0]
            outer_diameter, outer_edge = circular[1]
            inner_cylinder = adjacent_cylinder(face, inner_edge)
            outer_cylinder = adjacent_cylinder(face, outer_edge)
            center, normal = face_center_and_normal(face)
            wall_distance = None
            inner_cylinder_diameter = None
            outer_cylinder_diameter = None
            if inner_cylinder is not None:
                inner_cylinder_diameter = cylinder_diameter_mm(inner_cylinder)
                inner_seed_faces.append(inner_cylinder)
                inner_face_by_annular_key[object_key(face)] = inner_cylinder
            if outer_cylinder is not None:
                outer_cylinder_diameter = cylinder_diameter_mm(outer_cylinder)
            if inner_cylinder is not None and outer_cylinder is not None:
                gap = MeasureHelper.MinDistanceBetweenObjects(
                    inner_cylinder, outer_cylinder
                )
                wall_distance = float(gap.Distance) * LENGTH_TO_MM
                wall_distances.append(wall_distance)
            inner_diameters.append(inner_diameter)
            outer_diameters.append(outer_diameter)
            adjacent_selection = Selection.Create(face).ConvertToAdjacent()
            record = {
                "candidate_id": "annular-%03d" % (len(annular_records) + 1),
                "body_index": body_index,
                "face_index": face_index,
                "body_name": str(body.Name),
                "face_key": object_key(face),
                "inner_diameter_mm": inner_diameter,
                "outer_diameter_mm": outer_diameter,
                "inner_cylinder_diameter_mm": inner_cylinder_diameter,
                "outer_cylinder_diameter_mm": outer_cylinder_diameter,
                "wall_thickness_mm": wall_distance,
                "area_mm2": float(face.Master.Shape.Area) * 1000000.0,
                "center_mm": center,
                "normal": normal,
                "adjacent_selection_valid": adjacent_selection.IsValid(),
            }
            record["signature"] = geometric_signature(record)
            annular_faces.append(face)
            annular_records.append(record)

    matches = dict((index, []) for index in range(len(annular_faces)))
    for left_index in range(len(annular_faces)):
        for right_index in range(left_index + 1, len(annular_faces)):
            if coincident_annular_faces(
                annular_faces[left_index], annular_faces[right_index]
            ):
                matches[left_index].append(right_index)
                matches[right_index].append(left_index)

    interface_pairs = []
    paired = set()
    ambiguous_indexes = []
    for index in range(len(annular_faces)):
        if len(matches[index]) > 1:
            ambiguous_indexes.append(index)
            continue
        if len(matches[index]) == 1:
            other = matches[index][0]
            if len(matches[other]) == 1 and index < other:
                interface_pairs.append((index, other))
                paired.add(index)
                paired.add(other)
    terminal_indexes = [
        index
        for index in range(len(annular_faces))
        if index not in paired and index not in ambiguous_indexes
    ]

    curved_components, face_to_component = build_curved_components(
        unique_objects(inner_seed_faces)
    )
    component_links = []
    unjoined_interface_count = 0
    interface_records = []
    interface_edges = []
    for left_index, right_index in interface_pairs:
        left_face = annular_faces[left_index]
        right_face = annular_faces[right_index]
        left_inner = inner_face_by_annular_key.get(object_key(left_face))
        right_inner = inner_face_by_annular_key.get(object_key(right_face))
        left_component = (
            face_to_component.get(object_key(left_inner))
            if left_inner is not None
            else None
        )
        right_component = (
            face_to_component.get(object_key(right_inner))
            if right_inner is not None
            else None
        )
        if left_component is not None and right_component is not None:
            component_links.append((left_component, right_component))
            if left_component != right_component:
                unjoined_interface_count += 1
        interface_edges.extend(list(left_face.Edges))
        interface_edges.extend(list(right_face.Edges))
        interface_records.append(
            {
                "left": annular_records[left_index]["signature"],
                "right": annular_records[right_index]["signature"],
                "left_component": left_component,
                "right_component": right_component,
            }
        )

    virtual_component_count = connected_component_count(
        len(curved_components), component_links
    )
    stitch_probe_ok = True
    stitch_problem_count = 0
    if interface_edges:
        try:
            command = StitchFaces(Selection.Create(unique_objects(interface_edges)))
            stitch_problem_count = len(list(command.FindProblemAreas()))
        except Exception as error:
            stitch_probe_ok = False
            report["warnings"].append(
                "stitch problem-area probe failed: " + str(error)
            )

    inner_value = median(inner_diameters)
    outer_value = median(outer_diameters)
    wall_value = median(wall_distances)
    dimension_consistency_ok = all(
        (
            all_equal(inner_diameters),
            all_equal(outer_diameters),
            all_equal(wall_distances),
            inner_value is not None,
            outer_value is not None,
            wall_value is not None,
        )
    )
    unclassified_count = len(ambiguous_indexes)
    if len(terminal_indexes) != 2:
        unclassified_count += abs(len(terminal_indexes) - 2)
    terminals = [annular_records[index] for index in terminal_indexes]
    for index, record in enumerate(annular_records):
        if index in terminal_indexes:
            record["classification"] = "terminal_candidate"
        elif index in paired:
            record["classification"] = "coincident_interface"
        else:
            record["classification"] = "unclassified"

    report.update(
        {
            "body_count": len(bodies),
            "component_count": len(components),
            "annular_candidate_count": len(annular_records),
            "annular_faces": annular_records,
            "interface_pairs": interface_records,
            "unjoined_interface_count": unjoined_interface_count,
            "stitch_probe_ok": stitch_probe_ok,
            "stitch_problem_count": stitch_problem_count,
            "topological_inner_wall_component_count": len(
                curved_components
            ),
            "connected_inner_wall_count": virtual_component_count,
            "connected_coil_count": virtual_component_count,
            "true_terminal_count": len(terminals),
            "terminal_faces": terminals,
            "unclassified_interface_count": unclassified_count,
            "inner_diameter_mm": inner_value,
            "outer_diameter_mm": outer_value,
            "wall_thickness_mm": wall_value,
            "dimension_consistency_ok": dimension_consistency_ok,
            "measurement_spread": {
                "inner_diameter_mm": (
                    max(inner_diameters) - min(inner_diameters)
                    if inner_diameters
                    else None
                ),
                "outer_diameter_mm": (
                    max(outer_diameters) - min(outer_diameters)
                    if outer_diameters
                    else None
                ),
                "wall_thickness_mm": (
                    max(wall_distances) - min(wall_distances)
                    if wall_distances
                    else None
                ),
            },
        }
    )
    raw_complete = all(
        (
            report["source_unit"] == "mm",
            len(bodies) > 0,
            len(annular_records) > 0,
            inner_value is not None,
            outer_value is not None,
            wall_value is not None,
            stitch_probe_ok,
        )
    )
    report["raw_measurements_complete"] = raw_complete

    terminal_face_indexes = sorted(
        terminal_indexes,
        key=lambda index: annular_records[index]["signature"],
    )
    terminal_faces = [annular_faces[index] for index in terminal_face_indexes]
    planar_candidates = []
    planar_candidate_records = []
    first_blocking_caps = []
    inner_component_face_keys = set()
    for component in curved_components:
        for face in component:
            inner_component_face_keys.add(object_key(face))
    if inner_value is not None:
        for candidate in single_circle_planar:
            if (
                abs(candidate["diameter_mm"] - inner_value)
                > COINCIDENCE_TOLERANCE_MM
            ):
                continue
            planar_candidates.append(candidate["face"])
            adjacent_geometry_types = sorted(
                set(
                    type_name(adjacent.Master.Shape.Geometry)
                    for adjacent in candidate["edge"].Faces
                    if object_key(adjacent) != object_key(candidate["face"])
                )
            )
            planar_candidate_records.append(
                {
                    "face": candidate["face"],
                    "body": candidate["body"],
                    "diameter_mm": candidate["diameter_mm"],
                    "area_mm2": float(candidate["face"].Master.Shape.Area)
                    * 1000000.0,
                    "center_mm": candidate["center_mm"],
                    "normal": candidate["normal"],
                    "adjacent_geometry_types": adjacent_geometry_types,
                }
            )
            for adjacent in candidate["edge"].Faces:
                if object_key(adjacent) in inner_component_face_keys:
                    first_blocking_caps.append(candidate["face"])
                    break

    if len(terminal_faces) != 2:
        raise ValueError("manual review requires exactly two terminal faces")
    if len(curved_components) != 2:
        raise ValueError("manual review requires exactly two inner components")
    planar_candidates = unique_objects(planar_candidates)
    first_blocking_caps = unique_objects(first_blocking_caps)
    probe_offsets_mm = [
        wall_value * factor for factor in PROBE_OFFSET_FACTORS
    ]
    cap_records = []
    for candidate in sorted(
        planar_candidate_records,
        key=lambda value: cap_signature(
            value["diameter_mm"], value["center_mm"], value["normal"]
        ),
    ):
        shape = candidate["body"].Master.Shape
        probes = []
        pairs = []
        for offset_mm in probe_offsets_mm:
            plus_inside = bool(
                shape.ContainsPoint(
                    offset_point(
                        candidate["center_mm"],
                        candidate["normal"],
                        offset_mm,
                        1.0,
                    )
                )
            )
            minus_inside = bool(
                shape.ContainsPoint(
                    offset_point(
                        candidate["center_mm"],
                        candidate["normal"],
                        offset_mm,
                        -1.0,
                    )
                )
            )
            pairs.append((plus_inside, minus_inside))
            probes.append(
                {
                    "offset_mm": offset_mm,
                    "plus_inside": plus_inside,
                    "minus_inside": minus_inside,
                }
            )
        cap_records.append(
            {
                "signature": cap_signature(
                    candidate["diameter_mm"],
                    candidate["center_mm"],
                    candidate["normal"],
                ),
                "diameter_mm": candidate["diameter_mm"],
                "area_mm2": candidate["area_mm2"],
                "center_mm": candidate["center_mm"],
                "normal": candidate["normal"],
                "adjacent_geometry_types": candidate[
                    "adjacent_geometry_types"
                ],
                "probes": probes,
                "classification": classify_probe_pairs(pairs),
            }
        )
    occupancy = {
        "ok": (
            len(cap_records) == CAP_COUNT
            and all(
                record["classification"] != "ambiguous"
                for record in cap_records
            )
        ),
        "measurement_source": "spaceclaim-v241-point-containment",
        "source_sha256": request["source_sha256"],
        "measurement_path": request["measurement_path"],
        "candidate_count": len(cap_records),
        "probe_offsets_mm": probe_offsets_mm,
        "distribution": cap_distribution(cap_records),
        "records": cap_records,
    }
    write_json(request["cap_occupancy_path"], occupancy)
    centerline_inventory, centerline_surfaces = (
        build_centerline_surface_inventory(
            bodies,
            outer_value,
            request["source_sha256"],
            request["measurement_path"],
        )
    )
    write_json(
        request["centerline_surface_inventory_path"],
        centerline_inventory,
    )
    if not centerline_surfaces:
        raise ValueError("centerline surface inventory is empty")
    review_groups = (
        ("review_terminal_1", [terminal_faces[0]]),
        ("review_terminal_2", [terminal_faces[1]]),
        ("review_inner_component_1", curved_components[0]),
        ("review_inner_component_2", curved_components[1]),
        ("review_planar_candidates", planar_candidates),
        ("review_first_blocking_caps", first_blocking_caps),
    )
    group_member_counts = {}
    for name, values in review_groups:
        create_review_group(name, values)
        group_member_counts[name] = len(values)
    if tuple(name for name, _values in review_groups) != REVIEW_GROUP_NAMES:
        raise ValueError("manual review group order changed")

    review_manifest = {
        "ok": True,
        "source_sha256": request["source_sha256"],
        "measurement_path": request["measurement_path"],
        "group_member_counts": group_member_counts,
        "review_order": list(REVIEW_GROUP_NAMES),
        "forbidden_actions": [
            "Stitch",
            "Combine",
            "Fill",
            "Volume Extract",
            "Delete",
        ],
    }
    write_json(request["review_manifest_path"], review_manifest)

    window = Window.ActiveWindow
    views = (
        (ViewHelper.ViewProjection.Trimetric, request["view_trimetric_path"]),
        (ViewHelper.ViewProjection.Front, request["view_front_path"]),
        (ViewHelper.ViewProjection.Right, request["view_right_path"]),
        (ViewHelper.ViewProjection.Top, request["view_top_path"]),
    )
    for projection, output_path in views:
        Selection.Clear()
        ViewHelper.SetProjection(projection, True, False)
        window.ZoomExtents()
        window.RefreshRendering()
        window.Export(WindowExportFormat.Png, output_path)
    if annular_faces:
        Selection.Create(annular_faces).SetActive()
    ViewHelper.SetProjection(ViewHelper.ViewProjection.Trimetric, True, False)
    window.ZoomExtents()
    window.RefreshRendering()
    window.Export(
        WindowExportFormat.Png, request["view_annular_candidates_path"]
    )
    export_review_view(
        window,
        terminal_faces,
        request["view_review_terminals_path"],
    )
    export_review_view(
        window,
        curved_components[0],
        request["view_review_inner_component_1_path"],
    )
    export_review_view(
        window,
        curved_components[1],
        request["view_review_inner_component_2_path"],
    )
    export_review_view(
        window,
        first_blocking_caps,
        request["view_review_first_blocking_caps_path"],
    )
    export_review_view(
        window,
        planar_candidates,
        request["view_review_all_caps_path"],
    )
    export_review_view(
        window,
        centerline_surfaces,
        request["view_review_centerline_surfaces_path"],
    )
    Selection.Clear()

    document.SaveAsSnapshot(request["review_scdoc_path"])
    report["review_package"] = {
        "group_member_counts": group_member_counts,
        "review_manifest_path": request["review_manifest_path"],
        "review_scdoc_path": request["review_scdoc_path"],
    }

    report["ok"] = raw_complete
    write_json(request["measurement_path"], report)
except Exception as error:
    report["ok"] = False
    report["raw_measurements_complete"] = False
    report["error_type"] = type(error).__name__
    report["error"] = str(error)
    write_json(request["measurement_path"], report)
    raise
