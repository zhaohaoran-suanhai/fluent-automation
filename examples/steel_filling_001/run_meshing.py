from __future__ import annotations

import argparse
import json
import traceback
from contextlib import suppress
from datetime import datetime
from pathlib import Path

from fluent_automation.config import FluentConfig
from fluent_automation.runtime.launcher import close_fluent_session, launch_fluent_session


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def task_snapshot(workflow) -> dict[str, object]:
    return {
        name: workflow.TaskObject[name].get_state()
        for name in workflow.TaskObject.get_object_names()
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run steel-filling Fluent Meshing stages.")
    parser.add_argument("--geometry", type=Path, required=True)
    parser.add_argument("--run-root", type=Path, required=True)
    parser.add_argument(
        "--stop-after", choices=("import", "surface", "volume"), default="import"
    )
    args = parser.parse_args()

    geometry = args.geometry.resolve()
    run_root = args.run_root.resolve()
    checkpoint = run_root / "evidence" / "meshing_checkpoint.json"
    result: dict[str, object] = {
        "ok": False,
        "stage": "launch",
        "geometry": str(geometry),
        "started_at": datetime.now().isoformat(timespec="seconds"),
    }
    write_json(checkpoint, result)

    session = None
    launch_report = None
    launch_report_path = run_root / "evidence" / "launch_report.json"
    try:
        if not geometry.is_file():
            raise FileNotFoundError(geometry)
        config = FluentConfig.from_env()
        session, launch_report = launch_fluent_session(
            config=config,
            mode="meshing",
            cwd=Path.cwd(),
            ui_mode="no_gui_or_graphics",
            start_timeout=60,
            report_path=launch_report_path,
        )
        result["launch_kwargs"] = launch_report.launch_kwargs

        workflow = session.workflow
        workflow.InitializeWorkflow(WorkflowType="Watertight Geometry")
        result["stage"] = "import"
        write_json(checkpoint, result)

        import_task = workflow.TaskObject["Import Geometry"]
        import_arguments = {
            "FileName": geometry.as_posix(),
            "LengthUnit": "mm",
            "UseBodyLabels": "Yes",
            "CadImportOptions": {
                "ImportNamedSelections": True,
                "ImportPartNames": True,
            },
        }
        import_task.Arguments.set_state(import_arguments)
        import_task.Execute()
        object_listing = session.tui.objects.list()
        result.update(
            ok=True,
            stage="import-complete",
            import_arguments=import_arguments,
            object_listing=str(object_listing),
            workflow_tasks=task_snapshot(workflow),
            meshing_global_settings=session.meshing.GlobalSettings.get_state(),
            finished_at=datetime.now().isoformat(timespec="seconds"),
        )
        write_json(checkpoint, result)

        if args.stop_after == "import":
            return_code = 0
        else:
            result.update(ok=False, stage="exclude-boi-from-physical-regions")
            write_json(checkpoint, result)
            session.tui.objects.delete("origin-cleaned_geometry-boi1")

            surface_arguments = {
                "CFDSurfaceMeshControls": {
                    "MinSize": 5.0,
                    "MaxSize": 30.0,
                    "GrowthRate": 1.2,
                    "CurvatureNormalAngle": 18.0,
                    "CellsPerGap": 3.0,
                }
            }
            result.update(stage="surface-mesh", surface_arguments=surface_arguments)
            write_json(checkpoint, result)
            surface_task = workflow.TaskObject["Generate the Surface Mesh"]
            surface_task.Arguments.set_state(surface_arguments)
            surface_task.Execute()
            session.tui.objects.list()
            session.tui.objects.delete("cleaned_geometry-boi1")
            session.tui.objects.list()
            surface_mesh = (
                run_root / "meshing" / "steel-filling-surface-fluid-only.msh.h5"
            )
            surface_mesh.parent.mkdir(parents=True, exist_ok=True)
            session.tui.file.write_mesh(surface_mesh.as_posix())
            result.update(
                ok=True,
                stage="surface-complete",
                surface_mesh=str(surface_mesh),
                workflow_tasks=task_snapshot(workflow),
            )
            write_json(checkpoint, result)

            if args.stop_after == "surface":
                return_code = 0
            else:
                describe_arguments = {
                    "SetupType": "The geometry consists of only fluid regions with no voids",
                    "CappingRequired": "No",
                }
                result.update(ok=False, stage="describe-geometry")
                write_json(checkpoint, result)
                describe_task = workflow.TaskObject["Describe Geometry"]
                describe_task.Arguments.set_state(describe_arguments)
                describe_task.Execute()

                workflow.TaskObject["Update Boundaries"].Execute()
                create_regions = workflow.TaskObject["Create Regions"]
                create_regions.Execute()
                workflow.TaskObject["Update Regions"].Execute()

                volume_arguments = {
                    "VolumeFill": "tetrahedral",
                    "MeshFluidRegions": True,
                    "MeshSolidRegions": False,
                    "VolumeFillControls": {
                        "TetPolyMaxCellLength": 30.0,
                        "GrowthRate": 1.2,
                    },
                }
                result.update(
                    stage="volume-mesh",
                    describe_arguments=describe_arguments,
                    volume_arguments=volume_arguments,
                )
                write_json(checkpoint, result)
                volume_task = workflow.TaskObject["Generate the Volume Mesh"]
                volume_task.Arguments.set_state(volume_arguments)
                volume_task.Execute()
                mesh_path = run_root / "meshing" / "steel-filling-new.msh.h5"
                session.tui.file.write_mesh(mesh_path.as_posix())
                result.update(
                    ok=True,
                    stage="volume-complete",
                    volume_mesh=str(mesh_path),
                    workflow_tasks=task_snapshot(workflow),
                    finished_at=datetime.now().isoformat(timespec="seconds"),
                )
                write_json(checkpoint, result)
                return_code = 0
    except Exception as exc:
        result.update(
            ok=False,
            error=f"{type(exc).__name__}: {exc}",
            traceback=traceback.format_exc(),
            finished_at=datetime.now().isoformat(timespec="seconds"),
        )
        write_json(checkpoint, result)
        return_code = 1
    finally:
        if session is not None and launch_report is not None:
            with suppress(Exception):
                close_fluent_session(
                    session, launch_report, report_path=launch_report_path
                )
    return return_code


if __name__ == "__main__":
    raise SystemExit(main())
