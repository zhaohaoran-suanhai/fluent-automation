from pathlib import Path

import pytest

from fluent_automation.config import FluentConfig
from fluent_automation.runtime.journal import (
    run_journal_in_session,
    runtime_execution_descriptor,
)
from fluent_automation.runtime.reports import LaunchReport


class FakeSession:
    def __init__(self, fail: bool = False):
        self.commands: list[str] = []
        self.fail = fail

    def execute_tui(self, command: str) -> None:
        self.commands.append(command)
        if self.fail:
            raise RuntimeError("journal failed")


def test_run_journal_uses_runtime_launcher_and_closes_session(tmp_path):
    journal = tmp_path / "check.jou"
    journal.write_text("/mesh/check\n", encoding="utf-8")
    session = FakeSession()
    events: list[tuple[str, object]] = []
    report = LaunchReport(mode="solver")

    def launch_session(**kwargs):
        events.append(("launch", kwargs))
        return session, report

    def close_session(active_session, active_report, **kwargs):
        events.append(("close", (active_session, active_report, kwargs)))

    result = run_journal_in_session(
        journal,
        FluentConfig(fluent_exe=Path("fluent.exe")),
        launch_session=launch_session,
        close_session=close_session,
    )

    assert result == 0
    assert events[0][0] == "launch"
    assert events[0][1]["mode"] == "solver"
    assert events[0][1]["cwd"] == tmp_path
    assert session.commands == [f'/file/read-journal "{journal.as_posix()}"']
    assert events[-1][0] == "close"


def test_run_journal_closes_session_when_journal_execution_fails(tmp_path):
    journal = tmp_path / "check.jou"
    journal.write_text("/mesh/check\n", encoding="utf-8")
    session = FakeSession(fail=True)
    closed: list[bool] = []

    def launch_session(**kwargs):
        return session, LaunchReport(mode="solver")

    def close_session(*args, **kwargs):
        closed.append(True)

    with pytest.raises(RuntimeError, match="journal failed"):
        run_journal_in_session(
            journal,
            FluentConfig(),
            launch_session=launch_session,
            close_session=close_session,
        )

    assert closed == [True]


def test_runtime_execution_descriptor_never_builds_direct_fluent_command(tmp_path):
    journal = tmp_path / "check.jou"

    descriptor = runtime_execution_descriptor(journal)

    assert descriptor == [
        "fluent_automation.runtime",
        "solver",
        "read-journal",
        str(journal),
    ]
    assert "fluent.exe" not in " ".join(descriptor).lower()


def test_run_journal_rejects_exit_command_before_launch(tmp_path):
    journal = tmp_path / "unsafe.jou"
    journal.write_text("/mesh/check\n/exit yes\n", encoding="utf-8")
    launched: list[bool] = []

    def launch_session(**kwargs):
        launched.append(True)

    with pytest.raises(ValueError, match="must not exit"):
        run_journal_in_session(
            journal,
            FluentConfig(),
            launch_session=launch_session,
        )

    assert launched == []
