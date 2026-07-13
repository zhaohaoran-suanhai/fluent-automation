from __future__ import annotations

from fluent_automation.cases.batterie_heat_exchanger.geometry.audit import (
    run_geometry_audit,
)
from fluent_automation.cases.batterie_heat_exchanger.geometry.measurement import (
    run_geometry_measurement,
)
from fluent_automation.local_ansys.job_schema import AnsysJob
from fluent_automation.local_ansys.registry import (
    WorkflowRegistry,
    WorkflowSpec,
)


def validate_geometry_audit_job(job: AnsysJob) -> None:
    source = job.inputs["source_geometry"]
    if not isinstance(source, str) or not source.lower().endswith((".stp", ".step")):
        raise ValueError("source_geometry must be a STEP file")


def register_batterie_heat_exchanger_workflows(
    registry: WorkflowRegistry,
) -> None:
    registry.register(
        WorkflowSpec(
            name="batterie_heat_exchanger.geometry_audit",
            application="spaceclaim",
            mode="batch",
            input_fields=frozenset({"source_geometry"}),
            parameter_fields=frozenset(),
            handler=run_geometry_audit,
            validator=validate_geometry_audit_job,
        )
    )
    registry.register(
        WorkflowSpec(
            name="batterie_heat_exchanger.geometry_measure",
            application="spaceclaim",
            mode="batch",
            input_fields=frozenset({"source_geometry"}),
            parameter_fields=frozenset(),
            handler=run_geometry_measurement,
            validator=validate_geometry_audit_job,
        )
    )


__all__ = ["register_batterie_heat_exchanger_workflows"]
