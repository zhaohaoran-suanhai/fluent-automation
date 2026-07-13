from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import psutil


@dataclass(frozen=True)
class ProcessRecord:
    pid: int
    parent_pid: int
    name: str
    exe: Path
    create_time: float

    def to_dict(self) -> dict[str, object]:
        payload = asdict(self)
        payload["exe"] = str(self.exe)
        return payload


@dataclass(frozen=True)
class ProcessAudit:
    owned_pids: list[int]
    exited_naturally_pids: list[int]
    terminated_pids: list[int]
    killed_pids: list[int]
    remaining_pids: list[int]

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def _within_roots(path: Path, roots: Sequence[Path]) -> bool:
    resolved = path.resolve()
    return any(resolved.is_relative_to(root.resolve()) for root in roots)


def capture_ansys_processes(
    install_roots: Sequence[Path],
    *,
    process_iter: Callable[..., Any] = psutil.process_iter,
) -> dict[int, ProcessRecord]:
    records: dict[int, ProcessRecord] = {}
    attributes = ["pid", "ppid", "name", "exe", "create_time"]
    for process in process_iter(attributes):
        try:
            info = process.info
            exe_value = info.get("exe")
            if not exe_value:
                continue
            exe = Path(exe_value).resolve()
            if not _within_roots(exe, install_roots):
                continue
            record = ProcessRecord(
                pid=int(info["pid"]),
                parent_pid=int(info.get("ppid") or 0),
                name=str(info.get("name") or exe.name),
                exe=exe,
                create_time=float(info["create_time"]),
            )
            records[record.pid] = record
        except (psutil.AccessDenied, psutil.NoSuchProcess, TypeError, ValueError):
            continue
    return records


def identify_owned_processes(
    before: dict[int, ProcessRecord],
    after: dict[int, ProcessRecord],
    started_at: float,
    install_roots: Sequence[Path],
) -> list[ProcessRecord]:
    return sorted(
        (
            record
            for pid, record in after.items()
            if pid not in before
            and record.create_time >= started_at
            and _within_roots(record.exe, install_roots)
        ),
        key=lambda record: record.pid,
    )


def _process_depth(record: ProcessRecord, records: dict[int, ProcessRecord]) -> int:
    depth = 0
    parent_pid = record.parent_pid
    seen = {record.pid}
    while parent_pid in records and parent_pid not in seen:
        seen.add(parent_pid)
        depth += 1
        parent_pid = records[parent_pid].parent_pid
    return depth


def wait_and_cleanup_owned(
    records: Sequence[ProcessRecord],
    *,
    grace_seconds: int,
    allow_cleanup: bool,
    process_factory: Callable[[int], Any] = psutil.Process,
    wait_function: Callable[..., tuple[list[Any], list[Any]]] = psutil.wait_procs,
) -> ProcessAudit:
    processes: list[Any] = []
    for record in records:
        try:
            processes.append(process_factory(record.pid))
        except psutil.NoSuchProcess:
            continue

    gone, alive = wait_function(processes, timeout=grace_seconds)
    exited_naturally = sorted(process.pid for process in gone)
    terminated: list[int] = []
    killed: list[int] = []
    if not allow_cleanup:
        return ProcessAudit(
            owned_pids=sorted(record.pid for record in records),
            exited_naturally_pids=exited_naturally,
            terminated_pids=[],
            killed_pids=[],
            remaining_pids=sorted(process.pid for process in alive),
        )

    by_pid = {record.pid: record for record in records}
    alive.sort(
        key=lambda process: _process_depth(by_pid[process.pid], by_pid), reverse=True
    )
    for process in alive:
        try:
            process.terminate()
            terminated.append(process.pid)
        except psutil.NoSuchProcess:
            continue

    _gone_after_terminate, alive = wait_function(alive, timeout=grace_seconds)
    for process in alive:
        try:
            process.kill()
            killed.append(process.pid)
        except psutil.NoSuchProcess:
            continue
    if alive:
        _gone_after_kill, alive = wait_function(alive, timeout=grace_seconds)

    return ProcessAudit(
        owned_pids=sorted(record.pid for record in records),
        exited_naturally_pids=exited_naturally,
        terminated_pids=sorted(terminated),
        killed_pids=sorted(killed),
        remaining_pids=sorted(process.pid for process in alive),
    )
