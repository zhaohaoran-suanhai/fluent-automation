from pathlib import Path

import pytest

from fluent_automation.cases.steel_filling.registration import (
    register_steel_filling_workflows,
    validate_steel_mesh_job,
)
from fluent_automation.local_ansys.job_schema import AnsysJob
from fluent_automation.local_ansys.registry import WorkflowRegistry


def test_register_steel_filling_workflows_adds_only_case_workflows() -> None:
    registry = WorkflowRegistry()

    register_steel_filling_workflows(registry)

    assert registry.names == (
        "steel_filling.mesh",
        "steel_filling.reload_audit",
        "steel_filling.solve",
    )


def test_steel_mesh_job_requires_scdoc_geometry() -> None:
    job = AnsysJob(
        schema_version=1,
        application="fluent",
        mode="meshing",
        workflow="steel_filling.mesh",
        inputs={"geometry": "cleaned_geometry.scdoc"},
        output_root=Path("run"),
        parameters={},
    )

    validate_steel_mesh_job(job)

    invalid = AnsysJob(**{**job.__dict__, "inputs": {"geometry": "assembly.stp"}})
    with pytest.raises(ValueError, match=".scdoc"):
        validate_steel_mesh_job(invalid)
