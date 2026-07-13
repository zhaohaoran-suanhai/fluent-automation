from __future__ import annotations

from contextlib import suppress
from pathlib import Path

from fluent_automation.local_ansys.config import FluentConfig
from fluent_automation.local_ansys.errors import JobExecutionError, JobStage
from fluent_automation.local_ansys.launcher import (
    close_fluent_session,
    launch_fluent_session,
)


def run_meshing_smoke(
    input_mesh: Path,
    output_mesh: Path,
    report_path: Path,
) -> dict[str, object]:
    input_mesh = input_mesh.resolve()
    output_mesh = output_mesh.resolve()
    report_path = report_path.resolve()
    if not input_mesh.name.lower().endswith(".msh.h5"):
        raise ValueError(f"expected a .msh.h5 input: {input_mesh}")
    if not output_mesh.name.lower().endswith(".msh.h5"):
        raise ValueError(f"expected a .msh.h5 output: {output_mesh}")
    if not input_mesh.is_file():
        raise FileNotFoundError(input_mesh)
    output_mesh.parent.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)

    session = None
    launch_report = None
    try:
        session, launch_report = launch_fluent_session(
            config=FluentConfig.from_env(),
            mode="meshing",
            cwd=output_mesh.parent,
            ui_mode="no_gui_or_graphics",
            start_timeout=60,
            report_path=report_path,
        )
        try:
            session.tui.file.read_mesh(input_mesh.as_posix())
            session.tui.mesh.check_mesh()
            session.tui.file.write_mesh(output_mesh.as_posix())
        except Exception as exc:
            raise JobExecutionError(JobStage.MESH_OR_GEOMETRY, str(exc)) from exc
        if not output_mesh.is_file() or output_mesh.stat().st_size <= 0:
            raise RuntimeError(f"Meshing did not produce a non-empty output: {output_mesh}")
        return {
            "ok": True,
            "input_mesh": str(input_mesh),
            "output_mesh": str(output_mesh),
            "output_size_bytes": output_mesh.stat().st_size,
        }
    finally:
        if session is not None and launch_report is not None:
            with suppress(Exception):
                close_fluent_session(session, launch_report, report_path=report_path)
