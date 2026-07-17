# Python Script, API Version = V241
# ruff: noqa
import json
import math
import os

from SpaceClaim.Api.V241 import Application, DesignCurve, Document
from SpaceClaim.Api.V241.Geometry import CurveSegment, Direction, Plane, Point
from SpaceClaim.Api.V241.Scripting.Commands import (
    Fill,
    NamedSelection,
    SketchCircle,
    Sweep,
)
from SpaceClaim.Api.V241.Scripting.Commands.CommandOptions import (
    SweepCommandOptions,
)
from SpaceClaim.Api.V241.Scripting.Extensions import PartExtensions
from SpaceClaim.Api.V241.Scripting.Selection import Selection


LENGTH_TO_MM = 1000.0
VOLUME_TO_MM3 = 1000000000.0
PROFILE_RADIUS = 0.010
FIRST_LENGTH = 0.040
ARC_RADIUS = 0.020
SECOND_LENGTH = 0.040
RELATIVE_VOLUME_TOLERANCE = 1.0e-4
CHECK_NAMES = (
    "create_profile",
    "create_trajectory",
    "sweep_composite_path",
    "measure_swept_body",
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


def body_volume(body):
    return float(master_or_self(body).Shape.Volume)


def close(left, right, tolerance=1.0e-10):
    return abs(float(left) - float(right)) <= tolerance


def close_volume(left, right):
    left = float(left)
    right = float(right)
    scale = max(abs(left), abs(right), 1.0e-30)
    return abs(left - right) <= scale * RELATIVE_VOLUME_TOLERANCE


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
    "operation": "sweep_doctor",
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
state = {"document": Document.Create()}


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


def create_profile():
    document = state["document"]
    profile_result = SketchCircle.Create(
        Point.Origin, PROFILE_RADIUS, Plane.PlaneYZ
    )
    profile_curves = list(profile_result.CreatedCurves)
    if len(profile_curves) != 1:
        result["command_results"]["profile_curve_count"] = len(profile_curves)
        return False
    fill_result = Fill.Execute(Selection.Create(profile_curves))
    profile_faces = list(fill_result.CreatedFaces)
    result["command_results"]["profile_curve_count"] = len(profile_curves)
    result["command_results"]["profile_face_count"] = len(profile_faces)
    state["profile_curves"] = profile_curves
    state["profile_faces"] = profile_faces
    return (
        profile_result.Success is True
        and len(profile_faces) == 1
        and len(list(document.MainPart.Bodies)) == 1
    )


def create_trajectory():
    document = state["document"]
    point_0 = Point.Create(0, 0, 0)
    point_1 = Point.Create(FIRST_LENGTH, 0, 0)
    center = Point.Create(FIRST_LENGTH, ARC_RADIUS, 0)
    point_2 = Point.Create(FIRST_LENGTH + ARC_RADIUS, ARC_RADIUS, 0)
    point_3 = Point.Create(
        FIRST_LENGTH + ARC_RADIUS,
        ARC_RADIUS + SECOND_LENGTH,
        0,
    )
    shapes = [
        CurveSegment.Create(point_0, point_1),
        CurveSegment.CreateArc(center, point_1, point_2, Direction.DirZ),
        CurveSegment.Create(point_2, point_3),
    ]
    curves = [DesignCurve.Create(document.MainPart, shape) for shape in shapes]
    lengths = [float(shape.Length) for shape in shapes]
    expected_length = FIRST_LENGTH + math.pi * ARC_RADIUS / 2.0 + SECOND_LENGTH
    measured_length = sum(lengths)
    result["measurements"]["trajectory_segment_lengths_mm"] = [
        value * LENGTH_TO_MM for value in lengths
    ]
    result["measurements"]["expected_path_length_mm"] = (
        expected_length * LENGTH_TO_MM
    )
    result["measurements"]["measured_path_length_mm"] = (
        measured_length * LENGTH_TO_MM
    )
    state["trajectory_curves"] = curves
    state["expected_length"] = expected_length
    return (
        len(curves) == 3
        and all(curve is not None for curve in curves)
        and close(measured_length, expected_length)
    )


def sweep_composite_path():
    profile_faces = state.get("profile_faces", [])
    curves = state.get("trajectory_curves", [])
    if len(profile_faces) != 1 or len(curves) != 3:
        return False
    options = SweepCommandOptions()
    options.SweepNormalTrajectory = True
    command = Sweep.Execute(
        Selection.Create(profile_faces), Selection.Create(curves), options, None
    )
    bodies = list(state["document"].MainPart.Bodies)
    positive_bodies = [body for body in bodies if body_volume(body) > 0.0]
    result["command_results"]["sweep_success"] = bool(command.Success)
    result["topology"]["body_count_after_sweep"] = len(bodies)
    result["topology"]["positive_body_count_after_sweep"] = len(
        positive_bodies
    )
    if len(positive_bodies) == 1:
        state["fluid_body"] = positive_bodies[0]
    return command.Success is True and len(positive_bodies) == 1


def split_body_faces(body):
    planar = []
    walls = []
    for face in body.Faces:
        geometry = master_or_self(face).Shape.Geometry
        if type_name(geometry) == "Plane":
            planar.append(face)
        else:
            walls.append(face)
    return planar, walls


def planar_face_x(face):
    for edge in face.Edges:
        geometry = master_or_self(edge).Shape.Geometry
        if type_name(geometry) == "Circle":
            return float(geometry.Frame.Origin.X)
    return 0.0


def measure_swept_body():
    body = state.get("fluid_body")
    expected_length = state.get("expected_length")
    if body is None or expected_length is None:
        return False
    measured_volume = body_volume(body)
    expected_volume = math.pi * PROFILE_RADIUS * PROFILE_RADIUS * expected_length
    planar_faces, wall_faces = split_body_faces(body)
    result["measurements"]["expected_volume_mm3"] = (
        expected_volume * VOLUME_TO_MM3
    )
    result["measurements"]["measured_volume_mm3"] = (
        measured_volume * VOLUME_TO_MM3
    )
    result["measurements"]["volume_relative_error"] = (
        abs(measured_volume - expected_volume) / expected_volume
    )
    result["topology"]["face_count"] = len(list(body.Faces))
    result["topology"]["planar_face_count"] = len(planar_faces)
    result["topology"]["wall_face_count"] = len(wall_faces)
    state["measured_volume"] = measured_volume
    state["planar_faces"] = planar_faces
    state["wall_faces"] = wall_faces
    return (
        measured_volume > 0.0
        and close_volume(measured_volume, expected_volume)
        and len(planar_faces) == 2
        and len(wall_faces) >= 1
    )


def name_boundaries():
    body = state.get("fluid_body")
    planar_faces = state.get("planar_faces", [])
    wall_faces = state.get("wall_faces", [])
    if body is None or len(planar_faces) != 2 or len(wall_faces) < 1:
        return False
    ordered_ends = sorted(planar_faces, key=planar_face_x)
    NamedSelection.Create(
        Selection.Create(body), Selection.Empty(), "doctor_fluid"
    )
    NamedSelection.Create(
        Selection.Create(ordered_ends[0]), Selection.Empty(), "doctor_inlet"
    )
    NamedSelection.Create(
        Selection.Create(ordered_ends[1]), Selection.Empty(), "doctor_outlet"
    )
    NamedSelection.Create(
        Selection.Create(wall_faces), Selection.Empty(), "doctor_wall"
    )
    names = sorted(
        group.Name for group in state["document"].MainPart.Groups
    )
    expected = sorted(
        ["doctor_fluid", "doctor_inlet", "doctor_outlet", "doctor_wall"]
    )
    result["topology"]["named_selections"] = names
    return names == expected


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
    bodies = list(PartExtensions.GetAllBodies(reloaded.MainPart))
    positive_bodies = [body for body in bodies if body_volume(body) > 0.0]
    names = sorted(group.Name for group in reloaded.MainPart.Groups)
    expected_names = sorted(
        ["doctor_fluid", "doctor_inlet", "doctor_outlet", "doctor_wall"]
    )
    original_volume = state.get("measured_volume", 0.0)
    repeated = (
        len(positive_bodies) == 1
        and close_volume(body_volume(positive_bodies[0]), original_volume)
    )
    result["topology"]["reload"] = {
        "body_count": len(bodies),
        "positive_body_count": len(positive_bodies),
        "named_selections": names,
        "volume_repeatable": repeated,
    }
    state["reloaded_positive_bodies"] = positive_bodies
    return len(bodies) == 1 and names == expected_names and repeated


def point_containment():
    body = state.get("fluid_body")
    if body is None:
        return False
    shape = master_or_self(body).Shape
    centerline_point_inside = bool(
        shape.ContainsPoint(Point.Create(0.020, 0, 0))
    )
    exterior_point_inside = bool(
        shape.ContainsPoint(Point.Create(0.020, 0, 0.012))
    )
    result["command_results"]["point_containment"] = {
        "centerline_point_inside": centerline_point_inside,
        "exterior_point_inside": exterior_point_inside,
    }
    return centerline_point_inside is True and exterior_point_inside is False


run_check("create_profile", create_profile)
run_check("create_trajectory", create_trajectory)
run_check("sweep_composite_path", sweep_composite_path)
run_check("measure_swept_body", measure_swept_body)
run_check("name_boundaries", name_boundaries)
run_check("save_snapshot", save_snapshot)
run_check("reload_snapshot", reload_snapshot)
run_check("point_containment", point_containment)

result["ok"] = all(result["checks"].get(name) is True for name in CHECK_NAMES)
write_json(request["result_path"], result)
