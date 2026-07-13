from __future__ import annotations

import json
from pathlib import Path

from fluent_automation.cases.steel_filling.meshing import run_steel_filling_meshing
from fluent_automation.cases.steel_filling.workflow import (
    audit_steel_filling_result,
    run_steel_filling_solver,
)
from fluent_automation.local_ansys.job_schema import AnsysJob
from fluent_automation.local_ansys.registry import (
    WorkflowContext,
    WorkflowRegistry,
    WorkflowResult,
    WorkflowSpec,
)


def run_steel_filling_mesh(context: WorkflowContext) -> WorkflowResult:
    result = run_steel_filling_meshing(
        geometry=Path(str(context.job.inputs["geometry"])),
        run_root=context.run_root,
    )
    mesh = context.run_root / "artifacts" / "steel-filling.msh.h5"
    return WorkflowResult(
        ok=bool(result.get("ok")),
        acceptance={
            "ok": bool(result.get("ok")),
            "stage": result.get("stage"),
            "volume_mesh": str(mesh),
        },
        artifacts={
            "mesh": str(mesh),
            "meshing_checkpoint": str(
                context.run_root / "evidence" / "meshing_checkpoint.json"
            ),
            "launch_report": str(context.run_root / "evidence" / "launch_report.json"),
        },
    )


def run_steel_filling_solve(context: WorkflowContext) -> WorkflowResult:
    acceptance_path = context.run_root / "evidence" / "acceptance.json"
    code = run_steel_filling_solver(
        template_case=Path(str(context.job.inputs["template_case"])),
        mesh=Path(str(context.job.inputs["mesh"])),
        run_root=context.run_root,
        iterations=int(context.job.parameters["iterations"]),
    )
    acceptance: dict[str, object] = {"ok": False}
    if acceptance_path.is_file():
        acceptance = json.loads(acceptance_path.read_text(encoding="utf-8"))
    return WorkflowResult(
        ok=code == 0 and bool(acceptance.get("ok")),
        acceptance=acceptance,
        artifacts={"acceptance": str(acceptance_path)},
    )


def run_steel_filling_reload_audit(context: WorkflowContext) -> WorkflowResult:
    output = context.run_root / "evidence" / "reload_audit.json"
    result = audit_steel_filling_result(
        case_data=Path(str(context.job.inputs["case_data"])),
        output=output,
    )
    return WorkflowResult(
        ok=bool(result.get("ok")),
        acceptance=result,
        artifacts={"reload_audit": str(output)},
    )


def validate_steel_solve_job(job: AnsysJob) -> None:
    iterations = job.parameters["iterations"]
    if type(iterations) is not int or iterations <= 0:
        raise ValueError("iterations must be a positive integer")
    template = job.inputs["template_case"]
    mesh = job.inputs["mesh"]
    if not isinstance(template, str) or not template.lower().endswith(".cas.h5"):
        raise ValueError("template_case must be a .cas.h5 path")
    if not isinstance(mesh, str) or not mesh.lower().endswith(".msh.h5"):
        raise ValueError("mesh must be a .msh.h5 path")


def validate_steel_mesh_job(job: AnsysJob) -> None:
    geometry = job.inputs["geometry"]
    if not isinstance(geometry, str) or not geometry.lower().endswith(".scdoc"):
        raise ValueError("geometry must be a .scdoc path")


def validate_steel_audit_job(job: AnsysJob) -> None:
    case_data = job.inputs["case_data"]
    if not isinstance(case_data, str) or not case_data.lower().endswith(".cas.h5"):
        raise ValueError("case_data must be a .cas.h5 path")


def register_steel_filling_workflows(registry: WorkflowRegistry) -> None:
    registry.register(
        WorkflowSpec(
            name="steel_filling.mesh",
            application="fluent",
            mode="meshing",
            input_fields=frozenset({"geometry"}),
            parameter_fields=frozenset(),
            handler=run_steel_filling_mesh,
            validator=validate_steel_mesh_job,
        )
    )
    registry.register(
        WorkflowSpec(
            name="steel_filling.solve",
            application="fluent",
            mode="solver",
            input_fields=frozenset({"template_case", "mesh"}),
            parameter_fields=frozenset({"iterations"}),
            handler=run_steel_filling_solve,
            validator=validate_steel_solve_job,
        )
    )
    registry.register(
        WorkflowSpec(
            name="steel_filling.reload_audit",
            application="fluent",
            mode="solver",
            input_fields=frozenset({"case_data"}),
            parameter_fields=frozenset(),
            handler=run_steel_filling_reload_audit,
            validator=validate_steel_audit_job,
        )
    )
