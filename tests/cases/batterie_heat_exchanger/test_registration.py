from pathlib import Path

import pytest

from fluent_automation.cases.batterie_heat_exchanger.registration import (
    register_batterie_heat_exchanger_workflows,
)
from fluent_automation.local_ansys.job_schema import AnsysJob
from fluent_automation.local_ansys.registry import WorkflowRegistry


def make_job(suffix: str) -> AnsysJob:
    return AnsysJob(
        schema_version=1,
        application="spaceclaim",
        mode="batch",
        workflow="batterie_heat_exchanger.geometry_audit",
        inputs={"source_geometry": f"geometry{suffix}"},
        output_root=Path("unused"),
        parameters={},
    )


@pytest.mark.parametrize("suffix", (".stp", ".step", ".STP", ".STEP"))
def test_register_geometry_audit_accepts_step_suffixes(suffix: str) -> None:
    registry = WorkflowRegistry()
    register_batterie_heat_exchanger_workflows(registry)

    spec = registry.resolve(make_job(suffix))

    assert spec.application == "spaceclaim"
    assert spec.mode == "batch"
    assert spec.input_fields == frozenset({"source_geometry"})
    assert spec.parameter_fields == frozenset()


def test_register_geometry_audit_rejects_non_step_geometry() -> None:
    registry = WorkflowRegistry()
    register_batterie_heat_exchanger_workflows(registry)

    with pytest.raises(ValueError, match="STEP"):
        registry.resolve(make_job(".scdoc"))


def test_register_geometry_measurement_has_exact_contract() -> None:
    registry = WorkflowRegistry()
    register_batterie_heat_exchanger_workflows(registry)
    job = AnsysJob(
        schema_version=1,
        application="spaceclaim",
        mode="batch",
        workflow="batterie_heat_exchanger.geometry_measure",
        inputs={"source_geometry": "geometry.stp"},
        output_root=Path("unused"),
        parameters={},
    )

    spec = registry.resolve(job)

    assert spec.input_fields == frozenset({"source_geometry"})
    assert spec.parameter_fields == frozenset()
