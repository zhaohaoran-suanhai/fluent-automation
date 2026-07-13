from pathlib import Path

import pytest

from fluent_automation.cases.cgns_validation.registration import (
    register_cgns_validation_workflows,
    validate_cgns_validation_job,
)
from fluent_automation.local_ansys.job_schema import AnsysJob
from fluent_automation.local_ansys.registry import WorkflowRegistry


def _job(input_path: str = "mesh.cgns") -> AnsysJob:
    return AnsysJob(
        schema_version=1,
        application="fluent",
        mode="solver",
        workflow="cgns_validation.validate",
        inputs={"cgns": input_path},
        output_root=Path("run"),
        parameters={},
    )


def test_register_cgns_validation_workflow() -> None:
    registry = WorkflowRegistry()

    register_cgns_validation_workflows(registry)

    assert registry.names == ("cgns_validation.validate",)


def test_cgns_validation_requires_cgns_input() -> None:
    validate_cgns_validation_job(_job())

    with pytest.raises(ValueError, match=".cgns"):
        validate_cgns_validation_job(_job("mesh.msh.h5"))
