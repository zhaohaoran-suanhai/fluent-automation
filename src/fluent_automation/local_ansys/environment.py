from __future__ import annotations

import os
import secrets
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from fluent_automation.local_ansys.errors import JobStage

DirectoryProbe = Callable[[Path], None]


@dataclass(frozen=True)
class DirectoryProbeResult:
    label: str
    path: Path
    writable: bool
    error_type: str | None = None
    error_message: str | None = None


@dataclass(frozen=True)
class RuntimeProbeReport:
    directories: tuple[DirectoryProbeResult, ...]

    @property
    def ok(self) -> bool:
        return all(item.writable for item in self.directories)

    @property
    def failures(self) -> list[str]:
        return [
            f"{item.label}:{item.error_type}"
            for item in self.directories
            if not item.writable
        ]

    @property
    def failure_stage(self) -> JobStage | None:
        if self.ok:
            return None
        return JobStage.EXECUTION_ENVIRONMENT_BLOCKED


def _probe_one_directory(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    probe = path / f".ansys-runner-probe-{secrets.token_hex(8)}"
    descriptor: int | None = None
    try:
        descriptor = os.open(probe, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    finally:
        if descriptor is not None:
            os.close(descriptor)
        if probe.exists():
            probe.unlink()


def probe_runtime_directories(
    paths: Mapping[str, Path],
    *,
    probe_one: DirectoryProbe = _probe_one_directory,
) -> RuntimeProbeReport:
    results: list[DirectoryProbeResult] = []
    for label, path in paths.items():
        resolved = path.resolve()
        try:
            probe_one(resolved)
        except Exception as exc:  # noqa: BLE001 - evidence must retain OS error type
            results.append(
                DirectoryProbeResult(
                    label=label,
                    path=resolved,
                    writable=False,
                    error_type=type(exc).__name__,
                    error_message=str(exc),
                )
            )
        else:
            results.append(DirectoryProbeResult(label=label, path=resolved, writable=True))
    return RuntimeProbeReport(directories=tuple(results))
