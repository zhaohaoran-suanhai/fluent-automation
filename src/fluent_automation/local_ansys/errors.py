from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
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


class JobStage(StrEnum):
    JOB_VALIDATION = "job_validation"
    EXECUTION_ENVIRONMENT_BLOCKED = "execution_environment_blocked"
    PROCESS_START = "process_start"
    LICENSING_CHECKOUT = "licensing_checkout"
    PYFLUENT_CONNECTION = "pyfluent_connection"
    FILE_READ = "file_read"
    MESH_OR_GEOMETRY = "mesh_or_geometry"
    PHYSICS_SETUP = "physics_setup"
    SOLVER_EXECUTION = "solver_execution"
    ARTIFACT_VALIDATION = "artifact_validation"
    PROCESS_CLEANUP = "process_cleanup"


class JobExecutionError(RuntimeError):
    def __init__(self, stage: JobStage, message: str) -> None:
        self.stage = stage
        super().__init__(message)


@contextmanager
def job_stage_errors(stage: JobStage) -> Iterator[None]:
    try:
        yield
    except JobExecutionError:
        raise
    except Exception as exc:
        raise JobExecutionError(stage, str(exc)) from exc
