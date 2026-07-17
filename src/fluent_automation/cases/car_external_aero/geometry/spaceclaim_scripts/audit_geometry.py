# Python Script, API Version = V241
# ruff: noqa
import hashlib
import json
import os

from SpaceClaim.Api.V241 import (
    Application,
    BodyStyle,
    Document,
    IComponent,
    IDesignBody,
    Window,
    WindowExportFormat,
)
from SpaceClaim.Api.V241.Geometry import (
    Direction,
    Frame,
    Matrix,
    Plane,
    Point,
)
from SpaceClaim.Api.V241.Scripting.Extensions import DocObjectExtensions
from SpaceClaim.Api.V241.Scripting.Helpers import ViewHelper
from SpaceClaim.Api.V241.Scripting.Selection import Selection


LENGTH_TO_MM = 1000.0
AREA_TO_MM2 = LENGTH_TO_MM * LENGTH_TO_MM
VOLUME_TO_MM3 = AREA_TO_MM2 * LENGTH_TO_MM


def write_json(path, payload):
    with open(path, "w") as stream:
        json.dump(payload, stream, indent=2, ensure_ascii=True)


def type_name(value):
    return value.GetType().Name if value is not None else "None"


def xyz(value, scale=LENGTH_TO_MM):
    return [float(value.X) * scale, float(value.Y) * scale, float(value.Z) * scale]


def box_payload(box):
    return {
        "min": xyz(box.MinCorner),
        "max": xyz(box.MaxCorner),
        "center": xyz(box.Center),
        "size": xyz(box.Size),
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


def hierarchy_path(value):
    names = []
    current = value
    while current is not None:
        name = getattr(current, "Name", None)
        if name:
            names.append(str(name))
        current = getattr(current, "Parent", None)
    names.reverse()
    return "/".join(names)


def stable_signature(kind, hierarchy, bounds, face_count, edge_count, measure):
    payload = "|".join(
        (
            kind,
            hierarchy,
            ",".join("%.6f" % value for value in bounds["min"]),
            ",".join("%.6f" % value for value in bounds["max"]),
            str(face_count),
            str(edge_count),
            "%.6f" % measure,
        )
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def safe_float(callback, default=0.0):
    try:
        return float(callback())
    except Exception:
        return default


def master_to_occurrence_transform(value):
    return DocObjectExtensions.GetTransformToMaster(value).Inverse


def body_record(body, body_index):
    shape = body.Master.Shape
    transform_to_master = DocObjectExtensions.GetTransformToMaster(body)
    transform_to_master_bounds = box_payload(
        shape.GetBoundingBox(transform_to_master, True)
    )
    transform_diagnostics = {
        "master_identity_bounds_mm": box_payload(
            shape.GetBoundingBox(Matrix.Identity, True)
        ),
        "transform_to_master_bounds_mm": transform_to_master_bounds,
        "master_to_occurrence_bounds_mm": box_payload(
            shape.GetBoundingBox(master_to_occurrence_transform(body), True)
        ),
    }
    bounds = transform_diagnostics["master_to_occurrence_bounds_mm"]
    faces = list(body.Faces)
    edges = list(body.Edges)
    volume_mm3 = safe_float(lambda: shape.Volume) * VOLUME_TO_MM3
    area_mm2 = safe_float(lambda: shape.SurfaceArea) * AREA_TO_MM2
    open_edges = 0
    non_manifold_edges = 0
    for edge in edges:
        adjacent_count = len(list(edge.Faces))
        if adjacent_count == 1:
            open_edges += 1
        elif adjacent_count > 2:
            non_manifold_edges += 1
    path = hierarchy_path(body)
    return {
        "body_index": body_index,
        "name": str(body.Name),
        "hierarchy_path": path,
        "body_type": str(body.Style),
        "face_count": len(faces),
        "edge_count": len(edges),
        "open_edge_count": open_edges,
        "non_manifold_edge_count": non_manifold_edges,
        "volume_mm3": volume_mm3,
        "surface_area_mm2": area_mm2,
        "is_manifold": bool(shape.IsManifold),
        "bounding_box_mm": bounds,
        "transform_diagnostics": transform_diagnostics,
        "stable_signature": stable_signature(
            "body", path, bounds, len(faces), len(edges), volume_mm3 or area_mm2
        ),
    }


def face_record(face, body_signature, face_index):
    face_shape = face.Master.Shape
    geometry = face_shape.Geometry
    geometry_type = type_name(geometry)
    transform = master_to_occurrence_transform(face)
    bounds = box_payload(face_shape.GetBoundingBox(transform, True))
    area_mm2 = safe_float(lambda: face_shape.Area) * AREA_TO_MM2
    axis = None
    cylinder_radius_mm = None
    torus_major_radius_mm = None
    torus_minor_radius_mm = None
    try:
        axis = xyz(transform * geometry.Frame.DirZ, 1.0)
    except Exception:
        pass
    if geometry_type == "Cylinder":
        cylinder_radius_mm = float(geometry.Radius) * LENGTH_TO_MM
    elif geometry_type == "Torus":
        torus_major_radius_mm = float(geometry.MajorRadius) * LENGTH_TO_MM
        torus_minor_radius_mm = float(geometry.MinorRadius) * LENGTH_TO_MM
    signature_payload = "|".join(
        (
            body_signature,
            geometry_type,
            ",".join("%.6f" % value for value in bounds["min"]),
            ",".join("%.6f" % value for value in bounds["max"]),
            "%.6f" % area_mm2,
            "%.6f" % (cylinder_radius_mm or 0.0),
            "%.6f" % (torus_major_radius_mm or 0.0),
        )
    )
    return {
        "face_index": face_index,
        "geometry_type": geometry_type,
        "area_mm2": area_mm2,
        "bounding_box_mm": bounds,
        "axis": axis,
        "cylinder_radius_mm": cylinder_radius_mm,
        "torus_major_radius_mm": torus_major_radius_mm,
        "torus_minor_radius_mm": torus_minor_radius_mm,
        "stable_signature": hashlib.sha256(
            signature_payload.encode("utf-8")
        ).hexdigest(),
    }


request_path = os.path.join(os.getcwd(), "spaceclaim_request.json")
with open(request_path) as stream:
    request = json.load(stream)

version = Application.Version
manifest = {
    "ok": False,
    "operation": "car_geometry_audit",
    "api_version": "V241",
    "application_version": "{0}.{1}.{2}".format(
        version.MajorReleaseNumber,
        version.MinorReleaseNumber,
        version.ServicePack,
    ),
    "source_path": request["source_path"],
    "source_unit": "mm",
    "measurement_length_unit": "mm",
    "measurement_scale_from_api_length_to_mm": LENGTH_TO_MM,
    "warnings": [],
    "error": None,
}

try:
    try:
        from SpaceClaim.Api.V241.Scripting.Commands import CalculateProjectedArea
    except Exception as projection_command_import_error:
        CalculateProjectedArea = None
        manifest["projection_command_import_error"] = str(
            projection_command_import_error
        )
    document = Document.Open(request["source_path"], None)
    document.SaveAsSnapshot(request["audit_scdoc_path"])
    root = document.MainPart
    bodies = list(root.Bodies)
    bodies.extend(list(root.GetDescendants[IDesignBody]()))
    bodies = unique_objects(bodies)
    components = list(root.Components)
    components.extend(list(root.GetDescendants[IComponent]()))
    components = unique_objects(components)

    body_records = [
        body_record(body, index) for index, body in enumerate(bodies, start=1)
    ]
    body_signature_by_key = {}
    for body, record in zip(bodies, body_records):
        body_signature_by_key[object_key(body)] = record["stable_signature"]

    face_inventory = []
    wheel_candidates = []
    for body, body_summary in zip(bodies, body_records):
        if body_summary["body_type"] != "Opaque":
            continue
        for face_index, face in enumerate(body.Faces, start=1):
            record = face_record(
                face, body_summary["stable_signature"], face_index
            )
            record["body_signature"] = body_summary["stable_signature"]
            face_inventory.append(record)
            candidate_radius = record["cylinder_radius_mm"]
            if candidate_radius is None:
                candidate_radius = record["torus_major_radius_mm"]
            if (
                candidate_radius is not None
                and 100.0 <= candidate_radius <= 600.0
                and record["axis"] is not None
            ):
                wheel_candidates.append(
                    {
                        "face_signature": record["stable_signature"],
                        "body_signature": record["body_signature"],
                        "geometry_type": record["geometry_type"],
                        "candidate_radius_mm": candidate_radius,
                        "axis": record["axis"],
                        "center_mm": record["bounding_box_mm"]["center"],
                        "bounding_box_mm": record["bounding_box_mm"],
                    }
                )
    component_records = []
    for component_index, component in enumerate(components, start=1):
        component_bodies = list(component.GetDescendants[IDesignBody]())
        body_signatures = sorted(
            body_signature_by_key.get(object_key(body), "")
            for body in component_bodies
        )
        body_signatures = [value for value in body_signatures if value]
        component_path = hierarchy_path(component)
        component_records.append(
            {
                "component_index": component_index,
                "name": str(component.Name),
                "hierarchy_path": component_path,
                "body_count": len(component_bodies),
                "body_signatures": body_signatures,
                "stable_signature": hashlib.sha256(
                    (component_path + "|" + "|".join(body_signatures)).encode("utf-8")
                ).hexdigest(),
            }
        )

    group_records = []
    for group_index, group in enumerate(list(root.Groups), start=1):
        member_records = []
        members = list(group.Members)
        secondary_members = list(group.SecondaryMembers)
        for role, values in (
            ("primary", members),
            ("secondary", secondary_members),
        ):
            for member in values:
                member_records.append(
                    {
                        "role": role,
                        "type": type_name(member),
                        "name": str(getattr(member, "Name", "")),
                        "hierarchy_path": hierarchy_path(member),
                        "body_signature": body_signature_by_key.get(
                            object_key(member)
                        ),
                    }
                )
        group_records.append(
            {
                "group_index": group_index,
                "name": str(group.Name),
                "primary_member_count": len(members),
                "secondary_member_count": len(secondary_members),
                "members": member_records,
            }
        )

    overall_min = [None, None, None]
    overall_max = [None, None, None]
    for record in body_records:
        bounds = record["bounding_box_mm"]
        for axis in range(3):
            low = bounds["min"][axis]
            high = bounds["max"][axis]
            if overall_min[axis] is None or low < overall_min[axis]:
                overall_min[axis] = low
            if overall_max[axis] is None or high > overall_max[axis]:
                overall_max[axis] = high
    if not body_records:
        raise RuntimeError("No design bodies were found in the SCDOC")

    size = [overall_max[index] - overall_min[index] for index in range(3)]
    axis_names = ("x", "y", "z")
    longest_axis = axis_names[size.index(max(size))]
    candidate_vertical_axes = [
        axis for axis in axis_names if axis != longest_axis
    ]
    solid_count = sum(record["volume_mm3"] > 0.0 for record in body_records)
    surface_count = len(body_records) - solid_count
    open_edge_count = sum(record["open_edge_count"] for record in body_records)
    non_manifold_edge_count = sum(
        record["non_manifold_edge_count"] for record in body_records
    )
    face_count = sum(record["face_count"] for record in body_records)
    edge_count = sum(record["edge_count"] for record in body_records)

    projection_directions = {
        "x": Direction.DirX,
        "y": Direction.DirY,
        "z": Direction.DirZ,
    }
    opaque_bodies = [
        body
        for body, record in zip(bodies, body_records)
        if record["body_type"] == "Opaque"
    ]
    frontal_area_candidates = []
    if opaque_bodies and CalculateProjectedArea is not None:
        value = None
        projected_success = False
        try:
            projection_plane = Plane.Create(
                Frame.Create(
                    Point.Origin,
                    projection_directions[longest_axis],
                )
            )
            projected = CalculateProjectedArea.Execute(
                Selection.Create(opaque_bodies), projection_plane
            )
            projected_success = projected.Success is True
            if projected_success:
                value = float(projected.Area) * AREA_TO_MM2
            else:
                manifest["warnings"].append(
                    "CalculateProjectedArea did not report success"
                )
        except Exception as projected_error:
            manifest["warnings"].append(
                "CalculateProjectedArea failed: " + str(projected_error)
            )
        frontal_area_candidates.append(
            {
                "candidate_id": "opaque-bodies-longest-axis",
                "projection_axis": longest_axis,
                "body_signatures": [
                    body_signature_by_key[object_key(body)] for body in opaque_bodies
                ],
                "projected_area_mm2": value,
                "projected_area_error_mm2": None,
                "measurement_success": projected_success,
                "measurement_source": "CalculateProjectedArea.Execute",
            }
        )
    elif opaque_bodies:
        manifest["warnings"].append(
            "CalculateProjectedArea could not be imported by SpaceClaim IronPython"
        )

    manifest.update(
        {
            "body_count": len(body_records),
            "solid_body_count": solid_count,
            "surface_body_count": surface_count,
            "component_count": len(component_records),
            "face_count": face_count,
            "edge_count": edge_count,
            "open_edge_count": open_edge_count,
            "non_manifold_edge_count": non_manifold_edge_count,
            "bounding_box_mm": {"min": overall_min, "max": overall_max, "size": size},
            "candidate_streamwise_axis": longest_axis,
            "candidate_vertical_axis": None,
            "candidate_vertical_axes": candidate_vertical_axes,
            "candidate_vertical_axis_requires_review": True,
            "minimum_coordinate_mm": min(overall_min),
            "components": component_records,
            "frontal_area_candidates": frontal_area_candidates,
            "wheel_candidate_count": len(wheel_candidates),
        }
    )
    write_json(
        request["component_inventory_path"],
        {
            "ok": True,
            "components": component_records,
            "bodies": body_records,
            "named_selections": group_records,
            "face_inventory": face_inventory,
            "wheel_candidates": wheel_candidates,
            "frontal_area_candidates": frontal_area_candidates,
        },
    )

    window = Window.ActiveWindow
    if window is None:
        raise RuntimeError("SpaceClaim did not create an active window")
    projections = {
        "isometric": ViewHelper.ViewProjection.Trimetric,
        "front": ViewHelper.ViewProjection.Front,
        "rear": ViewHelper.ViewProjection.Back,
        "left": ViewHelper.ViewProjection.Left,
        "right": ViewHelper.ViewProjection.Right,
        "top": ViewHelper.ViewProjection.Top,
        "bottom": ViewHelper.ViewProjection.Bottom,
    }
    for name in (
        "isometric",
        "front",
        "rear",
        "left",
        "right",
        "top",
        "bottom",
    ):
        ViewHelper.SetProjection(projections[name], True, False)
        window.ZoomExtents()
        window.RefreshRendering()
        window.Export(WindowExportFormat.Png, request["view_paths"][name])

    original_visibility = [body.GetVisibility(None) for body in bodies]
    original_styles = [body.Master.Style for body in bodies]
    body_view_records = []
    for body_index, body in enumerate(bodies, start=1):
        for candidate in bodies:
            candidate.SetVisibility(None, False)
        body.SetVisibility(None, True)
        body.Master.Style = BodyStyle.Opaque
        ViewHelper.SetProjection(ViewHelper.ViewProjection.Trimetric, True, False)
        window.ZoomExtents()
        window.RefreshRendering()
        output_path = os.path.join(
            request["body_views_root"], "body-%03d.png" % body_index
        )
        window.Export(WindowExportFormat.Png, output_path)
        body_view_records.append(output_path)
    for body, visibility in zip(bodies, original_visibility):
        body.SetVisibility(None, visibility)
    for body, style in zip(bodies, original_styles):
        body.Master.Style = style
    write_json(
        request["body_view_manifest_path"],
        {"ok": True, "body_views": body_view_records},
    )

    manifest["ok"] = True
    write_json(request["manifest_path"], manifest)
except Exception as error:
    manifest["ok"] = False
    manifest["error_type"] = type(error).__name__
    manifest["error"] = str(error)
    write_json(request["manifest_path"], manifest)
    raise
