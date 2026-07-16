from __future__ import annotations

import json
import os
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path

import psutil

from fluent_automation.local_ansys.environment import (
    RuntimeProbeReport,
    probe_runtime_directories,
)
from fluent_automation.local_ansys.errors import (
    FluentLaunchError,
    JobExecutionError,
    JobStage,
    LaunchStage,
)
from fluent_automation.local_ansys.job_schema import AnsysJob
from fluent_automation.local_ansys.policy import RunnerPolicy
from fluent_automation.local_ansys.processes import (
    ProcessAudit,
    capture_ansys_processes,
    identify_owned_processes,
    wait_and_cleanup_owned,
)
from fluent_automation.local_ansys.registry import WorkflowContext, WorkflowRegistry

REPO_ROOT = Path(__file__).resolve().parents[3]


def _write_json_atomic(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    temporary.replace(path)


def _lock_owner_is_active(path: Path) -> bool:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        pid = int(payload["pid"])
        create_time = float(payload["create_time"])
        process = psutil.Process(pid)
        return abs(process.create_time() - create_time) < 1.0
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        return True
    except psutil.NoSuchProcess:
        return False


@contextmanager
def runner_lock(path: Path) -> Iterator[None]:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor: int | None = None
    for _attempt in range(2):
        try:
            descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            break
        except FileExistsError:
            if _lock_owner_is_active(path):
                raise RuntimeError("another Ansys job is active") from None
            path.unlink(missing_ok=True)
    if descriptor is None:
        raise RuntimeError("another Ansys job is active")
    try:
        payload = {
            "pid": os.getpid(),
            "create_time": psutil.Process(os.getpid()).create_time(),
        }
        os.write(descriptor, json.dumps(payload).encode("utf-8"))
        os.close(descriptor)
        descriptor = None
        yield
    finally:
        if descriptor is not None:
            os.close(descriptor)
        path.unlink(missing_ok=True)


def _normalized_job(job: AnsysJob) -> dict[str, object]:
    return {
        "schema_version": job.schema_version,
        "application": job.application,
        "mode": job.mode,
        "workflow": job.workflow,
        "inputs": job.inputs,
        "output_root": str(job.output_root.resolve()),
        "parameters": job.parameters,
    }


def _validate_job_location(job_path: Path) -> Path:
    resolved = job_path.resolve()
    queue_root = (REPO_ROOT / "examples" / "results" / "jobs").resolve()
    if not resolved.is_file() or not resolved.is_relative_to(queue_root):
        raise ValueError(f"job must be under {queue_root}: {resolved}")
    return resolved


def _validate_inputs(job: AnsysJob, policy: RunnerPolicy) -> None:
    for name, value in job.inputs.items():
        if not isinstance(value, str) or not value:
            raise ValueError(f"input {name} must be a non-empty path string")
        policy.validate_input(Path(value))


def _probe_payload(report: RuntimeProbeReport) -> dict[str, object]:
    return {
        "ok": report.ok,
        "directories": [
            {**asdict(item), "path": str(item.path)} for item in report.directories
        ],
    }


def _process_payload(before: dict, after: dict, audit: ProcessAudit) -> dict[str, object]:
    return {
        "before": [record.to_dict() for record in before.values()],
        "after": [record.to_dict() for record in after.values()],
        "ownership": audit.to_dict(),
    }


def _validate_launch_report(job: AnsysJob, artifacts: dict[str, str]) -> None:
    path_value = artifacts.get("launch_report")
    if path_value is None:
        return
    path = Path(path_value)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise JobExecutionError(
            JobStage.ARTIFACT_VALIDATION,
            f"launch report is unreadable: {path}: {exc}",
        ) from exc
    required = {
        "process_started": payload.get("process_started") is True,
        "exit_confirmed": payload.get("exit_confirmed") is True,
    }
    if job.application == "fluent":
        required["connected"] = payload.get("connected") is True
    failed = sorted(name for name, ok in required.items() if not ok)
    if failed:
        raise JobExecutionError(
            JobStage.ARTIFACT_VALIDATION,
            f"launch report failed required gates: {failed}",
        )


def _failure_stage(exc: BaseException) -> JobStage:
    if isinstance(exc, JobExecutionError):
        return exc.stage
    if isinstance(exc, FluentLaunchError):
        mapping = {
            LaunchStage.LICENSING: JobStage.LICENSING_CHECKOUT,
            LaunchStage.CONNECTION: JobStage.PYFLUENT_CONNECTION,
            LaunchStage.FILE_READ: JobStage.FILE_READ,
            LaunchStage.SOLVER: JobStage.SOLVER_EXECUTION,
        }
        return mapping.get(exc.report.failure_stage, JobStage.PROCESS_START)
    return JobStage.PROCESS_START


def _failure_payload(
    *,
    workflow: str,
    stage: JobStage,
    exc: BaseException,
    runtime_directory_writable: bool = False,
) -> dict[str, object]:
    return {
        "ok": False,
        "workflow": workflow,
        "runtime_directory_writable": runtime_directory_writable,
        "execution_environment": "blocked" if not runtime_directory_writable else "host",
        "failure_stage": stage.value,
        "error_type": type(exc).__name__,
        "error_message": str(exc),
    }


def run_job(
    job_path: Path,
    policy_path: Path,
    registry: WorkflowRegistry,
) -> int:
    job_path = job_path.resolve()
    sidecar = job_path.with_suffix(".result.json")
    workflow_name = ""
    try:
        payload = json.loads(job_path.read_text(encoding="utf-8"))
        job = AnsysJob.from_mapping(payload)
        workflow_name = job.workflow
        policy = RunnerPolicy.load(policy_path.resolve())
        _validate_job_location(job_path)
        spec = registry.resolve(job)
        _validate_inputs(job, policy)
        run_root = policy.validate_new_output(job.output_root)
    except Exception as exc:  # noqa: BLE001 - report exact validation failure
        _write_json_atomic(
            sidecar,
            _failure_payload(
                workflow=workflow_name,
                stage=JobStage.JOB_VALIDATION,
                exc=exc,
            ),
        )
        return 1

    try:
        with runner_lock(policy.output_root / ".ansys-job-runner.lock"):
            appdata = Path(
                os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")
            )
            temp = Path(os.environ.get("TEMP", tempfile.gettempdir()))
            probe = probe_runtime_directories(
                {
                    "appdata_ansys": appdata / "Ansys",
                    "temp_ansys": temp / ".ansys",
                    "output_parent": run_root.parent,
                }
            )
            if not probe.ok:
                failed = next(item for item in probe.directories if not item.writable)
                exc = PermissionError(
                    f"runtime directory is not writable: {failed.label}: "
                    f"{failed.error_type}: {failed.error_message}"
                )
                failure = _failure_payload(
                    workflow=job.workflow,
                    stage=JobStage.EXECUTION_ENVIRONMENT_BLOCKED,
                    exc=exc,
                )
                failure["error_type"] = failed.error_type
                failure["runtime_probe"] = _probe_payload(probe)
                _write_json_atomic(sidecar, failure)
                return 1

            run_root.mkdir(parents=False)
            for directory in ("logs", "artifacts", "evidence"):
                (run_root / directory).mkdir()
            checkpoint = run_root / "checkpoint.json"
            _write_json_atomic(run_root / "job.json", _normalized_job(job))
            _write_json_atomic(sidecar, {"ok": None, "checkpoint": str(checkpoint.resolve())})
            _write_json_atomic(
                checkpoint,
                {
                    "ok": None,
                    "workflow": job.workflow,
                    "stage": "running",
                    "runtime_directory_writable": True,
                    "execution_environment": "host",
                    "runtime_probe": _probe_payload(probe),
                },
            )

            before = capture_ansys_processes(policy.ansys_install_roots)
            started_at = time.time()
            workflow_result = None
            workflow_error: BaseException | None = None
            try:
                workflow_result = spec.handler(
                    WorkflowContext(job=job, policy=policy, run_root=run_root)
                )
            except Exception as exc:  # noqa: BLE001 - cleanup before reporting
                workflow_error = exc
            after = capture_ansys_processes(policy.ansys_install_roots)
            owned = identify_owned_processes(
                before, after, started_at, policy.ansys_install_roots
            )
            audit = wait_and_cleanup_owned(
                owned,
                grace_seconds=policy.process_exit_grace_seconds,
                allow_cleanup=policy.allow_owned_process_cleanup,
            )
            _write_json_atomic(
                run_root / "process_audit.json",
                _process_payload(before, after, audit),
            )

            if audit.remaining_pids and workflow_error is None:
                workflow_error = JobExecutionError(
                    JobStage.PROCESS_CLEANUP,
                    f"owned Ansys processes remain: {audit.remaining_pids}",
                )
            if workflow_error is not None:
                raise workflow_error
            if workflow_result is None:
                raise JobExecutionError(
                    JobStage.ARTIFACT_VALIDATION, "workflow returned no result"
                )
            _write_json_atomic(run_root / "acceptance.json", workflow_result.acceptance)
            _validate_launch_report(job, workflow_result.artifacts)
            missing_artifacts = [
                value
                for value in workflow_result.artifacts.values()
                if not Path(value).is_file()
            ]
            if not workflow_result.ok or missing_artifacts:
                raise JobExecutionError(
                    JobStage.ARTIFACT_VALIDATION,
                    f"workflow acceptance failed; missing artifacts: {missing_artifacts}",
                )
            _write_json_atomic(
                checkpoint,
                {
                    "ok": True,
                    "workflow": job.workflow,
                    "stage": "complete",
                    "runtime_directory_writable": True,
                    "execution_environment": "host",
                    "artifacts": workflow_result.artifacts,
                },
            )
            return 0
    except Exception as exc:  # noqa: BLE001 - stable failure evidence
        stage = (
            JobStage.JOB_VALIDATION
            if isinstance(exc, RuntimeError)
            and str(exc) == "another Ansys job is active"
            else _failure_stage(exc)
        )
        failure = _failure_payload(
            workflow=job.workflow,
            stage=stage,
            exc=exc,
            runtime_directory_writable=run_root.exists(),
        )
        if run_root.exists():
            _write_json_atomic(run_root / "checkpoint.json", failure)
        else:
            _write_json_atomic(sidecar, failure)
        return 1
