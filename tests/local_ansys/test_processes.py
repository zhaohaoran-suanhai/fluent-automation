from pathlib import Path

from fluent_automation.local_ansys.processes import (
    ProcessRecord,
    identify_owned_processes,
    wait_and_cleanup_owned,
)


def record(
    pid: int, started: float, exe: Path, *, parent_pid: int = 1
) -> ProcessRecord:
    return ProcessRecord(
        pid=pid,
        parent_pid=parent_pid,
        name=exe.name,
        exe=exe,
        create_time=started,
    )


def test_owned_processes_exclude_existing_gui_and_outside_executables(
    tmp_path: Path,
) -> None:
    install = tmp_path / "ANSYS Inc"
    fluent = install / "v241" / "fluent.exe"
    outside = tmp_path / "other" / "fluent.exe"
    before = {10: record(10, 1.0, fluent)}
    after = {
        10: record(10, 1.0, fluent),
        20: record(20, 11.0, fluent),
        30: record(30, 12.0, outside),
        40: record(40, 9.0, fluent),
    }

    owned = identify_owned_processes(before, after, 10.0, [install])

    assert [item.pid for item in owned] == [20]


def test_cleanup_targets_only_owned_processes(tmp_path: Path) -> None:
    install = tmp_path / "ANSYS Inc"
    fluent = install / "v241" / "fluent.exe"
    owned = [record(20, 11.0, fluent)]
    events: list[tuple[str, int]] = []

    class FakeProcess:
        def __init__(self, pid: int) -> None:
            self.pid = pid

        def terminate(self) -> None:
            events.append(("terminate", self.pid))

        def kill(self) -> None:
            events.append(("kill", self.pid))

    calls = 0

    def fake_wait(processes, timeout):
        nonlocal calls
        calls += 1
        assert timeout == 1
        if calls == 1:
            return [], list(processes)
        return list(processes), []

    audit = wait_and_cleanup_owned(
        owned,
        grace_seconds=1,
        allow_cleanup=True,
        process_factory=FakeProcess,
        wait_function=fake_wait,
    )

    assert events == [("terminate", 20)]
    assert audit.owned_pids == [20]
    assert audit.terminated_pids == [20]
    assert audit.killed_pids == []
    assert audit.remaining_pids == []


def test_cleanup_disabled_reports_remaining_processes(tmp_path: Path) -> None:
    install = tmp_path / "ANSYS Inc"
    fluent = install / "v241" / "fluent.exe"
    owned = [record(20, 11.0, fluent)]

    class FakeProcess:
        def __init__(self, pid: int) -> None:
            self.pid = pid

    def fake_wait(processes, timeout):
        assert timeout == 1
        return [], list(processes)

    audit = wait_and_cleanup_owned(
        owned,
        grace_seconds=1,
        allow_cleanup=False,
        process_factory=FakeProcess,
        wait_function=fake_wait,
    )

    assert audit.terminated_pids == []
    assert audit.remaining_pids == [20]
