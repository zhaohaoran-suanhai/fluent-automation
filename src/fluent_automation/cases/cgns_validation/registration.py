from __future__ import annotations

from pathlib import Path

from fluent_automation.cases.cgns_validation.workflow import run_cgns_validation
from fluent_automation.local_ansys.job_schema import AnsysJob
from fluent_automation.local_ansys.registry import (
    WorkflowContext,
    WorkflowRegistry,
    WorkflowResult,
    WorkflowSpec,
)


def run_registered_cgns_validation(context: WorkflowContext) -> WorkflowResult:
    result = run_cgns_validation(
        cgns=Path(str(context.job.inputs["cgns"])),
        run_root=context.run_root,
    )
    return WorkflowResult(
        ok=bool(result.get("ok")),
        acceptance=result,
        artifacts={
            "validation": str(context.run_root / "evidence" / "cgns-validation.json"),
            "journal": str(context.run_root / "artifacts" / "validate-cgns.jou"),
            "transcript": str(context.run_root / "evidence" / "validate-cgns.trn"),
            "launch_report": str(context.run_root / "evidence" / "launch_report.json"),
        },
    )


def validate_cgns_validation_job(job: AnsysJob) -> None:
    cgns = job.inputs["cgns"]
    if not isinstance(cgns, str) or not cgns.lower().endswith(".cgns"):
        raise ValueError("cgns must be a .cgns path")


def register_cgns_validation_workflows(registry: WorkflowRegistry) -> None:
    registry.register(
        WorkflowSpec(
            name="cgns_validation.validate",
            application="fluent",
            mode="solver",
            input_fields=frozenset({"cgns"}),
            parameter_fields=frozenset(),
            handler=run_registered_cgns_validation,
            validator=validate_cgns_validation_job,
        )
    )
