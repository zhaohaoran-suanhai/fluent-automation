# Python Script, API Version = V241
# ruff: noqa
import hashlib
import json
import os

from SpaceClaim.Api.V241 import (
    Application,
    Document,
    ExportOptions,
    IDesignBody,
    StlExportFormat,
    StlFileGranularity,
    Window,
    WindowExportFormat,
)
from SpaceClaim.Api.V241.Scripting.Commands import (
    Copy,
    Delete,
    NamedSelection,
)
from SpaceClaim.Api.V241.Scripting.Extensions import DocObjectExtensions
from SpaceClaim.Api.V241.Scripting.Selection import Selection


LENGTH_TO_MM = 1000.0
AREA_TO_MM2 = LENGTH_TO_MM * LENGTH_TO_MM
VOLUME_TO_MM3 = AREA_TO_MM2 * LENGTH_TO_MM
BOUNDARY_ROLES = ("car_body", "wheels")


def write_json(path, payload):
    with open(path, "w") as stream:
        json.dump(payload, stream, indent=2, ensure_ascii=True)


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        while True:
            block = stream.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest().upper()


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


def safe_float(callback, default=0.0):
    try:
        return float(callback())
    except Exception:
        return default


def master_to_occurrence_transform(value):
    return DocObjectExtensions.GetTransformToMaster(value).Inverse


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


def body_record(body):
    shape = body.Master.Shape
    transform = master_to_occurrence_transform(body)
    bounds = box_payload(shape.GetBoundingBox(transform, True))
    faces = list(body.Faces)
    edges = list(body.Edges)
    volume_mm3 = safe_float(lambda: shape.Volume) * VOLUME_TO_MM3
    area_mm2 = safe_float(lambda: shape.SurfaceArea) * AREA_TO_MM2
    path = hierarchy_path(body)
    return {
        "body": body,
        "body_type": str(body.Style),
        "bounding_box_mm": bounds,
        "volume_mm3": volume_mm3,
        "stable_signature": stable_signature(
            "body", path, bounds, len(faces), len(edges), volume_mm3 or area_mm2
        ),
    }


def body_bounds(body):
    transform = master_to_occurrence_transform(body)
    return box_payload(body.Master.Shape.GetBoundingBox(transform, True))


def face_record(face, body_signature):
    face_shape = face.Master.Shape
    geometry = face_shape.Geometry
    geometry_type = type_name(geometry)
    transform = master_to_occurrence_transform(face)
    bounds = box_payload(face_shape.GetBoundingBox(transform, True))
    area_mm2 = safe_float(lambda: face_shape.Area) * AREA_TO_MM2
    cylinder_radius_mm = None
    torus_major_radius_mm = None
    if geometry_type == "Cylinder":
        cylinder_radius_mm = float(geometry.Radius) * LENGTH_TO_MM
    elif geometry_type == "Torus":
        torus_major_radius_mm = float(geometry.MajorRadius) * LENGTH_TO_MM
    payload = "|".join(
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
        "face": face,
        "geometry_type": geometry_type,
        "bounding_box_mm": bounds,
        "area_mm2": area_mm2,
        "cylinder_radius_mm": cylinder_radius_mm,
        "torus_major_radius_mm": torus_major_radius_mm,
        "stable_signature": hashlib.sha256(payload.encode("utf-8")).hexdigest(),
    }


def close(left, right, tolerance_mm=0.1):
    return abs(float(left) - float(right)) <= tolerance_mm


def records_match(left, right):
    if left["geometry_type"] != right["geometry_type"]:
        return False
    for key in ("min", "max"):
        for first, second in zip(
            left["bounding_box_mm"][key], right["bounding_box_mm"][key]
        ):
            if not close(first, second):
                return False
    area_scale = max(abs(float(left["area_mm2"])), 1.0)
    return abs(float(left["area_mm2"]) - float(right["area_mm2"])) <= (
        area_scale * 1.0e-4
    )


def all_bodies(document):
    root = document.MainPart
    bodies = list(root.Bodies)
    bodies.extend(list(root.GetDescendants[IDesignBody]()))
    return bodies


def union_bounds(records):
    lows = [min(record["bounding_box_mm"]["min"][axis] for record in records) for axis in range(3)]
    highs = [max(record["bounding_box_mm"]["max"][axis] for record in records) for axis in range(3)]
    return {"min": lows, "max": highs}


request_path = os.path.join(os.getcwd(), "spaceclaim_request.json")
with open(request_path) as stream:
    request = json.load(stream)

approval = request["approval"]
version = Application.Version
report = {
    "ok": False,
    "operation": "car_geometry_prepare",
    "api_version": "V241",
    "application_version": "%s.%s.%s"
    % (
        version.MajorReleaseNumber,
        version.MinorReleaseNumber,
        version.ServicePack,
    ),
    "route": approval["approved_route"],
    "source_sha256": sha256_file(request["source_path"]),
    "applied_repairs": [],
    "external_fluid_region_target_count": 1,
    "retained_body_count": 0,
    "role_stls_exported": False,
    "boundary_role_counts": {},
    "round_trip_consistent": False,
    "error": None,
    "stage": "request_loaded",
}
boundary_manifest = {"ok": False, "roles": {}, "unclassified_face_count": None}
reload_report = {"ok": False, "round_trip_consistent": False}

try:
    report["stage"] = "validate_request"
    if report["source_sha256"] != approval["source_sha256"]:
        raise ValueError("source SHA-256 does not match approval")
    if approval["approved_route"] != "fluent_fault_tolerant_wrap_v1":
        raise ValueError("unsupported approved_route")

    report["stage"] = "open_source"
    document = Document.Open(request["source_path"], None)
    report["stage"] = "inventory_source_bodies"
    raw_source_records = [body_record(body) for body in all_bodies(document)]
    source_record_by_signature = dict(
        (record["stable_signature"], record) for record in raw_source_records
    )
    source_records = list(source_record_by_signature.values())
    approved_body_signatures = set(approval["body_signatures"])
    retained_records = [
        record
        for record in source_records
        if record["stable_signature"] in approved_body_signatures
    ]
    if set(record["stable_signature"] for record in retained_records) != approved_body_signatures:
        raise RuntimeError("approved body signatures do not match the source document")
    retained_bodies = [record["body"] for record in retained_records]
    report["stage"] = "inventory_source_faces"
    wheel_signatures = set(approval["wheel_signatures"])
    source_faces = []
    for record in retained_records:
        for face in record["body"].Faces:
            face_summary = face_record(face, record["stable_signature"])
            face_summary["is_wheel"] = face_summary["stable_signature"] in wheel_signatures
            source_faces.append(face_summary)
    matched_wheel_signatures = set(
        record["stable_signature"] for record in source_faces if record["is_wheel"]
    )
    if matched_wheel_signatures != wheel_signatures:
        raise RuntimeError("approved wheel signatures do not match the source document")

    report["stage"] = "remove_existing_groups"
    existing_groups = list(document.MainPart.Groups)
    if existing_groups:
        Delete.Execute(Selection.Create(existing_groups))
    report["stage"] = "remove_unapproved_bodies"
    obsolete_bodies = [
        record["body"]
        for record in source_records
        if record["stable_signature"] not in approved_body_signatures
    ]
    if obsolete_bodies:
        deleted = Delete.Execute(Selection.Create(obsolete_bodies))
        if deleted.Success is not True:
            raise RuntimeError("failed to remove unapproved source bodies")

    report["stage"] = "validate_retained_surface_assembly"
    vehicle_bounds = union_bounds(retained_records)
    report["vehicle_bounds_mm"] = vehicle_bounds
    final_records = [body_record(body) for body in all_bodies(document)]
    final_by_signature = dict(
        (record["stable_signature"], record) for record in final_records
    )
    if set(final_by_signature) != approved_body_signatures:
        raise RuntimeError("prepared document does not contain the exact approved bodies")
    retained_records = list(final_by_signature.values())
    retained_bodies = [record["body"] for record in retained_records]
    report["retained_body_count"] = len(retained_bodies)

    role_faces = dict((name, []) for name in BOUNDARY_ROLES)
    report["stage"] = "classify_vehicle_faces"
    for record in retained_records:
        for face in record["body"].Faces:
            final_face = face_record(face, record["stable_signature"])
            role = (
                "wheels"
                if final_face["stable_signature"] in wheel_signatures
                else "car_body"
            )
            role_faces[role].append(face)
    report["boundary_role_counts"] = dict(
        (name, len(role_faces[name])) for name in BOUNDARY_ROLES
    )
    boundary_manifest = {
        "ok": False,
        "roles": report["boundary_role_counts"],
        "unclassified_face_count": 0,
    }
    if any(not role_faces[name] for name in BOUNDARY_ROLES):
        raise RuntimeError("one or more required boundary roles are empty")

    report["stage"] = "create_named_selections"
    NamedSelection.Create(Selection.Create(retained_bodies), Selection.Empty(), "vehicle")
    for name in BOUNDARY_ROLES:
        NamedSelection.Create(
            Selection.Create(role_faces[name]), Selection.Empty(), name
        )
    expected_group_names = ["car_body", "vehicle", "wheels"]
    group_names = sorted(group.Name for group in document.MainPart.Groups)
    if group_names != expected_group_names:
        raise RuntimeError("named selection set is not exact")

    boundary_manifest = {
        "ok": True,
        "body_role": {"vehicle": len(retained_bodies)},
        "roles": report["boundary_role_counts"],
        "unclassified_face_count": 0,
        "source_face_count": len(source_faces),
        "matched_source_wheel_signature_count": len(matched_wheel_signatures),
    }

    report["stage"] = "save_snapshot"
    document.SaveAsSnapshot(request["prepared_geometry_path"])
    report["stage"] = "reload_snapshot"
    reloaded = Document.Open(request["prepared_geometry_path"], None)
    raw_reloaded_records = [body_record(body) for body in all_bodies(reloaded)]
    reloaded_by_signature = dict(
        (record["stable_signature"], record) for record in raw_reloaded_records
    )
    reloaded_bodies = [record["body"] for record in reloaded_by_signature.values()]
    reloaded_names = sorted(group.Name for group in reloaded.MainPart.Groups)
    reloaded_bounds = union_bounds(list(reloaded_by_signature.values()))
    bounds_repeatable = all(
        close(reloaded_bounds[key][axis], vehicle_bounds[key][axis])
        for key in ("min", "max")
        for axis in range(3)
    )
    round_trip_consistent = all(
        (
            len(reloaded_bodies) == len(retained_records),
            set(reloaded_by_signature) == approved_body_signatures,
            reloaded_names == expected_group_names,
            bounds_repeatable,
        )
    )
    reload_report = {
        "ok": round_trip_consistent,
        "round_trip_consistent": round_trip_consistent,
        "body_count": len(reloaded_bodies),
        "positive_body_count": len(reloaded_bodies),
        "named_selections": reloaded_names,
        "bounding_box_mm": reloaded_bounds,
        "bounds_repeatable": bounds_repeatable,
    }
    report["round_trip_consistent"] = round_trip_consistent
    report["ok"] = round_trip_consistent
    if not round_trip_consistent:
        raise RuntimeError("prepared SCDOC failed round-trip validation")

    report["stage"] = "create_role_surface_bodies"
    role_surface_bodies = {}
    role_surface_body_counts = {}
    reloaded_role_faces = dict((name, []) for name in BOUNDARY_ROLES)
    for record in reloaded_by_signature.values():
        for face in record["body"].Faces:
            reloaded_face = face_record(face, record["stable_signature"])
            role = (
                "wheels"
                if reloaded_face["stable_signature"] in wheel_signatures
                else "car_body"
            )
            reloaded_role_faces[role].append(face)
    for role in BOUNDARY_ROLES:
        copy_result = Copy.Execute(Selection.Create(reloaded_role_faces[role]))
        if copy_result.Success is not True:
            raise RuntimeError("failed to copy %s faces for STL export" % role)
        created_bodies = [
            value
            for value in copy_result.CreatedObjects
            if isinstance(value, IDesignBody)
        ]
        if not created_bodies:
            raise RuntimeError("copying %s faces created no surface bodies" % role)
        for index, body in enumerate(created_bodies, 1):
            body.Name = "%s_%03d" % (role, index)
        role_surface_bodies[role] = created_bodies
        role_surface_body_counts[role] = len(created_bodies)
    deleted = Delete.Execute(Selection.Create(retained_bodies))
    if deleted.Success is not True:
        raise RuntimeError("failed to remove solid source bodies before STL export")

    report["stage"] = "save_role_surface_snapshots"
    reloaded.SaveAsSnapshot(request["role_surface_snapshot_path"])
    for role in BOUNDARY_ROLES:
        reloaded.SaveAsSnapshot(request["role_export_snapshot_paths"][role])

    report["stage"] = "export_role_stls"
    export_options = ExportOptions.Create()
    export_options.ExportNames = True
    export_options.Stl.Format = StlExportFormat.Text
    export_options.Stl.FileGranularity = StlFileGranularity.SingleFile
    for role in BOUNDARY_ROLES:
        export_document = Document.Open(
            request["role_export_snapshot_paths"][role], None
        )
        export_bodies = list(
            export_document.MainPart.GetDescendants[IDesignBody]()
        )
        target_prefix = role + "_"
        target_bodies = [
            body
            for body in export_bodies
            if body.Name.startswith(target_prefix)
        ]
        other_bodies = [
            body
            for body in export_bodies
            if not body.Name.startswith(target_prefix)
        ]
        if len(target_bodies) != role_surface_body_counts[role]:
            raise RuntimeError(
                "role export snapshot has an unexpected %s body count" % role
            )
        if other_bodies:
            isolated = Delete.Execute(Selection.Create(other_bodies))
            if isolated.Success is not True:
                raise RuntimeError("failed to isolate %s STL bodies" % role)
        Window.ActiveWindow.Export(
            WindowExportFormat.STL,
            request["role_stl_paths"][role],
            export_options,
        )
    report["role_stls_exported"] = all(
        os.path.isfile(request["role_stl_paths"][role])
        for role in BOUNDARY_ROLES
    )
    report["stl_role_surface_body_counts"] = role_surface_body_counts
    if not report["role_stls_exported"]:
        raise RuntimeError("SpaceClaim role STL export did not create all outputs")
    report["stage"] = "complete"
except Exception as error:
    report["error"] = {"type": type(error).__name__, "message": repr(error)}
    write_json(request["preparation_report_path"], report)
    write_json(request["boundary_manifest_path"], boundary_manifest)
    write_json(request["reload_report_path"], reload_report)
    raise

write_json(request["preparation_report_path"], report)
write_json(request["boundary_manifest_path"], boundary_manifest)
write_json(request["reload_report_path"], reload_report)
