from __future__ import annotations

import json
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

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

BASELINE_MESH_CONTROLS = {
    "surface_min_size_mm": 1.0,
    "surface_max_size_mm": 5.0,
    "surface_growth_rate": 1.2,
    "curvature_normal_angle_deg": 12.0,
    "cells_per_gap": 3.0,
    "volume_max_cell_length_mm": 5.0,
    "volume_growth_rate": 1.2,
}
REQUIRED_TASKS = (
    "Import Geometry",
    "Generate the Surface Mesh",
    "Describe Geometry",
    "Update Boundaries",
    "Create Regions",
    "Update Regions",
    "Generate the Volume Mesh",
)
REQUIRED_BOUNDARY_ROLES = frozenset({"inlet", "outlet", "wall"})


def _write_json(path: Path, payload: object) -> None:
    with job_stage_errors(JobStage.ARTIFACT_VALIDATION):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False, default=str),
            encoding="utf-8",
        )


def validate_batterie_geometry(geometry: Path) -> None:
    if geometry.suffix.lower() != ".scdoc":
        raise ValueError(f"expected a .scdoc file: {geometry}")
    if not geometry.is_file():
        raise FileNotFoundError(geometry)


def _last_number(pattern: str, text: str, converter):
    matches = re.findall(pattern, text, flags=re.IGNORECASE | re.MULTILINE)
    return converter(str(matches[-1]).rstrip(".")) if matches else None


def parse_meshing_transcript(text: str) -> dict[str, object]:
    minimum_orthogonal_quality = _last_number(
        r"minimum\s+Orthogonal\s+Quality\s+of\s*:\s*([0-9.eE+\-]+)",
        text,
        float,
    )
    maximum_surface_skewness = _last_number(
        r"(?:final\s+maximum\s+surface\s+skewness\s+is|"
        r"with\s+a\s+maximum\s+skewness\s+of)\s+([0-9.eE+\-]+)",
        text,
        float,
    )
    cell_count = _last_number(
        r"(?:-+\s*)?([0-9]+)\s+cells\s+were\s+created",
        text,
        int,
    )
    cell_zone_count = _last_number(
        r"Total\s+Number\s+of\s+Cell\s+Zones\s*:\s*([0-9]+)",
        text,
        int,
    )
    mesh_check_complete = bool(
        re.search(r"Mesh\s+check\s+complete|Checking\s+mesh", text, re.IGNORECASE)
    )
    return {
        "minimum_orthogonal_quality": minimum_orthogonal_quality,
        "maximum_surface_skewness": maximum_surface_skewness,
        "cell_count": cell_count,
        "cell_zone_count": cell_zone_count,
        "mesh_check_complete": mesh_check_complete,
    }


def _boundary_role(name: str) -> str | None:
    normalized = name.lower().replace("_", "-")
    for role in REQUIRED_BOUNDARY_ROLES:
        if normalized == role or normalized.endswith("-" + role):
            return role
    return None


def mesh_acceptance(
    quality: dict[str, object],
    *,
    cell_zone_names: list[str],
    face_zone_names: list[str],
    mesh_nonempty: bool,
    tasks_up_to_date: bool,
) -> dict[str, object]:
    minimum = quality.get("minimum_orthogonal_quality")
    maximum_skewness = quality.get("maximum_surface_skewness")
    cell_count = quality.get("cell_count")
    cell_zone_count = quality.get("cell_zone_count")
    roles = {
        role
        for name in face_zone_names
        if (role := _boundary_role(name)) is not None
    }
    minimum_ok = isinstance(minimum, (int, float)) and float(minimum) > 0.05
    skewness_ok = (
        isinstance(maximum_skewness, (int, float))
        and float(maximum_skewness) < 0.95
    )
    cell_count_ok = isinstance(cell_count, int) and cell_count > 0
    one_cell_zone = cell_zone_count == 1 and len(cell_zone_names) == 1
    boundary_roles_complete = roles == REQUIRED_BOUNDARY_ROLES
    mesh_check_complete = quality.get("mesh_check_complete") is True
    ok = all(
        (
            minimum_ok,
            skewness_ok,
            cell_count_ok,
            one_cell_zone,
            boundary_roles_complete,
            mesh_check_complete,
            mesh_nonempty,
            tasks_up_to_date,
        )
    )
    return {
        "ok": ok,
        "ready_for_preliminary_flow": ok,
        "ready_for_heat_transfer_accuracy": False,
        "minimum_orthogonal_quality_ok": minimum_ok,
        "maximum_surface_skewness_ok": skewness_ok,
        "cell_count_ok": cell_count_ok,
        "one_cell_zone": one_cell_zone,
        "boundary_roles_complete": boundary_roles_complete,
        "boundary_roles": sorted(roles),
        "mesh_check_complete": mesh_check_complete,
        "mesh_nonempty": mesh_nonempty,
        "tasks_up_to_date": tasks_up_to_date,
    }


def _task_snapshot(workflow) -> dict[str, object]:
    return {
        name: workflow.TaskObject[name].get_state()
        for name in workflow.TaskObject.get_object_names()
    }


def _tasks_up_to_date(snapshot: dict[str, object]) -> bool:
    return all(
        isinstance(snapshot.get(name), dict)
        and snapshot[name].get("State") == "Up-to-date"
        for name in REQUIRED_TASKS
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
    return {
        "cell_zone_names": cell_zone_names,
        "face_zone_names": face_zone_names,
        "zone_types": {**cell_zone_types, **face_zone_types},
    }


def _switch_to_solver_for_zone_audit(session):
    solver_session = session.switch_to_solver()
    solver_session.tui.mesh.check()
    return solver_session, _solver_zone_inventory(solver_session)


def _latest_transcript(run_root: Path) -> Path | None:
    candidates = sorted(
        run_root.glob("fluent-*.trn"),
        key=lambda path: path.stat().st_mtime,
    )
    return candidates[-1] if candidates else None


def run_batterie_meshing(geometry: Path, run_root: Path) -> dict[str, object]:
    geometry = geometry.resolve()
    run_root = run_root.resolve()
    validate_batterie_geometry(geometry)
    checkpoint = run_root / "evidence" / "meshing-checkpoint.json"
    launch_report_path = run_root / "evidence" / "launch_report.json"
    quality_path = run_root / "artifacts" / "mesh-quality.json"
    mesh_path = run_root / "artifacts" / "batterie-internal-fluid.msh.h5"
    transcript_path = run_root / "evidence" / "meshing-transcript.trn"
    result: dict[str, object] = {
        "ok": False,
        "stage": "launch",
        "geometry": str(geometry),
        "mesh_controls": BASELINE_MESH_CONTROLS,
        "started_at": datetime.now().isoformat(timespec="seconds"),
    }
    _write_json(checkpoint, result)

    session = None
    launch_report = None
    workflow_snapshot: dict[str, object] = {}
    cell_zone_names: list[str] = []
    face_zone_names: list[str] = []
    zone_types: dict[str, str] = {}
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
        workflow.InitializeWorkflow(WorkflowType="Watertight Geometry")

        result["stage"] = "import-geometry"
        _write_json(checkpoint, result)
        import_task = workflow.TaskObject["Import Geometry"]
        import_task.Arguments.set_state(
            {
                "FileName": geometry.as_posix(),
                "LengthUnit": "mm",
                "UseBodyLabels": "No",
                "CadImportOptions": {
                    "ImportNamedSelections": True,
                    "ImportPartNames": True,
                },
            }
        )
        import_task.Execute()

        result["stage"] = "surface-mesh"
        _write_json(checkpoint, result)
        surface_task = workflow.TaskObject["Generate the Surface Mesh"]
        surface_task.Arguments.set_state(
            {
                "CFDSurfaceMeshControls": {
                    "MinSize": BASELINE_MESH_CONTROLS[
                        "surface_min_size_mm"
                    ],
                    "MaxSize": BASELINE_MESH_CONTROLS[
                        "surface_max_size_mm"
                    ],
                    "GrowthRate": BASELINE_MESH_CONTROLS[
                        "surface_growth_rate"
                    ],
                    "CurvatureNormalAngle": BASELINE_MESH_CONTROLS[
                        "curvature_normal_angle_deg"
                    ],
                    "CellsPerGap": BASELINE_MESH_CONTROLS["cells_per_gap"],
                }
            }
        )
        surface_task.Execute()

        result["stage"] = "regions"
        _write_json(checkpoint, result)
        describe_task = workflow.TaskObject["Describe Geometry"]
        describe_task.Arguments.set_state(
            {
                "SetupType": "The geometry consists of only fluid regions with no voids",
                "CappingRequired": "No",
            }
        )
        describe_task.Execute()
        workflow.TaskObject["Update Boundaries"].Execute()
        workflow.TaskObject["Create Regions"].Execute()
        workflow.TaskObject["Update Regions"].Execute()

        result["stage"] = "volume-mesh"
        _write_json(checkpoint, result)
        volume_task = workflow.TaskObject["Generate the Volume Mesh"]
        volume_task.Arguments.set_state(
            {
                "VolumeFill": "tetrahedral",
                "MeshFluidRegions": True,
                "MeshSolidRegions": False,
                "VolumeFillControls": {
                    "TetPolyMaxCellLength": BASELINE_MESH_CONTROLS[
                        "volume_max_cell_length_mm"
                    ],
                    "GrowthRate": BASELINE_MESH_CONTROLS[
                        "volume_growth_rate"
                    ],
                },
            }
        )
        volume_task.Execute()
        session.tui.file.write_mesh(mesh_path.as_posix())
        workflow_snapshot = _task_snapshot(workflow)

        result["stage"] = "solver-zone-audit"
        _write_json(checkpoint, result)
        session, zone_inventory = _switch_to_solver_for_zone_audit(session)
        cell_zone_names = list(zone_inventory["cell_zone_names"])
        face_zone_names = list(zone_inventory["face_zone_names"])
        zone_types = dict(zone_inventory["zone_types"])
        result.update(
            stage="closing",
            cell_zone_names=cell_zone_names,
            face_zone_names=face_zone_names,
            zone_types=zone_types,
            workflow_tasks=workflow_snapshot,
        )
        _write_json(checkpoint, result)
    except JobExecutionError:
        raise
    except Exception as exc:
        raise JobExecutionError(JobStage.MESH_OR_GEOMETRY, str(exc)) from exc
    finally:
        if session is not None and launch_report is not None:
            primary_error = sys.exc_info()[1]
            try:
                close_fluent_session(
                    session,
                    launch_report,
                    report_path=launch_report_path,
                )
            except Exception:
                if primary_error is None:
                    raise

    with job_stage_errors(JobStage.ARTIFACT_VALIDATION):
        native_transcript = _latest_transcript(run_root)
        transcript_text = ""
        if native_transcript is not None and native_transcript.is_file():
            shutil.copy2(native_transcript, transcript_path)
            transcript_text = transcript_path.read_text(
                encoding="utf-8", errors="replace"
            )
        quality = parse_meshing_transcript(transcript_text)
        quality["cell_zone_count"] = len(cell_zone_names)
        tasks_up_to_date = _tasks_up_to_date(workflow_snapshot)
        mesh_nonempty = mesh_path.is_file() and mesh_path.stat().st_size > 0
        acceptance = mesh_acceptance(
            quality,
            cell_zone_names=cell_zone_names,
            face_zone_names=face_zone_names,
            mesh_nonempty=mesh_nonempty,
            tasks_up_to_date=tasks_up_to_date,
        )
        quality_report = {
            **quality,
            "cell_zone_names": cell_zone_names,
            "face_zone_names": face_zone_names,
            "zone_types": zone_types,
            "acceptance": acceptance,
        }
        _write_json(quality_path, quality_report)
        result.update(
            ok=acceptance["ok"],
            stage="complete" if acceptance["ok"] else "quality-gate-failed",
            mesh=str(mesh_path),
            transcript=str(transcript_path),
            quality_report=str(quality_path),
            acceptance=acceptance,
            finished_at=datetime.now().isoformat(timespec="seconds"),
        )
        _write_json(checkpoint, result)
        return result


__all__ = [
    "BASELINE_MESH_CONTROLS",
    "mesh_acceptance",
    "parse_meshing_transcript",
    "run_batterie_meshing",
    "validate_batterie_geometry",
]
