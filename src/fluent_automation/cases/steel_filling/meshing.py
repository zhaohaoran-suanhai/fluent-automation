from __future__ import annotations

import json
from contextlib import suppress
from datetime import datetime
from pathlib import Path

from fluent_automation.local_ansys.config import FluentConfig
from fluent_automation.local_ansys.launcher import (
    close_fluent_session,
    launch_fluent_session,
)


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )


def validate_steel_filling_geometry(geometry: Path) -> None:
    if geometry.suffix.lower() != ".scdoc":
        raise ValueError(f"expected a .scdoc file: {geometry}")
    if not geometry.is_file():
        raise FileNotFoundError(geometry)


def _task_snapshot(workflow) -> dict[str, object]:
    return {
        name: workflow.TaskObject[name].get_state()
        for name in workflow.TaskObject.get_object_names()
    }


def run_steel_filling_meshing(geometry: Path, run_root: Path) -> dict[str, object]:
    geometry = geometry.resolve()
    run_root = run_root.resolve()
    validate_steel_filling_geometry(geometry)

    checkpoint = run_root / "evidence" / "meshing_checkpoint.json"
    launch_report_path = run_root / "evidence" / "launch_report.json"
    mesh_path = run_root / "artifacts" / "steel-filling.msh.h5"
    result: dict[str, object] = {
        "ok": False,
        "stage": "launch",
        "geometry": str(geometry),
        "started_at": datetime.now().isoformat(timespec="seconds"),
    }
    _write_json(checkpoint, result)

    session = None
    launch_report = None
    try:
        session, launch_report = launch_fluent_session(
            config=FluentConfig.from_env(),
            mode="meshing",
            cwd=run_root,
            ui_mode="no_gui_or_graphics",
            start_timeout=60,
            report_path=launch_report_path,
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
                "UseBodyLabels": "Yes",
                "CadImportOptions": {
                    "ImportNamedSelections": True,
                    "ImportPartNames": True,
                },
            }
        )
        import_task.Execute()

        result["stage"] = "surface-mesh"
        _write_json(checkpoint, result)
        session.tui.objects.delete("origin-cleaned_geometry-boi1")
        surface_task = workflow.TaskObject["Generate the Surface Mesh"]
        surface_task.Arguments.set_state(
            {
                "CFDSurfaceMeshControls": {
                    "MinSize": 5.0,
                    "MaxSize": 30.0,
                    "GrowthRate": 1.2,
                    "CurvatureNormalAngle": 18.0,
                    "CellsPerGap": 3.0,
                }
            }
        )
        surface_task.Execute()
        session.tui.objects.delete("cleaned_geometry-boi1")

        result["stage"] = "describe-geometry"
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
                    "TetPolyMaxCellLength": 30.0,
                    "GrowthRate": 1.2,
                },
            }
        )
        volume_task.Execute()
        session.tui.file.write_mesh(mesh_path.as_posix())
        result.update(
            ok=True,
            stage="complete",
            volume_mesh=str(mesh_path),
            workflow_tasks=_task_snapshot(workflow),
            finished_at=datetime.now().isoformat(timespec="seconds"),
        )
        _write_json(checkpoint, result)
        return result
    finally:
        if session is not None and launch_report is not None:
            with suppress(Exception):
                close_fluent_session(
                    session,
                    launch_report,
                    report_path=launch_report_path,
                )
