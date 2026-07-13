# Python Script, API Version = V241
# ruff: noqa
import json
import math
import os

from SpaceClaim.Api.V241 import Application, Document
from SpaceClaim.Api.V241.Geometry import Point
from SpaceClaim.Api.V241.Scripting.Commands import CylinderBody, NamedSelection
from SpaceClaim.Api.V241.Scripting.Commands.CommandOptions import ExtrudeType
from SpaceClaim.Api.V241.Scripting.Helpers import MeasureHelper
from SpaceClaim.Api.V241.Scripting.Selection import Selection


LENGTH_TO_MM = 1000.0
CHECK_NAMES = (
    "create_body",
    "selection",
    "measure_circle",
    "measure_cylinder",
    "measure_distance",
    "named_selection",
    "save_snapshot",
    "reload_snapshot",
)


def write_json(path, payload):
    with open(path, "w") as stream:
        json.dump(payload, stream, indent=2, ensure_ascii=True)


def type_name(value):
    return value.GetType().Name if value is not None else "None"


def master_or_self(value):
    return getattr(value, "Master", value)


def close(left, right, tolerance):
    return abs(float(left) - float(right)) <= tolerance


def error_payload(error):
    return {
        "type": type(error).__name__,
        "message": repr(error),
    }


request_path = os.path.join(os.getcwd(), "spaceclaim_request.json")
with open(request_path) as stream:
    request = json.load(stream)

version = Application.Version
result = {
    "ok": False,
    "operation": "geometry_ops_doctor",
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


def create_body():
    document = Document.Create()
    state["document"] = document
    create_result = CylinderBody.Create(
        Point.Create(0, 0, 0),
        Point.Create(0.050, 0, 0),
        Point.Create(0.050, 0, 0.011),
        ExtrudeType.Add,
    )
    created_bodies = list(create_result.CreatedBodies)
    document_bodies = list(document.MainPart.Bodies)
    if len(created_bodies) != 1 or len(document_bodies) != 1:
        return False
    body = document_bodies[0]
    cylindrical_faces = []
    planar_faces = []
    circular_edges = []
    for face in body.Faces:
        geometry = master_or_self(face).Shape.Geometry
        geometry_name = type_name(geometry)
        if geometry_name == "Cylinder":
            cylindrical_faces.append(face)
        elif geometry_name == "Plane":
            planar_faces.append(face)
        for edge in face.Edges:
            edge_geometry = master_or_self(edge).Shape.Geometry
            if type_name(edge_geometry) == "Circle" and edge not in circular_edges:
                circular_edges.append(edge)
    state["body"] = body
    state["cylindrical_faces"] = cylindrical_faces
    state["planar_faces"] = planar_faces
    state["circular_edges"] = circular_edges
    result["topology"] = {
        "body_count": len(document_bodies),
        "face_count": len(list(body.Faces)),
        "cylindrical_face_count": len(cylindrical_faces),
        "planar_face_count": len(planar_faces),
        "circular_edge_count": len(circular_edges),
    }
    return (
        len(cylindrical_faces) == 1
        and len(planar_faces) == 2
        and len(circular_edges) == 2
    )


def create_selection():
    selection = Selection.Create(state["body"])
    state["body_selection"] = selection
    return selection is not None and selection.IsValid()


def measure_circle():
    evidence = []
    for edge in state["circular_edges"]:
        geometry = master_or_self(edge).Shape.Geometry
        expected = float(geometry.Radius * 2.0)
        measured = MeasureHelper.CircleDiameter(Selection.Create(edge))
        if measured is None:
            return False
        measured = float(measured)
        evidence.append(
            {
                "geometry_diameter_internal": expected,
                "measured_diameter_internal": measured,
                "measured_diameter_mm": measured * LENGTH_TO_MM,
            }
        )
        if (
            not close(expected, 0.022, 1.0e-10)
            or not close(measured, expected, 1.0e-10)
        ):
            result["measurements"]["circles"] = evidence
            return False
    result["measurements"]["circles"] = evidence
    return len(evidence) == 2


def measure_cylinder():
    face = state["cylindrical_faces"][0]
    geometry = master_or_self(face).Shape.Geometry
    expected = float(geometry.Radius * 2.0)
    measured = MeasureHelper.CylinderDiameter(Selection.Create(face))
    if measured is None:
        return False
    measured = float(measured)
    result["measurements"]["cylinder"] = {
        "geometry_diameter_internal": expected,
        "measured_diameter_internal": measured,
        "measured_diameter_mm": measured * LENGTH_TO_MM,
    }
    return close(expected, 0.022, 1.0e-10) and close(
        measured, expected, 1.0e-10
    )


def measure_distance():
    planar_faces = state["planar_faces"]
    gap = MeasureHelper.MinDistanceBetweenObjects(
        planar_faces[0], planar_faces[1]
    )
    distance = float(gap.Distance)
    result["measurements"]["cap_distance_internal"] = distance
    result["measurements"]["cap_distance_mm"] = distance * LENGTH_TO_MM
    return (
        not math.isnan(distance)
        and not math.isinf(distance)
        and close(distance, 0.050, 1.0e-10)
    )


def create_named_selection():
    body_selection = state["body_selection"]
    group_result = NamedSelection.Create(body_selection, Selection.Empty(), "doctor_body")
    group = group_result.CreatedNamedSelection
    if group is None or group.Name != "doctor_body":
        return False
    NamedSelection.Rename("doctor_body", "doctor_fluid")
    return group.Name == "doctor_fluid"


def save_snapshot():
    state["document"].SaveAsSnapshot(request["scdoc_path"])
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
    bodies = list(reloaded.MainPart.Bodies)
    groups = list(reloaded.MainPart.Groups)
    return (
        len(bodies) == 1
        and any(group.Name == "doctor_fluid" for group in groups)
    )


run_check("create_body", create_body)
run_check("selection", create_selection)
run_check("measure_circle", measure_circle)
run_check("measure_cylinder", measure_cylinder)
run_check("measure_distance", measure_distance)
run_check("named_selection", create_named_selection)
run_check("save_snapshot", save_snapshot)
run_check("reload_snapshot", reload_snapshot)

result["ok"] = all(result["checks"].get(name) is True for name in CHECK_NAMES)
write_json(request["result_path"], result)
