from __future__ import annotations

import json
from pathlib import Path

from fluent_automation.local_ansys.config import FluentConfig
from fluent_automation.local_ansys.diagnostics.doctor import run_doctor
from fluent_automation.local_ansys.diagnostics.fluent_meshing import run_meshing_smoke
from fluent_automation.local_ansys.job_schema import AnsysJob
from fluent_automation.local_ansys.registry import (
    WorkflowContext,
    WorkflowRegistry,
    WorkflowResult,
    WorkflowSpec,
)


def _run_doctor_workflow(context: WorkflowContext, *, mode: str) -> WorkflowResult:
    level = context.job.parameters["level"]
    if level != 2:
        raise ValueError("trusted Doctor workflows require level 2")

    evidence_root = context.run_root / "evidence"
    evidence_root.mkdir(parents=True, exist_ok=True)
    doctor_path = evidence_root / "doctor.json"
    launch_path = evidence_root / "launch_report.json"
    result = run_doctor(
        config=FluentConfig.from_env(),
        mode=mode,
        level=2,
        cwd=context.run_root,
        report_path=launch_path,
    )
    doctor_path.write_text(
        json.dumps(result, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    launch = result.get("launch")
    connected = bool(isinstance(launch, dict) and launch.get("connected"))
    return WorkflowResult(
        ok=bool(result.get("ok")),
        acceptance={"ok": bool(result.get("ok")), "connected": connected},
        artifacts={"doctor": str(doctor_path), "launch_report": str(launch_path)},
    )


def run_solver_doctor(context: WorkflowContext) -> WorkflowResult:
    return _run_doctor_workflow(context, mode="solver")


def run_meshing_doctor(context: WorkflowContext) -> WorkflowResult:
    return _run_doctor_workflow(context, mode="meshing")


def run_fluent_meshing_smoke(context: WorkflowContext) -> WorkflowResult:
    output = context.run_root / "artifacts" / "meshing-roundtrip.msh.h5"
    launch_report = context.run_root / "evidence" / "launch_report.json"
    result = run_meshing_smoke(
        input_mesh=Path(str(context.job.inputs["mesh"])),
        output_mesh=output,
        report_path=launch_report,
    )
    return WorkflowResult(
        ok=bool(result.get("ok")),
        acceptance=result,
        artifacts={"mesh": str(output), "launch_report": str(launch_report)},
    )


def validate_doctor_job(job: AnsysJob) -> None:
    if type(job.parameters["level"]) is not int or job.parameters["level"] != 2:
        raise ValueError("trusted Doctor workflow requires level 2")


def validate_meshing_smoke_job(job: AnsysJob) -> None:
    mesh = job.inputs["mesh"]
    if not isinstance(mesh, str) or not mesh.lower().endswith(".msh.h5"):
        raise ValueError("mesh must be a .msh.h5 path")


def register_diagnostic_workflows(registry: WorkflowRegistry) -> None:
    registry.register(
        WorkflowSpec(
            name="doctor.solver",
            application="fluent",
            mode="solver",
            input_fields=frozenset(),
            parameter_fields=frozenset({"level"}),
            handler=run_solver_doctor,
            validator=validate_doctor_job,
        )
    )
    registry.register(
        WorkflowSpec(
            name="doctor.meshing",
            application="fluent",
            mode="meshing",
            input_fields=frozenset(),
            parameter_fields=frozenset({"level"}),
            handler=run_meshing_doctor,
            validator=validate_doctor_job,
        )
    )
    registry.register(
        WorkflowSpec(
            name="fluent_meshing.smoke",
            application="fluent",
            mode="meshing",
            input_fields=frozenset({"mesh"}),
            parameter_fields=frozenset(),
            handler=run_fluent_meshing_smoke,
            validator=validate_meshing_smoke_job,
        )
    )
