# Python Script, API Version = V241
# ruff: noqa
import json
import math
import os

from SpaceClaim.Api.V241 import (
    Application,
    DesignCurve,
    Document,
    InteractionMode,
    Window,
    WindowExportFormat,
)
from SpaceClaim.Api.V241.Geometry import (
    CurveSegment,
    Direction,
    Frame,
    Plane,
    Point,
)
from SpaceClaim.Api.V241.Scripting.Commands import (
    Delete,
    Fill,
    NamedSelection,
    SketchCircle,
    Sweep,
)
from SpaceClaim.Api.V241.Scripting.Commands.CommandOptions import (
    SweepCommandOptions,
)
from SpaceClaim.Api.V241.Scripting.Extensions import PartExtensions
from SpaceClaim.Api.V241.Scripting.Helpers import ViewHelper
from SpaceClaim.Api.V241.Scripting.Selection import Selection


MM_TO_LENGTH = 0.001
VOLUME_TO_MM3 = 1000000000.0
RELATIVE_TOLERANCE = 1.0e-4
CHECK_NAMES = (
    "create_profile",
    "create_trajectory",
    "sweep_fluid_body",
    "remove_helpers",
    "measure_fluid_body",
    "name_boundaries",
    "save_snapshot",
    "reload_snapshot",
    "point_containment",
    "export_view",
)


def write_json(path, payload):
    with open(path, "w") as stream:
        json.dump(payload, stream, indent=2, ensure_ascii=True)


def type_name(value):
    return value.GetType().Name if value is not None else "None"


def master_or_self(value):
    return getattr(value, "Master", value)


def point_mm(values):
    return Point.Create(
        float(values[0]) * MM_TO_LENGTH,
        float(values[1]) * MM_TO_LENGTH,
        float(values[2]) * MM_TO_LENGTH,
    )


def direction(values):
    return Direction.Create(
        float(values[0]), float(values[1]), float(values[2])
    )


def body_volume(body):
    return float(master_or_self(body).Shape.Volume)


def close_relative(left, right):
    left = float(left)
    right = float(right)
    scale = max(abs(left), abs(right), 1.0e-30)
    return abs(left - right) <= scale * RELATIVE_TOLERANCE


def distance(left, right):
    return math.sqrt(
        (float(left.X) - float(right.X)) ** 2
        + (float(left.Y) - float(right.Y)) ** 2
        + (float(left.Z) - float(right.Z)) ** 2
    )


def face_center(face):
    for edge in face.Edges:
        geometry = master_or_self(edge).Shape.Geometry
        if type_name(geometry) == "Circle":
            return geometry.Frame.Origin
    return None


def error_payload(error):
    return {"type": type(error).__name__, "message": repr(error)}


request_path = os.path.join(os.getcwd(), "spaceclaim_request.json")
with open(request_path) as stream:
    request = json.load(stream)

spec = request["sweep_spec"]
version = Application.Version
result = {
    "ok": False,
    "ready_for_meshing": False,
    "operation": "batterie_build_fluid",
    "application_version": "{0}.{1}.{2}".format(
        version.MajorReleaseNumber,
        version.MinorReleaseNumber,
        version.ServicePack,
    ),
    "api_version": "V241",
    "source_sha256": request["source_sha256"],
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
                "message": "geometry evidence is outside its acceptance gate",
            }
    except Exception as error:
        result["checks"][name] = False
        result["errors"][name] = error_payload(error)


def create_profile():
    start = point_mm(spec["segments"][0]["start_mm"])
    profile_plane = Plane.Create(
        Frame.Create(start, direction(spec["start_tangent"]))
    )
    command = SketchCircle.Create(
        start,
        float(spec["profile_radius_mm"]) * MM_TO_LENGTH,
        profile_plane,
    )
    curves = list(command.CreatedCurves)
    if len(curves) != 1:
        return False
    fill = Fill.Execute(Selection.Create(curves))
    faces = list(fill.CreatedFaces)
    result["command_results"]["profile_curve_count"] = len(curves)
    result["command_results"]["profile_face_count"] = len(faces)
    state["profile_faces"] = faces
    return command.Success is True and len(faces) == 1


def create_trajectory():
    shapes = []
    lengths_mm = []
    expected_lengths_mm = []
    for segment in spec["segments"]:
        start = point_mm(segment["start_mm"])
        end = point_mm(segment["end_mm"])
        if segment["kind"] == "line":
            shape = CurveSegment.Create(start, end)
        else:
            shape = CurveSegment.CreateArc(
                point_mm(segment["center_mm"]),
                start,
                end,
                direction(segment["axis"]),
            )
        shapes.append(shape)
        lengths_mm.append(float(shape.Length) / MM_TO_LENGTH)
        expected_lengths_mm.append(float(segment["expected_length_mm"]))
    curves = [
        DesignCurve.Create(state["document"].MainPart, shape)
        for shape in shapes
    ]
    segment_matches = [
        close_relative(measured, expected)
        for measured, expected in zip(lengths_mm, expected_lengths_mm)
    ]
    result["measurements"]["trajectory_segment_lengths_mm"] = lengths_mm
    result["measurements"]["expected_segment_lengths_mm"] = expected_lengths_mm
    result["topology"]["trajectory_segment_count"] = len(curves)
    state["trajectory_curves"] = curves
    return (
        len(curves) == int(spec["segment_count"])
        and all(segment_matches)
    )


def sweep_fluid_body():
    profile_faces = state.get("profile_faces", [])
    curves = state.get("trajectory_curves", [])
    if len(profile_faces) != 1 or len(curves) != int(spec["segment_count"]):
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
    return command.Success is True and len(bodies) == 1 and len(positive_bodies) == 1


def remove_helpers():
    curves = list(state["document"].MainPart.Curves)
    datum_planes = list(state["document"].MainPart.DatumPlanes)
    result["topology"]["helper_curve_count_before_cleanup"] = len(curves)
    result["topology"]["datum_plane_count_before_cleanup"] = len(datum_planes)
    helpers = curves + datum_planes
    if helpers:
        command = Delete.Execute(Selection.Create(helpers))
        deleted = command.Success is True
    else:
        deleted = True
    remaining = list(state["document"].MainPart.Curves)
    remaining_planes = list(state["document"].MainPart.DatumPlanes)
    result["topology"]["helper_curve_count_after_cleanup"] = len(remaining)
    result["topology"]["datum_plane_count_after_cleanup"] = len(
        remaining_planes
    )
    return deleted and len(remaining) == 0 and len(remaining_planes) == 0


def measure_fluid_body():
    body = state.get("fluid_body")
    if body is None:
        return False
    measured_volume_mm3 = body_volume(body) * VOLUME_TO_MM3
    expected_volume_mm3 = float(spec["expected_volume_mm3"])
    planar_faces = []
    wall_faces = []
    for face in body.Faces:
        geometry = master_or_self(face).Shape.Geometry
        if type_name(geometry) == "Plane":
            planar_faces.append(face)
        else:
            wall_faces.append(face)
    result["measurements"]["expected_volume_mm3"] = expected_volume_mm3
    result["measurements"]["measured_volume_mm3"] = measured_volume_mm3
    result["measurements"]["volume_relative_error"] = (
        abs(measured_volume_mm3 - expected_volume_mm3) / expected_volume_mm3
    )
    result["topology"]["face_count"] = len(list(body.Faces))
    result["topology"]["planar_face_count"] = len(planar_faces)
    result["topology"]["wall_face_count"] = len(wall_faces)
    state["measured_volume"] = body_volume(body)
    state["planar_faces"] = planar_faces
    state["wall_faces"] = wall_faces
    return (
        measured_volume_mm3 > 0.0
        and close_relative(measured_volume_mm3, expected_volume_mm3)
        and len(planar_faces) == 2
        and len(wall_faces) >= 1
    )


def name_boundaries():
    body = state.get("fluid_body")
    planar_faces = state.get("planar_faces", [])
    wall_faces = state.get("wall_faces", [])
    if body is None or len(planar_faces) != 2 or not wall_faces:
        return False
    start = point_mm(spec["segments"][0]["start_mm"])
    centers = [(face_center(face), face) for face in planar_faces]
    if any(center is None for center, face in centers):
        return False
    ends = [face for center, face in sorted(centers, key=lambda item: distance(item[0], start))]
    NamedSelection.Create(Selection.Create(body), Selection.Empty(), "fluid")
    NamedSelection.Create(Selection.Create(ends[0]), Selection.Empty(), "inlet")
    NamedSelection.Create(Selection.Create(ends[1]), Selection.Empty(), "outlet")
    NamedSelection.Create(Selection.Create(wall_faces), Selection.Empty(), "wall")
    names = sorted(group.Name for group in state["document"].MainPart.Groups)
    expected = sorted(["fluid", "inlet", "outlet", "wall"])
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
    positive = [body for body in bodies if body_volume(body) > 0.0]
    names = sorted(group.Name for group in reloaded.MainPart.Groups)
    expected = sorted(["fluid", "inlet", "outlet", "wall"])
    repeated = (
        len(positive) == 1
        and close_relative(body_volume(positive[0]), state.get("measured_volume", 0.0))
    )
    result["topology"]["reload"] = {
        "body_count": len(bodies),
        "positive_body_count": len(positive),
        "helper_curve_count": len(list(reloaded.MainPart.Curves)),
        "datum_plane_count": len(list(reloaded.MainPart.DatumPlanes)),
        "named_selections": names,
        "volume_repeatable": repeated,
    }
    return (
        len(bodies) == 1
        and len(list(reloaded.MainPart.Curves)) == 0
        and len(list(reloaded.MainPart.DatumPlanes)) == 0
        and names == expected
        and repeated
    )


def point_containment():
    body = state.get("fluid_body")
    if body is None:
        return False
    shape = master_or_self(body).Shape
    inside = bool(shape.ContainsPoint(point_mm(spec["inside_probe_mm"])))
    outside = bool(shape.ContainsPoint(point_mm(spec["outside_probe_mm"])))
    result["command_results"]["point_containment"] = {
        "inside_probe_inside": inside,
        "outside_probe_inside": outside,
    }
    return inside is True and outside is False


def export_view():
    body = state.get("fluid_body")
    window = Window.ActiveWindow
    if body is None or window is None:
        return False
    Selection.Clear()
    Selection.Create(body).SetActive()
    ViewHelper.SetViewMode(InteractionMode.Solid, None)
    ViewHelper.SetProjection(ViewHelper.ViewProjection.Trimetric, True, False)
    window.ZoomSelection()
    window.RefreshRendering()
    window.Export(WindowExportFormat.Png, request["view_path"])
    return (
        os.path.isfile(request["view_path"])
        and os.path.getsize(request["view_path"]) > 0
    )


run_check("create_profile", create_profile)
run_check("create_trajectory", create_trajectory)
run_check("sweep_fluid_body", sweep_fluid_body)
run_check("remove_helpers", remove_helpers)
run_check("measure_fluid_body", measure_fluid_body)
run_check("name_boundaries", name_boundaries)
run_check("save_snapshot", save_snapshot)
run_check("reload_snapshot", reload_snapshot)
run_check("point_containment", point_containment)
run_check("export_view", export_view)

result["ok"] = all(result["checks"].get(name) is True for name in CHECK_NAMES)
result["ready_for_meshing"] = result["ok"]
write_json(request["result_path"], result)
