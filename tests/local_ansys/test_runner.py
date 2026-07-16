from __future__ import annotations

import inspect
import json
from pathlib import Path

from fluent_automation.local_ansys.environment import (
    DirectoryProbeResult,
    RuntimeProbeReport,
)
from fluent_automation.local_ansys.errors import JobExecutionError, JobStage
from fluent_automation.local_ansys.processes import ProcessAudit
from fluent_automation.local_ansys.registry import (
    WorkflowRegistry,
    WorkflowResult,
    WorkflowSpec,
)
from fluent_automation.local_ansys.runner import run_job, runner_lock


def arrange_job(tmp_path: Path) -> tuple[Path, Path, Path]:
    install = tmp_path / "ANSYS Inc"
    inputs = tmp_path / "inputs"
    results = tmp_path / "results"
    queue = tmp_path / "examples" / "results" / "jobs"
    for path in (install, inputs, results, queue):
        path.mkdir(parents=True)
    run_root = results / "doctor-run"
    job_path = queue / "doctor.json"
    job_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "application": "fluent",
                "mode": "solver",
                "workflow": "fake.solver",
                "inputs": {},
                "output_root": str(run_root),
                "parameters": {},
            }
        ),
        encoding="utf-8",
    )
    policy_path = tmp_path / "policy.json"
    policy_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "ansys_install_roots": [str(install)],
                "input_roots": [str(inputs)],
                "output_root": str(results),
                "max_concurrent_jobs": 1,
                "process_exit_grace_seconds": 1,
                "allow_owned_process_cleanup": True,
            }
        ),
        encoding="utf-8",
    )
    return job_path, policy_path, run_root


def make_registry(
    called: list[str], launch_payload: dict[str, object] | None = None
) -> WorkflowRegistry:
    def handler(context):
        called.append(context.job.workflow)
        launch = context.run_root / "evidence" / "launch_report.json"
        launch.parent.mkdir(parents=True, exist_ok=True)
        launch.write_text(
            json.dumps(
                launch_payload
                or {
                    "process_started": True,
                    "connected": True,
                    "exit_confirmed": True,
                }
            ),
            encoding="utf-8",
        )
        return WorkflowResult(
            ok=True,
            acceptance={"ok": True, "connected": True},
            artifacts={"launch_report": str(launch)},
        )

    registry = WorkflowRegistry()
    registry.register(
        WorkflowSpec(
            name="fake.solver",
            application="fluent",
            mode="solver",
            input_fields=frozenset(),
            parameter_fields=frozenset(),
            handler=handler,
        )
    )
    return registry


def writable_probe(paths):
    return RuntimeProbeReport(
        directories=tuple(
            DirectoryProbeResult(label=label, path=path, writable=True)
            for label, path in paths.items()
        )
    )


def empty_audit() -> ProcessAudit:
    return ProcessAudit([], [], [], [], [])


def test_run_job_requires_registry() -> None:
    parameter = inspect.signature(run_job).parameters["registry"]

    assert parameter.default is inspect.Parameter.empty


def test_successful_job_writes_standard_artifacts(monkeypatch, tmp_path: Path) -> None:
    job_path, policy_path, run_root = arrange_job(tmp_path)
    called: list[str] = []
    monkeypatch.setattr("fluent_automation.local_ansys.runner.REPO_ROOT", tmp_path)
    monkeypatch.setattr(
        "fluent_automation.local_ansys.runner.probe_runtime_directories",
        writable_probe,
    )
    monkeypatch.setattr(
        "fluent_automation.local_ansys.runner.capture_ansys_processes", lambda roots: {}
    )
    monkeypatch.setattr(
        "fluent_automation.local_ansys.runner.wait_and_cleanup_owned",
        lambda *args, **kwargs: empty_audit(),
    )

    code = run_job(job_path, policy_path, registry=make_registry(called))

    assert code == 0
    assert called == ["fake.solver"]
    assert (run_root / "job.json").is_file()
    assert (run_root / "checkpoint.json").is_file()
    assert (run_root / "evidence" / "launch_report.json").is_file()
    assert json.loads((run_root / "acceptance.json").read_text())["ok"] is True
    assert (run_root / "process_audit.json").is_file()
    assert (run_root / "logs").is_dir()
    assert (run_root / "artifacts").is_dir()
    assert (run_root / "evidence").is_dir()
    assert json.loads((job_path.with_suffix(".result.json")).read_text())[
        "checkpoint"
    ] == str((run_root / "checkpoint.json").resolve())


def test_job_rejects_unconfirmed_fluent_exit(monkeypatch, tmp_path: Path) -> None:
    job_path, policy_path, run_root = arrange_job(tmp_path)
    monkeypatch.setattr("fluent_automation.local_ansys.runner.REPO_ROOT", tmp_path)
    monkeypatch.setattr(
        "fluent_automation.local_ansys.runner.probe_runtime_directories",
        writable_probe,
    )
    monkeypatch.setattr(
        "fluent_automation.local_ansys.runner.capture_ansys_processes", lambda roots: {}
    )
    monkeypatch.setattr(
        "fluent_automation.local_ansys.runner.wait_and_cleanup_owned",
        lambda *args, **kwargs: empty_audit(),
    )

    code = run_job(
        job_path,
        policy_path,
        registry=make_registry(
            [],
            {
                "process_started": True,
                "connected": True,
                "exit_confirmed": False,
            },
        ),
    )

    assert code == 1
    checkpoint = json.loads((run_root / "checkpoint.json").read_text())
    assert checkpoint["failure_stage"] == "artifact_validation"
    assert "launch report" in checkpoint["error_message"]


def test_process_cleanup_does_not_overwrite_classified_workflow_error(
    monkeypatch, tmp_path: Path
) -> None:
    job_path, policy_path, run_root = arrange_job(tmp_path)
    registry = WorkflowRegistry()

    def handler(context):
        raise JobExecutionError(JobStage.FILE_READ, "case read failed")

    registry.register(
        WorkflowSpec(
            name="fake.solver",
            application="fluent",
            mode="solver",
            input_fields=frozenset(),
            parameter_fields=frozenset(),
            handler=handler,
        )
    )
    monkeypatch.setattr("fluent_automation.local_ansys.runner.REPO_ROOT", tmp_path)
    monkeypatch.setattr(
        "fluent_automation.local_ansys.runner.probe_runtime_directories",
        writable_probe,
    )
    monkeypatch.setattr(
        "fluent_automation.local_ansys.runner.capture_ansys_processes", lambda roots: {}
    )
    monkeypatch.setattr(
        "fluent_automation.local_ansys.runner.wait_and_cleanup_owned",
        lambda *args, **kwargs: ProcessAudit([], [], [], [], [42]),
    )

    code = run_job(job_path, policy_path, registry=registry)

    assert code == 1
    checkpoint = json.loads((run_root / "checkpoint.json").read_text())
    assert checkpoint["failure_stage"] == "file_read"
    assert checkpoint["error_message"] == "case read failed"
    process = json.loads((run_root / "process_audit.json").read_text())
    assert process["ownership"]["remaining_pids"] == [42]


def test_blocked_runtime_probe_does_not_call_handler(
    monkeypatch, tmp_path: Path
) -> None:
    job_path, policy_path, run_root = arrange_job(tmp_path)
    called: list[str] = []
    monkeypatch.setattr("fluent_automation.local_ansys.runner.REPO_ROOT", tmp_path)

    def blocked_probe(paths):
        return RuntimeProbeReport(
            directories=(
                DirectoryProbeResult(
                    label="appdata_ansys",
                    path=next(iter(paths.values())),
                    writable=False,
                    error_type="PermissionError",
                    error_message="denied",
                ),
            )
        )

    monkeypatch.setattr(
        "fluent_automation.local_ansys.runner.probe_runtime_directories", blocked_probe
    )

    code = run_job(job_path, policy_path, registry=make_registry(called))

    assert code != 0
    assert called == []
    assert not run_root.exists()
    sidecar = json.loads(job_path.with_suffix(".result.json").read_text())
    assert sidecar["failure_stage"] == "execution_environment_blocked"
    assert sidecar["error_type"] == "PermissionError"


def test_single_instance_lock_rejects_second_job(monkeypatch, tmp_path: Path) -> None:
    job_path, policy_path, run_root = arrange_job(tmp_path)
    lock_path = run_root.parent / ".ansys-job-runner.lock"
    monkeypatch.setattr("fluent_automation.local_ansys.runner.REPO_ROOT", tmp_path)

    with runner_lock(lock_path):
        code = run_job(job_path, policy_path, registry=make_registry([]))

    assert code != 0
    sidecar = json.loads(job_path.with_suffix(".result.json").read_text())
    assert sidecar["failure_stage"] == "job_validation"
    assert "another Ansys job is active" in sidecar["error_message"]
