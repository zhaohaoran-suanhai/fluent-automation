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
from SpaceClaim.Api.V241.Scripting.Commands import StitchFaces
from SpaceClaim.Api.V241.Scripting.Extensions import DocObjectExtensions
from SpaceClaim.Api.V241.Scripting.Helpers import MeasureHelper, ViewHelper
from SpaceClaim.Api.V241.Scripting.Selection import Selection


LENGTH_TO_MM = 1000.0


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
            if Selection.Create(left_edge).IsCoincident(right_edge.Master.Shape):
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
    Selection.Clear()

    report["ok"] = raw_complete
    write_json(request["measurement_path"], report)
except Exception as error:
    report["ok"] = False
    report["raw_measurements_complete"] = False
    report["error_type"] = type(error).__name__
    report["error"] = str(error)
    write_json(request["measurement_path"], report)
    raise
