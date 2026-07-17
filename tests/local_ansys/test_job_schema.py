from pathlib import Path

import pytest

from fluent_automation.local_ansys.job_schema import AnsysJob, JobValidationError


def valid_payload(tmp_path: Path) -> dict[str, object]:
    return {
        "schema_version": 1,
        "application": "fluent",
        "mode": "solver",
        "workflow": "doctor.solver",
        "inputs": {},
        "output_root": str(tmp_path / "results" / "run-1"),
        "parameters": {"level": 2},
    }


def test_parse_strict_job(tmp_path: Path) -> None:
    job = AnsysJob.from_mapping(valid_payload(tmp_path))

    assert job.workflow == "doctor.solver"
    assert job.mode == "solver"
    assert job.output_root == tmp_path / "results" / "run-1"


@pytest.mark.parametrize(
    ("application", "mode"),
    [("fluent", "solver"), ("fluent", "meshing"), ("spaceclaim", "batch")],
)
def test_accept_supported_application_mode_pairs(
    tmp_path: Path, application: str, mode: str
) -> None:
    payload = valid_payload(tmp_path)
    payload["application"] = application
    payload["mode"] = mode

    job = AnsysJob.from_mapping(payload)

    assert job.application == application
    assert job.mode == mode


@pytest.mark.parametrize(
    ("application", "mode"),
    [("spaceclaim", "solver"), ("spaceclaim", "meshing"), ("fluent", "batch")],
)
def test_reject_unsupported_application_mode_pairs(
    tmp_path: Path, application: str, mode: str
) -> None:
    payload = valid_payload(tmp_path)
    payload["application"] = application
    payload["mode"] = mode

    with pytest.raises(JobValidationError, match="application/mode"):
        AnsysJob.from_mapping(payload)


@pytest.mark.parametrize("field", ["command", "shell", "exe", "python_file", "env"])
def test_reject_arbitrary_execution_fields(tmp_path: Path, field: str) -> None:
    payload = valid_payload(tmp_path)
    payload[field] = "forbidden"

    with pytest.raises(JobValidationError, match="unknown fields"):
        AnsysJob.from_mapping(payload)


def test_reject_unknown_mode(tmp_path: Path) -> None:
    payload = valid_payload(tmp_path)
    payload["mode"] = "spaceclaim"

    with pytest.raises(JobValidationError, match="mode"):
        AnsysJob.from_mapping(payload)


def test_reject_missing_or_invalid_fields(tmp_path: Path) -> None:
    missing = valid_payload(tmp_path)
    del missing["workflow"]
    with pytest.raises(JobValidationError, match="missing fields"):
        AnsysJob.from_mapping(missing)

    invalid = valid_payload(tmp_path)
    invalid["inputs"] = []
    with pytest.raises(JobValidationError, match="inputs"):
        AnsysJob.from_mapping(invalid)
