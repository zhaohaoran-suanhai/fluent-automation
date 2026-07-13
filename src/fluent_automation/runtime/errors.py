from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class LaunchStage(StrEnum):
    CONFIGURATION = "configuration"
    PROCESS_START = "process_start"
    LICENSING = "licensing"
    CONNECTION = "connection"
    FILE_READ = "file_read"
    SOLVER = "solver"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class LaunchFailure:
    stage: LaunchStage
    error_type: str
    message: str


def classify_launch_exception(exc: BaseException) -> LaunchFailure:
    message = str(exc)
    lowered = message.lower()
    if isinstance(exc, FileNotFoundError):
        stage = LaunchStage.CONFIGURATION
    elif any(marker in lowered for marker in ("licens", "flexnet", "lmgrd")):
        stage = LaunchStage.LICENSING
    elif any(
        marker in lowered
        for marker in ("server info", "server-info", "grpc", "connection", "timed out")
    ):
        stage = LaunchStage.CONNECTION
    elif any(marker in lowered for marker in ("read-case", "read-mesh", "file format")):
        stage = LaunchStage.FILE_READ
    else:
        stage = LaunchStage.PROCESS_START
    return LaunchFailure(stage=stage, error_type=type(exc).__name__, message=message)


class FluentLaunchError(RuntimeError):
    def __init__(self, report) -> None:
        self.report = report
        super().__init__(
            f"Fluent launch failed at {report.failure_stage}: {report.error_message}"
        )
