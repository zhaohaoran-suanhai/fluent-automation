# Python Script, API Version = V241
# ruff: noqa
import json
import math
import os

from SpaceClaim.Api.V241 import Application, Document
from SpaceClaim.Api.V241.Geometry import Point
from SpaceClaim.Api.V241.Scripting.Commands import (
    CylinderBody,
    Fill,
    NamedSelection,
    StitchFaces,
    VolumeExtract,
)
from SpaceClaim.Api.V241.Scripting.Commands.CommandOptions import ExtrudeType
from SpaceClaim.Api.V241.Scripting.Extensions import PartExtensions
from SpaceClaim.Api.V241.Scripting.Helpers import MeasureHelper
from SpaceClaim.Api.V241.Scripting.Selection import Selection


LENGTH_TO_MM = 1000.0
INTERNAL_TOLERANCE = 1.0e-10
CHECK_NAMES = (
    "create_hollow_tube",
    "measure_hollow_tube",
    "stitch_problem_probe",
    "fill_caps",
    "volume_extract",
    "name_boundaries",
    "save_snapshot",
    "reload_snapshot",
    "point_containment",
)


def write_json(path, payload):
    with open(path, "w") as stream:
        json.dump(payload, stream, indent=2, ensure_ascii=True)


def type_name(value):
    return value.GetType().Name if value is not None else "None"


def master_or_self(value):
    return getattr(value, "Master", value)


def close(left, right, tolerance=INTERNAL_TOLERANCE):
    return abs(float(left) - float(right)) <= tolerance


def close_volume(left, right):
    left = float(left)
    right = float(right)
    scale = max(abs(left), abs(right), 1.0e-30)
    return abs(left - right) <= max(1.0e-12, scale * 1.0e-4)


def error_payload(error):
    return {
        "type": type(error).__name__,
        "message": repr(error),
    }


def create_fixture():
    document = Document.Create()
    outer = CylinderBody.Create(
        Point.Create(0, 0, 0),
        Point.Create(0.050, 0, 0),
        Point.Create(0.050, 0, 0.011),
        ExtrudeType.Add,
    )
    inner = CylinderBody.Create(
        Point.Create(0, 0, 0),
        Point.Create(0.050, 0, 0),
        Point.Create(0.050, 0, 0.010),
        ExtrudeType.Cut,
    )
    bodies = list(document.MainPart.Bodies)
    body = bodies[0] if len(bodies) == 1 else None
    fixture = {
        "document": document,
        "outer_result": outer,
        "inner_result": inner,
        "body": body,
        "cylindrical_faces": [],
        "planar_faces": [],
        "circular_edges": [],
        "inner_wall_faces": [],
        "inner_edges": [],
    }
    if body is None:
        return fixture
    for face in body.Faces:
        geometry = master_or_self(face).Shape.Geometry
        geometry_name = type_name(geometry)
        if geometry_name == "Cylinder":
            fixture["cylindrical_faces"].append(face)
            if close(float(geometry.Radius), 0.010):
                fixture["inner_wall_faces"].append(face)
        elif geometry_name == "Plane":
            fixture["planar_faces"].append(face)
        for edge in face.Edges:
            edge_geometry = master_or_self(edge).Shape.Geometry
            if type_name(edge_geometry) != "Circle":
                continue
            if edge not in fixture["circular_edges"]:
                fixture["circular_edges"].append(edge)
            if (
                close(float(edge_geometry.Radius), 0.010)
                and edge not in fixture["inner_edges"]
            ):
                fixture["inner_edges"].append(edge)
    return fixture


def body_volume(body):
    return float(master_or_self(body).Shape.Volume)


request_path = os.path.join(os.getcwd(), "spaceclaim_request.json")
with open(request_path) as stream:
    request = json.load(stream)

version = Application.Version
result = {
    "ok": False,
    "operation": "preprocess_doctor",
    "application_version": "{0}.{1}.{2}".format(
        version.MajorReleaseNumber,
        version.MinorReleaseNumber,
        version.ServicePack,
    ),
    "api_version": "V241",
    "checks": {},
    "errors": {},
    "measurements": {},
    "topology": {},
    "command_results": {},
}
state = {}


def run_check(name, operation):
    try:
        passed = operation() is True
        result["checks"][name] = passed
        if not passed:
            result["errors"][name] = {
                "type": "AcceptanceError",
                "message": "capability returned evidence outside its acceptance gate",
            }
    except Exception as error:
        result["checks"][name] = False
        result["errors"][name] = error_payload(error)


def create_hollow_tube():
    fixture = create_fixture()
    state["measure_fixture"] = fixture
    body = fixture["body"]
    result["topology"]["hollow_tube"] = {
        "body_count": len(list(fixture["document"].MainPart.Bodies)),
        "cylindrical_face_count": len(fixture["cylindrical_faces"]),
        "planar_annular_face_count": len(fixture["planar_faces"]),
        "circular_edge_count": len(fixture["circular_edges"]),
    }
    return (
        body is not None
        and len(fixture["cylindrical_faces"]) == 2
        and len(fixture["planar_faces"]) == 2
        and len(fixture["circular_edges"]) == 4
        and len(fixture["inner_wall_faces"]) == 1
        and len(fixture["inner_edges"]) == 2
    )


def measure_hollow_tube():
    fixture = state.get("measure_fixture")
    if fixture is None or fixture["body"] is None:
        return False
    cylinder_diameters = []
    for face in fixture["cylindrical_faces"]:
        geometry = master_or_self(face).Shape.Geometry
        measured = MeasureHelper.CylinderDiameter(Selection.Create(face))
        cylinder_diameters.append(float(measured))
        if not close(float(measured), float(geometry.Radius) * 2.0):
            return False
    circle_diameters = []
    for edge in fixture["circular_edges"]:
        geometry = master_or_self(edge).Shape.Geometry
        measured = MeasureHelper.CircleDiameter(Selection.Create(edge))
        circle_diameters.append(float(measured))
        if not close(float(measured), float(geometry.Radius) * 2.0):
            return False
    gap = MeasureHelper.MinDistanceBetweenObjects(
        fixture["planar_faces"][0], fixture["planar_faces"][1]
    )
    length = float(gap.Distance)
    sorted_cylinders = sorted(cylinder_diameters)
    result["measurements"].update(
        {
            "outer_diameter_mm": sorted_cylinders[-1] * LENGTH_TO_MM,
            "inner_diameter_mm": sorted_cylinders[0] * LENGTH_TO_MM,
            "length_mm": length * LENGTH_TO_MM,
            "circle_diameters_mm": [
                value * LENGTH_TO_MM for value in sorted(circle_diameters)
            ],
        }
    )
    return (
        len(sorted_cylinders) == 2
        and close(sorted_cylinders[0], 0.020)
        and close(sorted_cylinders[1], 0.022)
        and not math.isnan(length)
        and not math.isinf(length)
        and close(length, 0.050)
        and sum(close(value, 0.020) for value in circle_diameters) == 2
        and sum(close(value, 0.022) for value in circle_diameters) == 2
    )


def stitch_problem_probe():
    fixture = create_fixture()
    if fixture["body"] is None:
        return False
    command = StitchFaces(Selection.Create(list(fixture["body"].Faces)))
    problem_areas = list(command.FindProblemAreas())
    result["command_results"]["stitch_problem_count"] = len(problem_areas)
    return len(problem_areas) == 0


def fill_caps():
    fixture = create_fixture()
    if fixture["body"] is None or len(fixture["inner_edges"]) != 2:
        return False
    before_bodies = list(fixture["document"].MainPart.Bodies)
    for edge in fixture["inner_edges"]:
        Fill.Execute(Selection.Create(edge))
    after_bodies = list(fixture["document"].MainPart.Bodies)
    created_bodies = after_bodies[len(before_bodies) :]
    created_face_count = sum(len(list(body.Faces)) for body in created_bodies)
    result["command_results"]["fill_created_body_count"] = len(
        created_bodies
    )
    result["command_results"]["fill_created_face_count"] = created_face_count
    return len(created_bodies) == 2 and created_face_count == 2


def volume_extract():
    fixture = create_fixture()
    if (
        fixture["body"] is None
        or len(fixture["inner_edges"]) != 2
        or len(fixture["inner_wall_faces"]) != 1
    ):
        return False
    extract_result = VolumeExtract.Create(
        Selection.Create(fixture["inner_edges"]),
        Selection.Create(fixture["inner_wall_faces"]),
    )
    created_volumes = list(extract_result.CreatedVolumes)
    result["command_results"]["volume_extract_created_volume_count"] = len(
        created_volumes
    )
    if len(created_volumes) != 1:
        return False
    volume_body = getattr(created_volumes[0], "Body", created_volumes[0])
    volume = body_volume(volume_body)
    result["command_results"]["extracted_volume_internal"] = volume
    state["extract_fixture"] = fixture
    state["extract_result"] = extract_result
    state["volume_body"] = volume_body
    state["extracted_volume_internal"] = volume
    return volume > 0.0


def name_boundaries():
    body = state.get("volume_body")
    if body is None:
        return False
    planar_faces = []
    wall_faces = []
    for face in body.Faces:
        geometry_name = type_name(master_or_self(face).Shape.Geometry)
        if geometry_name == "Plane":
            planar_faces.append(face)
        elif geometry_name == "Cylinder":
            wall_faces.append(face)
    if len(planar_faces) != 2 or len(wall_faces) != 1:
        return False
    NamedSelection.Create(
        Selection.Create(body), Selection.Empty(), "doctor_fluid"
    )
    NamedSelection.Create(
        Selection.Create(planar_faces[0]), Selection.Empty(), "doctor_inlet"
    )
    NamedSelection.Create(
        Selection.Create(planar_faces[1]), Selection.Empty(), "doctor_outlet"
    )
    NamedSelection.Create(
        Selection.Create(wall_faces), Selection.Empty(), "doctor_wall"
    )
    groups = list(state["extract_fixture"]["document"].MainPart.Groups)
    names = sorted(group.Name for group in groups)
    result["topology"]["named_selections"] = names
    return names == sorted(
        ["doctor_fluid", "doctor_inlet", "doctor_outlet", "doctor_wall"]
    )


def save_snapshot():
    fixture = state.get("extract_fixture")
    if fixture is None:
        return False
    fixture["document"].SaveAsSnapshot(request["scdoc_path"])
    return (
        os.path.isfile(request["scdoc_path"])
        and os.path.getsize(request["scdoc_path"]) > 0
    )


def reload_snapshot():
    if not os.path.isfile(request["scdoc_path"]):
        return False
    reloaded = Document.Open(request["scdoc_path"], None)
    if reloaded is None:
        return False
    bodies = list(PartExtensions.GetAllBodies(reloaded.MainPart))
    groups = list(reloaded.MainPart.Groups)
    names = sorted(group.Name for group in groups)
    expected_names = sorted(
        ["doctor_fluid", "doctor_inlet", "doctor_outlet", "doctor_wall"]
    )
    positive_volumes = [body_volume(body) for body in bodies if body_volume(body) > 0.0]
    original_volume = state.get("extracted_volume_internal", 0.0)
    repeated = any(
        close_volume(value, original_volume) for value in positive_volumes
    )
    result["topology"]["reload"] = {
        "body_count": len(bodies),
        "named_selections": names,
        "positive_volume_count": len(positive_volumes),
        "positive_volumes_internal": positive_volumes,
        "original_volume_internal": original_volume,
        "volume_repeatable": repeated,
    }
    return len(bodies) == 2 and names == expected_names and repeated


def point_containment():
    fixture = create_fixture()
    body = fixture["body"]
    if body is None:
        return False
    shape = master_or_self(body).Shape
    wall_point_inside = bool(
        shape.ContainsPoint(Point.Create(0.025, 0, 0.0105))
    )
    bore_point_inside = bool(
        shape.ContainsPoint(Point.Create(0.025, 0, 0.0))
    )
    exterior_point_inside = bool(
        shape.ContainsPoint(Point.Create(0.025, 0, 0.012))
    )
    result["command_results"]["point_containment"] = {
        "wall_point_inside": wall_point_inside,
        "bore_point_inside": bore_point_inside,
        "exterior_point_inside": exterior_point_inside,
    }
    return (
        wall_point_inside is True
        and bore_point_inside is False
        and exterior_point_inside is False
    )


run_check("create_hollow_tube", create_hollow_tube)
run_check("measure_hollow_tube", measure_hollow_tube)
run_check("stitch_problem_probe", stitch_problem_probe)
run_check("fill_caps", fill_caps)
run_check("volume_extract", volume_extract)
run_check("name_boundaries", name_boundaries)
run_check("save_snapshot", save_snapshot)
run_check("reload_snapshot", reload_snapshot)
run_check("point_containment", point_containment)

result["ok"] = all(result["checks"].get(name) is True for name in CHECK_NAMES)
write_json(request["result_path"], result)
