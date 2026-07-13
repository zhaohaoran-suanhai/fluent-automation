from __future__ import annotations

import argparse
import json
import traceback
from pathlib import Path

from fluent_automation.config import FluentConfig
from fluent_automation.runtime.launcher import close_fluent_session, launch_fluent_session


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Inspect the Fluent 2024 R1 Watertight Geometry workflow."
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    args.output.parent.mkdir(parents=True, exist_ok=True)
    result: dict[str, object] = {"ok": False, "stage": "launch"}
    session = None
    launch_report = None
    launch_report_path = args.output.with_name(f"{args.output.stem}_launch_report.json")
    try:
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
        result["stage"] = "workflow"
        workflow = session.workflow
        workflow.InitializeWorkflow(WorkflowType="Watertight Geometry")
        task_names = workflow.TaskObject.get_object_names()
        result["task_names"] = task_names
        result["tasks"] = {
            name: {
                "state": workflow.TaskObject[name].get_state(),
                "arguments": workflow.TaskObject[name].Arguments.get_state(),
            }
            for name in task_names
        }
        result["command_defaults"] = {
            name: getattr(session.meshing, workflow.TaskObject[name].CommandName())
            .create_instance()()
            for name in task_names
        }
        result["ok"] = True
        result["stage"] = "complete"
        return_code = 0
    except Exception as exc:  # inspection must persist launch/workflow failures
        result["error"] = f"{type(exc).__name__}: {exc}"
        result["traceback"] = traceback.format_exc()
        return_code = 1
    finally:
        args.output.write_text(
            json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        if session is not None:
            try:
                close_fluent_session(
                    session, launch_report, report_path=launch_report_path
                )
            except Exception as exc:
                result["exit_error"] = f"{type(exc).__name__}: {exc}"
    return return_code


if __name__ == "__main__":
    raise SystemExit(main())
