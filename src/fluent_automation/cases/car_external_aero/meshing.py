from __future__ import annotations

import json
import re
import shutil
import sys
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path

from fluent_automation.cases.car_external_aero.contracts import (
    load_car_geometry_approval,
)
from fluent_automation.local_ansys.config import FluentConfig
from fluent_automation.local_ansys.errors import (
    JobExecutionError,
    JobStage,
    job_stage_errors,
)
from fluent_automation.local_ansys.launcher import (
    close_fluent_session,
    launch_fluent_session,
)

MESH_CONTRACT = {
    "target_min_cells": 1_000_000,
    "target_max_cells": 3_000_000,
    "prism_layers": 5,
    "prism_growth_rate": 1.2,
    "wake_length_factor": 4.0,
    "minimum_orthogonal_quality": 0.05,
    "maximum_skewness": 0.95,
}

SURFACE_CONTROLS = {
    "minimum_size_mm": 15.0,
    "maximum_size_mm": 300.0,
    "growth_rate": 1.2,
    "curvature_normal_angle_deg": 15.0,
    "cells_per_gap": 3.0,
}

VOLUME_CONTROLS = {
    "maximum_cell_length_mm": 450.0,
    "growth_rate": 1.2,
}

COARSE_CLOSURE_PROFILE = {
    "volume_fill": "hexcore",
    "region_size_mm": 800.0,
    "boundary_layers": 0,
    "enforce_production_cell_range": False,
}

FULL_BOUNDARY_ROLES = frozenset(
    {
        "inlet",
        "outlet",
        "side_left",
        "side_right",
        "top",
        "ground",
        "car_body",
        "wheels",
    }
)

REQUIRED_TASKS = (
    "Import CAD and Part Management",
    "Describe Geometry and Flow",
    "Create External Flow Boundaries",
    "Update Region Settings",
    "Choose Mesh Control Options",
    "Generate the Surface Mesh",
    "Update Boundaries",
    "Add Boundary Layers",
    "Generate the Volume Mesh",
)


def mesh_profile_contract(profile: str) -> dict[str, object]:
    if profile != "coarse_closure":
        raise ValueError(f"unsupported mesh profile: {profile}")
    return dict(COARSE_CLOSURE_PROFILE)


def required_tasks_for_profile(profile: str) -> tuple[str, ...]:
    contract = mesh_profile_contract(profile)
    if contract["boundary_layers"] == 0:
        return tuple(name for name in REQUIRED_TASKS if name != "Add Boundary Layers")
    return REQUIRED_TASKS


def _write_json(path: Path, payload: object) -> None:
    with job_stage_errors(JobStage.ARTIFACT_VALIDATION):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False, default=str),
            encoding="utf-8",
        )


def validate_car_meshing_inputs(geometry: Path, approval_path: Path) -> None:
    if geometry.suffix.lower() != ".stl":
        raise ValueError(f"expected a .stl file: {geometry}")
    if not geometry.is_file() or geometry.stat().st_size <= 0:
        raise FileNotFoundError(geometry)
    if approval_path.suffix.lower() != ".json":
        raise ValueError(f"geometry approval must be a JSON file: {approval_path}")
    if not approval_path.is_file() or approval_path.stat().st_size <= 0:
        raise FileNotFoundError(approval_path)


def _inspect_ascii_stl(path: Path) -> dict[str, object]:
    solid_names: list[str] = []
    minimum = [float("inf")] * 3
    maximum = [float("-inf")] * 3
    vertex_count = 0
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            stripped = line.strip()
            if stripped.startswith("solid "):
                solid_names.append(stripped.removeprefix("solid ").strip())
            elif stripped.startswith("vertex "):
                fields = stripped.split()
                if len(fields) != 4:
                    raise ValueError(f"invalid ASCII STL vertex line: {stripped}")
                coordinates = [float(value) for value in fields[1:]]
                for axis, coordinate in enumerate(coordinates):
                    minimum[axis] = min(minimum[axis], coordinate)
                    maximum[axis] = max(maximum[axis], coordinate)
                vertex_count += 1
    if not solid_names or vertex_count == 0:
        raise ValueError(f"ASCII STL has no named solids or vertices: {path}")
    return {
        "solid_names": solid_names,
        "bounds_mm": {"min": minimum, "max": maximum},
    }


def _external_boundary_arguments(
    *, object_names: list[str], bounds_mm: Mapping[str, object], approval
) -> dict[str, object]:
    minimum = [float(value) for value in bounds_mm["min"]]
    maximum = [float(value) for value in bounds_mm["max"]]
    length = float(approval.vehicle_length_mm)
    return {
        "ExternalBoundariesName": "external-domain",
        "CreationMethod": "Create new boundary",
        "ExtractionMethod": "wrap",
        "SelectionType": "object",
        "ObjectSelectionList": object_names,
        "BoundingBoxObject": {
            "SizeRelativeLength": "Directly specify coordinates",
            "Xmin": minimum[0] - 3.0 * length,
            "Xmax": maximum[0] + 8.0 * length,
            "Ymin": float(approval.ground_coordinate_mm),
            "Ymax": maximum[1] + 3.0 * length,
            "Zmin": minimum[2] - 3.0 * length,
            "Zmax": maximum[2] + 3.0 * length,
        },
    }


def _fluid_region_arguments(
    *, object_name: str, bounds_mm: Mapping[str, object], approval
) -> dict[str, object]:
    minimum = [float(value) for value in bounds_mm["min"]]
    maximum = [float(value) for value in bounds_mm["max"]]
    length = float(approval.vehicle_length_mm)
    return {
        "MaterialPointsName": "external-fluid",
        "MptMethodType": "Numerical Inputs",
        "NewRegionType": "fluid",
        "SelectionType": "object",
        "ObjectSelectionList": [object_name],
        "X": minimum[0] - length,
        "Y": float(approval.ground_coordinate_mm) + 0.5 * length,
        "Z": 0.5 * (minimum[2] + maximum[2]),
    }


def _update_region_arguments(
    region_name: str, *, volume_fill: str = "tet"
) -> dict[str, object]:
    return {
        "FilterCategory": "Identified Regions",
        "RegionNameList": [region_name],
        "RegionMeshMethodList": ["wrap"],
        "RegionTypeList": ["fluid"],
        "RegionVolumeFillList": [volume_fill],
        "RegionLeakageSizeList": [""],
    }


def _boundary_layer_arguments(name: str) -> dict[str, object]:
    wall_zones = ["car_body", "wheels"]
    return {
        "BLControlName": name,
        "OffsetMethodType": "last-ratio",
        "NumberOfLayers": MESH_CONTRACT["prism_layers"],
        "Rate": MESH_CONTRACT["prism_growth_rate"],
        "ZoneSelectionList": wall_zones,
        "BLZoneList": wall_zones,
        "BLRegionList": ["external-fluid"],
    }


def _volume_mesh_arguments(
    object_names: list[str],
    region_name: str,
    *,
    volume_fill: str = "tet",
    region_size_mm: float = VOLUME_CONTROLS["maximum_cell_length_mm"],
) -> dict[str, object]:
    size = str(float(region_size_mm))
    all_region_names = [*object_names, region_name]
    return {
        "AllRegionNameList": all_region_names,
        "AllRegionVolumeFillList": [
            *(["none"] * len(object_names)),
            volume_fill,
        ],
        "AllRegionSizeList": [size] * len(all_region_names),
        "RegionNameList": [region_name],
        "RegionVolumeFillList": [volume_fill],
        "RegionSizeList": [size],
        "EnableParallel": True,
        "TetPolyGrowthRate": VOLUME_CONTROLS["growth_rate"],
        "MeshQuality": 0.06,
        "OrthogonalQuality": 0.06,
    }


def _last_number(pattern: str, text: str, converter):
    matches = re.findall(pattern, text, flags=re.IGNORECASE | re.MULTILINE)
    return converter(str(matches[-1]).rstrip(".")) if matches else None


def parse_meshing_transcript(text: str) -> dict[str, object]:
    minimum_orthogonal_quality = _last_number(
        r"minimum\s+Orthogonal\s+Quality\s+of\s*:\s*([0-9.eE+\-]+)",
        text,
        float,
    )
    if minimum_orthogonal_quality is None:
        minimum_orthogonal_quality = _last_number(
            r"Overall\s+Summary\s+\d+\s+\d+\s+([0-9.eE+\-]+)\s+\d+",
            text,
            float,
        )
    cell_count = _last_number(
        r"(?:-+\s*)?([0-9]+)\s+cells\s+were\s+created",
        text,
        int,
    )
    if cell_count is None:
        cell_count = _last_number(
            r"Total\s+cells\s*:\s*([0-9]+)", text, int
        )
    mesh_check_complete = bool(
        re.search(
            r"Mesh\s+check\s+complete|Checking\s+mesh",
            text,
            re.IGNORECASE,
        )
    )
    negative_cell_count = _last_number(
        r"([0-9]+)\s+negative(?:\s+volume)?\s+cells?", text, int
    )
    minimum_volume = _last_number(
        r"minimum\s+volume\s*\([^)]*\)\s*:\s*([0-9.eE+\-]+)",
        text,
        float,
    )
    if (
        negative_cell_count is None
        and minimum_volume is not None
        and minimum_volume > 0.0
        and mesh_check_complete
    ):
        negative_cell_count = 0
    maximum_skewness = _last_number(
        r"(?:final\s+maximum\s+surface\s+skewness\s+is|"
        r"with\s+a\s+maximum\s+skewness\s+of)\s+([0-9.eE+\-]+)",
        text,
        float,
    )
    if maximum_skewness is None:
        maximum_skewness = _last_number(
            r"maximum-skewness\s+face\s+count[\s\S]*?"
            r"Overall\s+Summary\s+\d+\s+[0-9.eE+\-]+\s+"
            r"([0-9.eE+\-]+)\s+\d+",
            text,
            float,
        )
    return {
        "minimum_orthogonal_quality": minimum_orthogonal_quality,
        "maximum_skewness": maximum_skewness,
        "cell_count": cell_count,
        "negative_cell_count": negative_cell_count,
        "cell_zone_count": _last_number(
            r"Total\s+Number\s+of\s+Cell\s+Zones\s*:\s*([0-9]+)",
            text,
            int,
        ),
        "mesh_check_complete": mesh_check_complete,
    }


def _canonical_role(name: str, expected: set[str]) -> str | None:
    normalized = name.lower().replace("-", "_")
    for role in expected:
        if normalized == role or normalized.endswith("_" + role):
            return role
    return None


def _canonical_zone_renames(face_zone_names: list[str]) -> dict[str, str]:
    aliases = {
        "external_domain_xmin": "inlet",
        "external_domain_xmax": "outlet",
        "external_domain_ymin": "ground",
        "external_domain_ymax": "top",
        "external_domain_zmin": "side_left",
        "external_domain_zmax": "side_right",
    }
    renames: dict[str, str] = {}
    for name in face_zone_names:
        normalized = name.lower().replace("-", "_")
        role = aliases.get(normalized)
        if role is None and normalized.startswith("car_body_"):
            role = "car_body"
        if role is None and normalized.startswith("wheels_"):
            role = "wheels"
        if role is not None and name != role:
            renames[name] = role
    return renames


def _canonical_zone_groups(face_zone_names: list[str]) -> dict[str, list[str]]:
    groups = {"car_body": [], "wheels": []}
    for name in face_zone_names:
        normalized = name.lower().replace("-", "_")
        if normalized.startswith("car_body_"):
            groups["car_body"].append(name)
        elif normalized.startswith("wheels_"):
            groups["wheels"].append(name)
    return groups


def mesh_acceptance(
    quality: Mapping[str, object],
    *,
    cell_zone_names: list[str],
    face_zone_names: list[str],
    mesh_nonempty: bool,
    tasks_up_to_date: bool,
    vehicle_mode: str,
    mesh_profile: str | None = None,
    fresh_reload_ok: bool = True,
    solver_case_nonempty: bool = True,
) -> dict[str, object]:
    if mesh_profile is not None:
        mesh_profile_contract(mesh_profile)
    expected_roles = set(FULL_BOUNDARY_ROLES)
    if vehicle_mode == "half":
        expected_roles.add("symmetry_center")
    canonical_roles = [
        role
        for name in face_zone_names
        if (role := _canonical_role(name, expected_roles)) is not None
    ]
    minimum = quality.get("minimum_orthogonal_quality")
    maximum = quality.get("maximum_skewness")
    cell_count = quality.get("cell_count")
    negative_cells = quality.get("negative_cell_count")
    minimum_ok = (
        isinstance(minimum, (int, float))
        and not isinstance(minimum, bool)
        and float(minimum) > MESH_CONTRACT["minimum_orthogonal_quality"]
    )
    maximum_ok = (
        isinstance(maximum, (int, float))
        and not isinstance(maximum, bool)
        and float(maximum) < MESH_CONTRACT["maximum_skewness"]
    )
    cell_count_in_target_range = (
        type(cell_count) is int
        and MESH_CONTRACT["target_min_cells"]
        <= cell_count
        <= MESH_CONTRACT["target_max_cells"]
    )
    no_negative_cells = type(negative_cells) is int and negative_cells == 0
    prism_layers_exact = quality.get("prism_layers") == MESH_CONTRACT["prism_layers"]
    single_region = len(cell_zone_names) == 1
    exact_roles = (
        set(canonical_roles) == expected_roles
        and len(canonical_roles) == len(expected_roles)
        and len(face_zone_names) == len(expected_roles)
    )
    mesh_check_complete = quality.get("mesh_check_complete") is True
    common_gates_ok = all(
        (
            minimum_ok,
            maximum_ok,
            no_negative_cells,
            single_region,
            exact_roles,
            mesh_check_complete,
            mesh_nonempty,
            tasks_up_to_date,
            fresh_reload_ok,
            solver_case_nonempty,
        )
    )
    production_mesh_ready = all(
        (common_gates_ok, cell_count_in_target_range, prism_layers_exact)
    )
    coarse_closure_ready = (
        mesh_profile == "coarse_closure"
        and common_gates_ok
        and type(cell_count) is int
        and cell_count > 0
    )
    ok = (
        coarse_closure_ready
        if mesh_profile == "coarse_closure"
        else production_mesh_ready
    )
    return {
        "mesh_profile": mesh_profile or "production",
        "ok": ok,
        "ready_for_solver": ok,
        "coarse_closure_ready": coarse_closure_ready,
        "production_mesh_ready": production_mesh_ready,
        "minimum_orthogonal_quality_ok": minimum_ok,
        "maximum_skewness_ok": maximum_ok,
        "cell_count_in_target_range": cell_count_in_target_range,
        "no_negative_cells": no_negative_cells,
        "prism_layers_exact": prism_layers_exact,
        "single_external_fluid_region": single_region,
        "exact_boundary_roles": exact_roles,
        "boundary_roles": sorted(set(canonical_roles)),
        "mesh_check_complete": mesh_check_complete,
        "mesh_nonempty": mesh_nonempty,
        "tasks_up_to_date": tasks_up_to_date,
        "fresh_reload_ok": fresh_reload_ok,
        "solver_case_nonempty": solver_case_nonempty,
    }


def _task_snapshot(workflow) -> dict[str, object]:
    return {
        name: workflow.TaskObject[name].get_state()
        for name in workflow.TaskObject.get_object_names()
    }


def _workflow_diagnostic(workflow, session=None) -> dict[str, object]:
    tasks: dict[str, object] = {}
    for name in workflow.TaskObject.get_object_names():
        task = workflow.TaskObject[name]
        try:
            arguments = task.Arguments.get_state()
        except Exception as exc:
            arguments = {"error": repr(exc)}
        tasks[name] = {"state": task.get_state(), "arguments": arguments}
    command_fields = {
        "DescribeGeometryAndFlow": (
            "FlowType",
            "AddEnclosure",
            "CloseCaps",
            "LocalRefinementRegions",
        ),
        "CreateExternalFlowBoundaries": (
            "CreationMethod",
            "ExtractionMethod",
            "SelectionType",
        ),
        "IdentifyRegions": (
            "MptMethodType",
            "NewRegionType",
            "SelectionType",
        ),
        "ChooseMeshControlOptions": (
            "ReadOrCreate",
            "CreationMethod",
            "ViewOption",
        ),
        "GenerateTheSurfaceMeshFTM": (
            "SeparateSurface",
            "AutoAssignZoneTypes",
        ),
        "GenerateTheVolumeMeshFTM": (),
    }
    command_metadata: dict[str, object] = {}
    if session is not None:
        for command_name, fields in command_fields.items():
            try:
                arguments = getattr(session.meshing, command_name).create_instance()
                values: dict[str, object] = {}
                for field in fields:
                    item = getattr(arguments, field)
                    values[field] = {
                        "allowed_values": item.allowed_values(),
                        "default": item.default_value(),
                    }
                command_metadata[command_name] = values
            except Exception as exc:
                command_metadata[command_name] = {"error": repr(exc)}
    return {
        "task_names": list(tasks),
        "tasks": tasks,
        "command_metadata": command_metadata,
    }


def _part_management_inventory(session) -> dict[str, object]:
    inventory: dict[str, object] = {}
    for collection_name in ("Node", "AssemblyNode", "ObjectSetting"):
        collection = getattr(session.PartManagement, collection_name)
        objects: dict[str, object] = {}
        for name in collection.get_object_names():
            try:
                objects[name] = collection[name].get_state()
            except Exception as exc:
                objects[name] = {"error": repr(exc)}
        inventory[collection_name] = objects
    return inventory


def _pm_file_management_inventory(session) -> dict[str, object]:
    file_manager = session.PMFileManagement.FileManager
    files = session.PMFileManagement.File
    file_states: dict[str, object] = {}
    for name in files.get_object_names():
        try:
            file_states[name] = files[name].get_state()
        except Exception as exc:
            file_states[name] = {"error": repr(exc)}
    try:
        manager_state: object = file_manager.get_state()
    except Exception as exc:
        manager_state = {"error": repr(exc)}
    return {"FileManager": manager_state, "File": file_states}


def _ftm_import_arguments(geometry: Path) -> dict[str, object]:
    return {
        "Context": 0,
        "CreateObjectPer": "One per part",
        "FMDFileName": geometry.as_posix(),
        "FileLoaded": "yes",
        "ObjectSetting": "DefaultObjectSetting",
    }


def _import_command_metadata(session) -> dict[str, object]:
    arguments = session.meshing.PartManagement.create_instance()
    metadata: dict[str, object] = {}
    for field in ("CreateObjectPer", "FileLengthUnit"):
        item = getattr(arguments, field)
        metadata[field] = {
            "allowed_values": item.allowed_values(),
            "default": item.default_value(),
        }
    return metadata


def _describe_geometry_arguments() -> dict[str, object]:
    return {
        "FlowType": "External flow around object",
        "AddEnclosure": "Yes",
        "CloseCaps": "No",
        "LocalRefinementRegions": "No",
    }


def _external_boundary_command_metadata(session) -> dict[str, object]:
    arguments = session.meshing.CreateExternalFlowBoundaries.create_instance()
    metadata: dict[str, object] = {}
    for field in (
        "CreationMethod",
        "ExtractionMethod",
        "SelectionType",
        "ObjectSelectionList",
    ):
        item = getattr(arguments, field)
        metadata[field] = {
            "allowed_values": item.allowed_values(),
            "default": item.default_value(),
        }
    size_mode = arguments.BoundingBoxObject.SizeRelativeLength
    metadata["BoundingBoxObject.SizeRelativeLength"] = {
        "allowed_values": size_mode.allowed_values(),
        "default": size_mode.default_value(),
    }
    return metadata


def _tasks_up_to_date(
    snapshot: Mapping[str, object], required_tasks: tuple[str, ...] = REQUIRED_TASKS
) -> bool:
    return all(
        isinstance(snapshot.get(name), Mapping)
        and snapshot[name].get("State") == "Up-to-date"
        for name in required_tasks
    )


def _zone_names_by_type(group) -> tuple[list[str], dict[str, str]]:
    names: list[str] = []
    zone_types: dict[str, str] = {}
    for zone_type in group.child_names:
        collection = getattr(group, zone_type)
        try:
            object_names = list(collection.get_object_names())
        except Exception:
            continue
        for name in object_names:
            if name not in zone_types:
                names.append(name)
                zone_types[name] = zone_type
    return names, zone_types


def _solver_zone_inventory(session) -> dict[str, object]:
    cell_zone_names, cell_zone_types = _zone_names_by_type(
        session.setup.cell_zone_conditions
    )
    face_zone_names, face_zone_types = _zone_names_by_type(
        session.setup.boundary_conditions
    )
    boundary_zone_names = [
        name for name in face_zone_names if face_zone_types[name] != "interior"
    ]
    return {
        "cell_zone_names": cell_zone_names,
        "face_zone_names": boundary_zone_names,
        "zone_types": {**cell_zone_types, **face_zone_types},
    }


def _collect_transcript_text(run_root: Path) -> str:
    candidates = sorted(
        run_root.glob("fluent-*.trn"), key=lambda path: path.stat().st_mtime
    )
    return "\n".join(
        path.read_text(encoding="utf-8", errors="replace")
        for path in candidates
        if path.is_file()
    )


def _configure_boundary_layers(workflow) -> dict[str, object]:
    name = "car-wall-layers"
    parent = workflow.TaskObject["Add Boundary Layers"]
    parent.Arguments.set_state({"BLControlName": name})
    parent.AddChildToTask()
    parent.InsertCompoundChildTask()
    child = workflow.TaskObject[name]
    arguments = _boundary_layer_arguments(name)
    child.Arguments.set_state(arguments)
    parent.Arguments.set_state({})
    child.Execute()
    return arguments


def run_car_meshing(
    geometry: Path,
    approval_path: Path,
    run_root: Path,
    mesh_profile: str = "coarse_closure",
) -> dict[str, object]:
    geometry = geometry.resolve()
    approval_path = approval_path.resolve()
    run_root = run_root.resolve()
    validate_car_meshing_inputs(geometry, approval_path)
    approval = load_car_geometry_approval(approval_path)
    profile_contract = mesh_profile_contract(mesh_profile)
    if approval.approved_route != "fluent_fault_tolerant_wrap_v1":
        raise ValueError(
            "car meshing requires fluent_fault_tolerant_wrap_v1"
        )

    mesh_path = run_root / "artifacts" / "car-external-aero.msh.h5"
    solver_case_path = (
        run_root / "artifacts" / "car-external-aero-canonical.cas.h5"
    )
    quality_path = run_root / "artifacts" / "mesh-quality.json"
    checkpoint_path = run_root / "evidence" / "meshing-checkpoint.json"
    transcript_path = run_root / "evidence" / "meshing-transcript.trn"
    zone_inventory_path = run_root / "evidence" / "zone-inventory.json"
    raw_zone_inventory_path = (
        run_root / "evidence" / "zone-inventory-before-rename.json"
    )
    fresh_zone_inventory_path = (
        run_root / "evidence" / "fresh-reload-zone-inventory.json"
    )
    launch_report_path = run_root / "evidence" / "launch_report.json"
    fresh_launch_report_path = (
        run_root / "evidence" / "fresh-reload-launch-report.json"
    )
    workflow_diagnostic_path = (
        run_root / "evidence" / "workflow-diagnostic.json"
    )
    part_inventory_path = run_root / "evidence" / "part-management.json"
    part_inventory_after_import_path = (
        run_root / "evidence" / "part-management-after-import.json"
    )
    pm_file_after_input_path = (
        run_root / "evidence" / "pm-file-after-input.json"
    )
    pm_file_after_load_path = (
        run_root / "evidence" / "pm-file-after-load.json"
    )
    import_task_before_set_path = (
        run_root / "evidence" / "import-task-before-set.json"
    )
    import_task_after_set_path = (
        run_root / "evidence" / "import-task-after-set.json"
    )
    external_boundary_metadata_path = (
        run_root / "evidence" / "external-boundary-command-metadata.json"
    )
    external_boundary_contract_path = (
        run_root / "evidence" / "external-boundary-contract.json"
    )
    workflow_after_external_path = (
        run_root / "evidence" / "workflow-after-external-boundary.json"
    )
    workflow_after_region_path = (
        run_root / "evidence" / "workflow-after-region-settings.json"
    )
    workflow_after_surface_path = (
        run_root / "evidence" / "workflow-after-surface-mesh.json"
    )
    input_geometry = run_root / "input" / geometry.name
    result: dict[str, object] = {
        "ok": False,
        "stage": "launch",
        "geometry": str(geometry),
        "approval": str(approval_path),
        "approved_route": approval.approved_route,
        "mesh_profile": mesh_profile,
        "mesh_profile_contract": profile_contract,
        "mesh_contract": MESH_CONTRACT,
        "surface_controls": SURFACE_CONTROLS,
        "volume_controls": VOLUME_CONTROLS,
        "wake_length_mm": (
            approval.vehicle_length_mm * MESH_CONTRACT["wake_length_factor"]
        ),
        "started_at": datetime.now().isoformat(timespec="seconds"),
    }
    _write_json(checkpoint_path, result)
    with job_stage_errors(JobStage.ARTIFACT_VALIDATION):
        input_geometry.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(geometry, input_geometry)
        stl_inspection = _inspect_ascii_stl(input_geometry)
        result["stl_inspection"] = stl_inspection
        _write_json(checkpoint_path, result)

    session = None
    launch_report = None
    workflow_snapshot: dict[str, object] = {}
    zone_inventory: dict[str, object] = {
        "cell_zone_names": [],
        "face_zone_names": [],
        "zone_types": {},
    }
    boundary_layer_arguments: dict[str, object] = {}
    zone_renames: dict[str, str] = {}
    fresh_reload_ok = False
    workflow = None
    try:
        session, launch_report = launch_fluent_session(
            config=FluentConfig.from_env(),
            mode="meshing",
            cwd=run_root,
            ui_mode="no_gui_or_graphics",
            start_timeout=60,
            report_path=launch_report_path,
            extra_launch_kwargs={"start_transcript": True},
        )
        result["launch_kwargs"] = launch_report.launch_kwargs
        workflow = session.workflow
        workflow.InitializeWorkflow(WorkflowType="Fault-tolerant Meshing")

        result["stage"] = "import-geometry"
        result["import_step"] = "before-input-file-changed"
        _write_json(checkpoint_path, result)
        input_file_changed = session.PartManagement.InputFileChanged(
            FilePath=input_geometry.as_posix(),
            IgnoreSolidNames=False,
            PartPerBody=True,
            FileLengthUnit="mm",
        )
        result["input_file_changed_result"] = input_file_changed
        result["import_step"] = "part-management-input-file-changed"
        _write_json(checkpoint_path, result)
        _write_json(
            pm_file_after_input_path,
            _pm_file_management_inventory(session),
        )
        load_files = session.PMFileManagement.FileManager.LoadFiles()
        result["load_files_result"] = load_files
        result["import_step"] = "part-management-files-loaded"
        _write_json(checkpoint_path, result)
        _write_json(
            pm_file_after_load_path,
            _pm_file_management_inventory(session),
        )
        _write_json(part_inventory_path, _part_management_inventory(session))
        session.PartManagement.ObjectSetting[
            "DefaultObjectSetting"
        ].OneZonePer.set_state("body")
        import_task = workflow.TaskObject["Import CAD and Part Management"]
        _write_json(
            import_task_before_set_path,
            import_task.Arguments.get_state(),
        )
        import_task.Arguments.set_state(_ftm_import_arguments(input_geometry))
        _write_json(
            import_task_after_set_path,
            {
                "state": import_task.Arguments.get_state(),
                "command_metadata": _import_command_metadata(session),
            },
        )
        import_task.Execute()
        _write_json(
            part_inventory_after_import_path,
            _part_management_inventory(session),
        )
        result["import_step"] = "workflow-import-executed"
        _write_json(checkpoint_path, result)

        result["stage"] = "describe-geometry-and-flow"
        _write_json(checkpoint_path, result)
        describe = workflow.TaskObject["Describe Geometry and Flow"]
        describe.Arguments.set_state(_describe_geometry_arguments())
        describe.UpdateChildTasks(SetupTypeChanged=False)
        describe.Execute()
        _write_json(
            external_boundary_metadata_path,
            _external_boundary_command_metadata(session),
        )
        result["stage"] = "create-external-flow-boundaries"
        _write_json(checkpoint_path, result)
        external_boundary_arguments = _external_boundary_arguments(
            object_names=list(stl_inspection["solid_names"]),
            bounds_mm=stl_inspection["bounds_mm"],
            approval=approval,
        )
        _write_json(
            external_boundary_contract_path,
            external_boundary_arguments,
        )
        external_boundary = workflow.TaskObject[
            "Create External Flow Boundaries"
        ]
        external_boundary.Arguments.set_state(external_boundary_arguments)
        external_boundary.Execute()
        _write_json(
            workflow_after_external_path,
            _workflow_diagnostic(workflow, session),
        )

        result["stage"] = "identify-regions"
        _write_json(checkpoint_path, result)
        fluid_region_arguments = _fluid_region_arguments(
            object_name="external-domain",
            bounds_mm=stl_inspection["bounds_mm"],
            approval=approval,
        )
        identify_regions = workflow.TaskObject["Identify Regions"]
        identify_regions.Arguments.set_state(fluid_region_arguments)
        identify_regions.AddChildToTask()
        identify_regions.InsertCompoundChildTask()
        fluid_region = workflow.TaskObject["external-fluid"]
        fluid_region.Arguments.set_state(fluid_region_arguments)
        identify_regions.Arguments.set_state({})
        fluid_region.Execute()

        result["stage"] = "update-region-settings"
        _write_json(checkpoint_path, result)
        update_region = workflow.TaskObject["Update Region Settings"]
        update_region.Arguments.set_state(
            _update_region_arguments(
                "external-fluid",
                volume_fill=str(profile_contract["volume_fill"]),
            )
        )
        update_region.Execute()

        result["stage"] = "choose-mesh-control-options"
        _write_json(checkpoint_path, result)
        choose_mesh_controls = workflow.TaskObject["Choose Mesh Control Options"]
        choose_mesh_controls.Arguments.set_state(
            {
                "ReadOrCreate": "Create new",
                "CreationMethod": "Default",
                "ViewOption": "Task View",
                "GlobalMin": SURFACE_CONTROLS["minimum_size_mm"],
                "GlobalMax": SURFACE_CONTROLS["maximum_size_mm"],
                "GlobalGrowthRate": SURFACE_CONTROLS["growth_rate"],
            }
        )
        choose_mesh_controls.UpdateChildTasks(SetupTypeChanged=False)
        choose_mesh_controls.Execute()
        _write_json(
            workflow_after_region_path,
            _workflow_diagnostic(workflow, session),
        )

        result["stage"] = "surface-mesh"
        _write_json(checkpoint_path, result)
        surface_task = workflow.TaskObject["Generate the Surface Mesh"]
        surface_task.Execute()
        _write_json(
            workflow_after_surface_path,
            _workflow_diagnostic(workflow, session),
        )

        result["stage"] = "update-boundaries"
        _write_json(checkpoint_path, result)
        workflow.TaskObject["Update Boundaries"].Execute()

        if int(profile_contract["boundary_layers"]):
            result["stage"] = "boundary-layers"
            _write_json(checkpoint_path, result)
            boundary_layer_arguments = _configure_boundary_layers(workflow)
        else:
            result["boundary_layers_skipped"] = True
            _write_json(checkpoint_path, result)

        result["stage"] = "volume-mesh"
        _write_json(checkpoint_path, result)
        volume_task = workflow.TaskObject["Generate the Volume Mesh"]
        volume_task.Arguments.set_state(
            _volume_mesh_arguments(
                list(stl_inspection["solid_names"]),
                "external-fluid",
                volume_fill=str(profile_contract["volume_fill"]),
                region_size_mm=float(profile_contract["region_size_mm"]),
            )
        )
        volume_task.Execute()
        session.tui.file.write_mesh(mesh_path.as_posix())
        workflow_snapshot = _task_snapshot(workflow)

        result["stage"] = "solver-zone-audit"
        _write_json(checkpoint_path, result)
        session = session.switch_to_solver()
        session.tui.mesh.check()
        raw_zone_inventory = _solver_zone_inventory(session)
        _write_json(raw_zone_inventory_path, raw_zone_inventory)
        zone_groups = _canonical_zone_groups(
            list(raw_zone_inventory["face_zone_names"])
        )
        for names in zone_groups.values():
            if len(names) > 1:
                session.mesh.modify_zones.merge_zones(zone_names=names)
        grouped_zone_inventory = _solver_zone_inventory(session)
        zone_renames = _canonical_zone_renames(
            list(grouped_zone_inventory["face_zone_names"])
        )
        for old_name, new_name in zone_renames.items():
            session.mesh.modify_zones.zone_name(
                zone_name=old_name, new_name=new_name
            )
        session.mesh.repair_improve.improve_quality()
        session.tui.mesh.quality()
        session.tui.mesh.check()
        zone_inventory = _solver_zone_inventory(session)
        session.file.write_case(
            file_name=solver_case_path.as_posix()
        )
        _write_json(zone_inventory_path, zone_inventory)
        result.update(
            stage="closing",
            workflow_tasks=workflow_snapshot,
            boundary_layer_arguments=boundary_layer_arguments,
            zone_groups=zone_groups,
            zone_renames=zone_renames,
            zone_inventory=zone_inventory,
        )
        _write_json(checkpoint_path, result)
    except JobExecutionError:
        raise
    except Exception as exc:
        if workflow is not None:
            _write_json(
                workflow_diagnostic_path,
                _workflow_diagnostic(workflow, session),
            )
        raise JobExecutionError(JobStage.MESH_OR_GEOMETRY, str(exc)) from exc
    finally:
        if session is not None and launch_report is not None:
            primary_error = sys.exc_info()[1]
            try:
                close_fluent_session(
                    session, launch_report, report_path=launch_report_path
                )
            except Exception:
                if primary_error is None:
                    raise

    fresh_session = None
    fresh_launch_report = None
    result["stage"] = "fresh-solver-reload"
    _write_json(checkpoint_path, result)
    try:
        fresh_session, fresh_launch_report = launch_fluent_session(
            config=FluentConfig.from_env(),
            mode="solver",
            cwd=run_root,
            ui_mode="no_gui_or_graphics",
            start_timeout=60,
            report_path=fresh_launch_report_path,
            extra_launch_kwargs={"start_transcript": True},
        )
        fresh_session.file.read_case(file_name=solver_case_path.as_posix())
        fresh_session.tui.mesh.check()
        fresh_zone_inventory = _solver_zone_inventory(fresh_session)
        _write_json(fresh_zone_inventory_path, fresh_zone_inventory)
        fresh_reload_ok = fresh_zone_inventory == zone_inventory
        result["fresh_reload_zone_inventory"] = fresh_zone_inventory
    except Exception as exc:
        result["fresh_reload_error"] = f"{type(exc).__name__}: {exc}"
    finally:
        if fresh_session is not None and fresh_launch_report is not None:
            try:
                close_fluent_session(
                    fresh_session,
                    fresh_launch_report,
                    report_path=fresh_launch_report_path,
                )
            except Exception as exc:
                fresh_reload_ok = False
                result["fresh_reload_close_error"] = (
                    f"{type(exc).__name__}: {exc}"
                )
        result["fresh_reload_ok"] = fresh_reload_ok
        _write_json(checkpoint_path, result)

    with job_stage_errors(JobStage.ARTIFACT_VALIDATION):
        transcript_text = _collect_transcript_text(run_root)
        transcript_path.write_text(transcript_text, encoding="utf-8")
        quality = parse_meshing_transcript(transcript_text)
        quality["cell_zone_count"] = len(zone_inventory["cell_zone_names"])
        quality["prism_layers"] = int(profile_contract["boundary_layers"])
        tasks_up_to_date = _tasks_up_to_date(
            workflow_snapshot, required_tasks_for_profile(mesh_profile)
        )
        mesh_nonempty = mesh_path.is_file() and mesh_path.stat().st_size > 0
        solver_case_nonempty = (
            solver_case_path.is_file() and solver_case_path.stat().st_size > 0
        )
        acceptance = mesh_acceptance(
            quality,
            cell_zone_names=list(zone_inventory["cell_zone_names"]),
            face_zone_names=list(zone_inventory["face_zone_names"]),
            mesh_nonempty=mesh_nonempty,
            tasks_up_to_date=tasks_up_to_date,
            vehicle_mode=approval.vehicle_mode,
            mesh_profile=mesh_profile,
            fresh_reload_ok=fresh_reload_ok,
            solver_case_nonempty=solver_case_nonempty,
        )
        quality_report = {
            **quality,
            "mesh_contract": MESH_CONTRACT,
            "boundary_layer_arguments": boundary_layer_arguments,
            "zone_inventory": zone_inventory,
            "acceptance": acceptance,
        }
        _write_json(quality_path, quality_report)
        result.update(
            ok=acceptance["ok"],
            stage="complete" if acceptance["ok"] else "quality-gate-failed",
            acceptance=acceptance,
            artifacts={
                "mesh": str(mesh_path),
                "solver_case": str(solver_case_path),
                "quality": str(quality_path),
                "checkpoint": str(checkpoint_path),
                "transcript": str(transcript_path),
                "zone_inventory": str(zone_inventory_path),
                "launch_report": str(launch_report_path),
                "fresh_reload_zone_inventory": str(
                    fresh_zone_inventory_path
                ),
                "fresh_reload_launch_report": str(
                    fresh_launch_report_path
                ),
            },
            finished_at=datetime.now().isoformat(timespec="seconds"),
        )
        _write_json(checkpoint_path, result)
        return result


__all__ = [
    "FULL_BOUNDARY_ROLES",
    "MESH_CONTRACT",
    "mesh_acceptance",
    "mesh_profile_contract",
    "parse_meshing_transcript",
    "required_tasks_for_profile",
    "run_car_meshing",
    "validate_car_meshing_inputs",
]
