from __future__ import annotations

import argparse
import json
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from fluent_automation.config import FluentConfig
from fluent_automation.runtime.launcher import close_fluent_session, launch_fluent_session


def call_command(command, **kwargs):
    try:
        return command(**kwargs)
    except TypeError:
        return command(*kwargs.values())


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a small lid-driven cavity simulation.")
    parser.add_argument("--iterations", type=int, default=25)
    parser.add_argument("--lid-speed", type=float, default=1.0)
    parser.add_argument("--processors", type=int, default=None)
    args = parser.parse_args()

    base_config = FluentConfig.from_env()
    config = replace(
        base_config,
        dimension="2ddp",
        processors=args.processors or base_config.processors,
        gui=False,
    )

    mesh = Path("examples/cases/lid_driven_cavity.msh").resolve()
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    result_dir = Path("examples/results/lid_driven_cavity") / timestamp
    result_dir.mkdir(parents=True, exist_ok=True)

    summary_path = result_dir / "summary.json"
    case_data_path = result_dir / "lid_driven_cavity.cas.h5"

    summary = {
        "ok": False,
        "timestamp": timestamp,
        "mesh": str(mesh),
        "iterations": args.iterations,
        "lid_speed": args.lid_speed,
        "case_data": str(case_data_path),
        "error": None,
    }

    launch_report_path = result_dir / "launch_report.json"
    session, launch_report = launch_fluent_session(
        config=config,
        mode="solver",
        cwd=Path.cwd(),
        extra_launch_kwargs={"start_transcript": True, "cleanup_on_exit": True},
        report_path=launch_report_path,
    )
    try:
        session.file.read_case(file_name=str(mesh))

        top_wall = session.setup.boundary_conditions.wall["top_moving_wall"]
        top_wall.momentum.set_state(
            {
                "motion_bc": "Moving Wall",
                "vmag": {"option": "value", "value": args.lid_speed},
                "wall_translation": [1, 0],
            }
        )

        session.solution.initialization.initialize()
        call_command(session.solution.run_calculation.iterate, iter_count=args.iterations)
        session.file.write_case_data(file_name=str(case_data_path))

        summary["ok"] = True
        summary["top_wall"] = top_wall()
    except Exception as exc:  # noqa: BLE001
        summary["error"] = repr(exc)
    finally:
        summary_path.write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
        close_fluent_session(session, launch_report, report_path=launch_report_path)

    print(json.dumps(summary, indent=2, default=str), flush=True)
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
