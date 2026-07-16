import pytest

from fluent_automation.local_ansys.errors import (
    JobExecutionError,
    JobStage,
    LaunchStage,
    classify_launch_exception,
    job_stage_errors,
)


def test_classify_missing_executable_as_configuration() -> None:
    failure = classify_launch_exception(FileNotFoundError("fluent.exe"))

    assert failure.stage is LaunchStage.CONFIGURATION
    assert failure.error_type == "FileNotFoundError"


def test_classify_explicit_license_error_before_connection() -> None:
    failure = classify_launch_exception(
        RuntimeError("Cannot initialize ANSYS Licensing context")
    )

    assert failure.stage is LaunchStage.LICENSING


def test_classify_server_info_timeout_as_connection() -> None:
    failure = classify_launch_exception(
        RuntimeError("Timed out waiting for Fluent server info file")
    )

    assert failure.stage is LaunchStage.CONNECTION


def test_job_stage_errors_classifies_untyped_error_and_preserves_typed_error() -> None:
    with (
        pytest.raises(JobExecutionError) as untyped,
        job_stage_errors(JobStage.ARTIFACT_VALIDATION),
    ):
        raise OSError("write failed")

    typed_error = JobExecutionError(JobStage.FILE_READ, "read failed")
    with (
        pytest.raises(JobExecutionError) as typed,
        job_stage_errors(JobStage.ARTIFACT_VALIDATION),
    ):
        raise typed_error

    assert untyped.value.stage == JobStage.ARTIFACT_VALIDATION
    assert typed.value is typed_error
