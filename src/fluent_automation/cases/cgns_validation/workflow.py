from __future__ import annotations

import json
from contextlib import suppress
from dataclasses import replace
from pathlib import Path

from fluent_automation.cgns import build_cgns_mesh_import_journal
from fluent_automation.local_ansys.config import FluentConfig
from fluent_automation.local_ansys.launcher import (
    close_fluent_session,
    launch_fluent_session,
)
from fluent_automation.transcript import inspect_validation_transcript


def validate_cgns_input(cgns: Path) -> None:
    if cgns.suffix.lower() != ".cgns":
        raise ValueError(f"expected a .cgns file: {cgns}")
    if not cgns.is_file():
        raise FileNotFoundError(cgns)


def run_cgns_validation(cgns: Path, run_root: Path) -> dict[str, object]:
    cgns = cgns.resolve()
    run_root = run_root.resolve()
    validate_cgns_input(cgns)

    artifacts = run_root / "artifacts"
    evidence = run_root / "evidence"
    journal = artifacts / "validate-cgns.jou"
    transcript = evidence / "validate-cgns.trn"
    result_path = evidence / "cgns-validation.json"
    launch_report_path = evidence / "launch_report.json"
    journal.write_text(
        build_cgns_mesh_import_journal(cgns, transcript),
        encoding="utf-8",
    )

    session = None
    launch_report = None
    try:
        session, launch_report = launch_fluent_session(
            config=replace(FluentConfig.from_env(), processors=1),
            mode="solver",
            cwd=run_root,
            ui_mode="no_gui_or_graphics",
            start_timeout=60,
            report_path=launch_report_path,
        )
        session.execute_tui(f'/file/read-journal "{journal.as_posix()}"')
        inspection = inspect_validation_transcript(transcript)
        payload: dict[str, object] = {
            "ok": inspection.validation_ok,
            "cgns": str(cgns),
            "journal": str(journal),
            "transcript": str(transcript),
            "mesh_check_seen": inspection.mesh_check_seen,
            "mesh_quality_seen": inspection.mesh_quality_seen,
            "failure_markers": inspection.failure_markers,
        }
        result_path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        return payload
    finally:
        if session is not None and launch_report is not None:
            with suppress(Exception):
                close_fluent_session(
                    session,
                    launch_report,
                    report_path=launch_report_path,
                )
