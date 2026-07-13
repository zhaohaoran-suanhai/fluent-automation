from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from fluent_automation.config import FluentConfig
from fluent_automation.runtime.launcher import close_fluent_session, launch_fluent_session

SessionLauncher = Callable[..., tuple[Any, Any]]
SessionCloser = Callable[..., None]


def runtime_execution_descriptor(journal: Path) -> list[str]:
    return [
        "fluent_automation.runtime",
        "solver",
        "read-journal",
        str(journal),
    ]


def run_journal_in_session(
    journal: Path,
    config: FluentConfig,
    *,
    report_path: Path | None = None,
    launch_session: SessionLauncher = launch_fluent_session,
    close_session: SessionCloser = close_fluent_session,
) -> int:
    journal = journal.resolve()
    if not journal.exists():
        raise FileNotFoundError(f"Journal file was not found: {journal}")
    commands = journal.read_text(encoding="utf-8").splitlines()
    if any(line.strip().lower().startswith("/exit") for line in commands):
        raise ValueError("Runtime-managed journal must not exit the Fluent session.")

    session, report = launch_session(
        config=config,
        mode="solver",
        cwd=journal.parent,
        report_path=report_path,
    )
    try:
        session.execute_tui(f'/file/read-journal "{journal.as_posix()}"')
        return 0
    finally:
        close_session(session, report, report_path=report_path)
