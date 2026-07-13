# Python Script, API Version = V241
# ruff: noqa
import json
import math
import os

from SpaceClaim.Api.V241 import (
    Application,
    Document,
    IComponent,
    IDesignBody,
    Window,
    WindowExportFormat,
)
from SpaceClaim.Api.V241.Scripting.Extensions import DocObjectExtensions
from SpaceClaim.Api.V241.Scripting.Helpers import ViewHelper


LENGTH_TO_MM = 1000.0
AREA_TO_MM2 = LENGTH_TO_MM * LENGTH_TO_MM
VOLUME_TO_MM3 = AREA_TO_MM2 * LENGTH_TO_MM


def write_json(path, payload):
    with open(path, "w") as stream:
        json.dump(payload, stream, indent=2, ensure_ascii=True)


def type_name(value):
    return value.GetType().Name if value is not None else "None"


def xyz(value, scale):
    return [float(value.X) * scale, float(value.Y) * scale, float(value.Z) * scale]


def box_payload(box):
    return {
        "min_mm": xyz(box.MinCorner, LENGTH_TO_MM),
        "max_mm": xyz(box.MaxCorner, LENGTH_TO_MM),
        "center_mm": xyz(box.Center, LENGTH_TO_MM),
        "size_mm": xyz(box.Size, LENGTH_TO_MM),
    }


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


def parent_name(value):
    parent = value.Parent
    if parent is None:
        return ""
    name = getattr(parent, "Name", None)
    return str(name) if name else type_name(parent)


request_path = os.path.join(os.getcwd(), "spaceclaim_request.json")
with open(request_path) as stream:
    request = json.load(stream)

version = Application.Version
manifest = {
    "ok": False,
    "operation": "geometry_audit",
    "application_version": "{0}.{1}.{2}".format(
        version.MajorReleaseNumber,
        version.MinorReleaseNumber,
        version.ServicePack,
    ),
    "api_version": "V241",
    "source_path": request["source_path"],
    "source_unit": "unknown",
    "measurement_length_unit": "mm",
    "measurement_scale_from_api_length_to_mm": LENGTH_TO_MM,
}

try:
    with open(request["source_path"], "rb") as stream:
        unit_header = stream.read(1024 * 1024)
    if "SI_UNIT(.MILLI.,.METRE.)" in unit_header:
        manifest["source_unit"] = "mm"
        manifest["source_unit_evidence"] = "STEP SI_UNIT(.MILLI.,.METRE.)"
    else:
        manifest["source_unit_evidence"] = "millimetre STEP marker not found"

    document = Document.Open(request["source_path"], None)
    document.SaveAsSnapshot(request["audit_scdoc_path"])

    root = document.MainPart
    bodies = list(root.Bodies)
    bodies.extend(list(root.GetDescendants[IDesignBody]()))
    bodies = unique_objects(bodies)
    components = list(root.Components)
    components.extend(list(root.GetDescendants[IComponent]()))
    components = unique_objects(components)

    body_records = []
    candidates = []
    surface_type_counts = {}
    face_count = 0
    edge_count = 0
    overall_min = [None, None, None]
    overall_max = [None, None, None]

    for body_index, body in enumerate(bodies):
        master = body.Master
        shape = master.Shape
        transform = DocObjectExtensions.GetTransformToMaster(body)
        box = shape.GetBoundingBox(transform, True)
        bounds = box_payload(box)
        for axis in range(3):
            low = bounds["min_mm"][axis]
            high = bounds["max_mm"][axis]
            if overall_min[axis] is None or low < overall_min[axis]:
                overall_min[axis] = low
            if overall_max[axis] is None or high > overall_max[axis]:
                overall_max[axis] = high

        faces = list(body.Faces)
        edges = list(body.Edges)
        face_count += len(faces)
        edge_count += len(edges)
        body_record = {
            "body_index": body_index,
            "name": str(body.Name),
            "parent_name": parent_name(body),
            "style": str(body.Style),
            "face_count": len(faces),
            "edge_count": len(edges),
            "volume_mm3": float(shape.Volume) * VOLUME_TO_MM3,
            "surface_area_mm2": float(shape.SurfaceArea) * AREA_TO_MM2,
            "is_manifold": bool(shape.IsManifold),
            "bounding_box": bounds,
        }
        body_records.append(body_record)

        for face_index, face in enumerate(faces):
            face_master = face.Master
            face_shape = face_master.Shape
            geometry = face_shape.Geometry
            geometry_name = type_name(geometry)
            surface_type_counts[geometry_name] = (
                surface_type_counts.get(geometry_name, 0) + 1
            )
            face_edges = list(face.Edges)
            if geometry_name != "Plane" or len(face_edges) != 1:
                continue
            edge = face_edges[0]
            edge_geometry = edge.Master.Shape.Geometry
            if type_name(edge_geometry) != "Circle":
                continue
            face_transform = DocObjectExtensions.GetTransformToMaster(face)
            face_box = face_shape.GetBoundingBox(face_transform, True)
            world_normal = face_transform * geometry.Frame.DirZ
            area_mm2 = float(face_shape.Area) * AREA_TO_MM2
            candidates.append(
                {
                    "candidate_id": "opening-%03d" % (len(candidates) + 1),
                    "body_index": body_index,
                    "body_name": str(body.Name),
                    "face_index": face_index,
                    "area_mm2": area_mm2,
                    "equivalent_diameter_mm": 2.0 * math.sqrt(area_mm2 / math.pi),
                    "center_mm": xyz(face_box.Center, LENGTH_TO_MM),
                    "normal": xyz(world_normal, 1.0),
                    "circular_edge_radius_mm": (
                        float(edge_geometry.Radius) * LENGTH_TO_MM
                    ),
                    "circular_edge_length_mm": (
                        float(edge.Master.Shape.Length) * LENGTH_TO_MM
                    ),
                }
            )

    manifest.update(
        {
            "body_count": len(bodies),
            "component_count": len(components),
            "face_count": face_count,
            "edge_count": edge_count,
            "surface_type_counts": surface_type_counts,
            "assembly_bounding_box_mm": {
                "min": overall_min,
                "max": overall_max,
                "size": [
                    overall_max[index] - overall_min[index] for index in range(3)
                ],
            },
            "bodies": body_records,
        }
    )

    window = Window.ActiveWindow
    if window is None:
        raise RuntimeError("SpaceClaim did not create an active window")
    views = (
        (ViewHelper.ViewProjection.Trimetric, request["view_trimetric_path"]),
        (ViewHelper.ViewProjection.Front, request["view_front_path"]),
        (ViewHelper.ViewProjection.Right, request["view_right_path"]),
        (ViewHelper.ViewProjection.Top, request["view_top_path"]),
    )
    for projection, output_path in views:
        ViewHelper.SetProjection(projection, True, False)
        window.ZoomExtents()
        window.RefreshRendering()
        window.Export(WindowExportFormat.Png, output_path)

    write_json(
        request["candidates_path"],
        {
            "ok": True,
            "classification": "candidates_only",
            "inlet_assigned": False,
            "outlet_assigned": False,
            "candidates": candidates,
        },
    )
    manifest["ok"] = True
    write_json(request["manifest_path"], manifest)
except Exception as error:
    manifest["ok"] = False
    manifest["error_type"] = type(error).__name__
    manifest["error"] = str(error)
    write_json(request["manifest_path"], manifest)
    raise
