import json
from pathlib import Path

from fluent_automation.local_ansys.environment import probe_runtime_directories
from fluent_automation.local_ansys.errors import JobExecutionError, JobStage
from fluent_automation.local_ansys.reports import JobReport


def test_probe_reports_all_writable_directories(tmp_path: Path) -> None:
    report = probe_runtime_directories(
        {"appdata_ansys": tmp_path / "appdata", "temp_ansys": tmp_path / "temp"}
    )

    assert report.ok is True
    assert report.failures == []
    assert all(item.writable for item in report.directories)
    assert list(tmp_path.rglob(".ansys-runner-probe-*")) == []


def test_probe_classifies_denied_write(tmp_path: Path) -> None:
    def deny(_path: Path) -> None:
        raise PermissionError("denied by execution environment")

    report = probe_runtime_directories(
        {"appdata_ansys": tmp_path / "appdata"}, probe_one=deny
    )

    assert report.ok is False
    assert report.failure_stage is JobStage.EXECUTION_ENVIRONMENT_BLOCKED
    assert report.failures == ["appdata_ansys:PermissionError"]
    assert report.directories[0].error_message == "denied by execution environment"


def test_job_execution_error_carries_fixed_stage() -> None:
    error = JobExecutionError(
        JobStage.EXECUTION_ENVIRONMENT_BLOCKED, "appdata is not writable"
    )

    assert error.stage is JobStage.EXECUTION_ENVIRONMENT_BLOCKED
    assert str(error) == "appdata is not writable"


def test_job_report_serializes_without_license_values(tmp_path: Path) -> None:
    report = JobReport(
        ok=False,
        workflow="doctor.solver",
        runtime_directory_writable=False,
        execution_environment="restricted",
        failure_stage=JobStage.EXECUTION_ENVIRONMENT_BLOCKED.value,
        error_type="PermissionError",
        error_message="appdata is not writable",
    )
    output = tmp_path / "job-report.json"

    report.write(output)
    saved = json.loads(output.read_text(encoding="utf-8"))

    assert saved["failure_stage"] == "execution_environment_blocked"
    assert "license_server" not in saved
    assert "license_file" not in saved
