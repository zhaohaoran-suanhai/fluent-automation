from __future__ import annotations

from pathlib import Path

from fluent_automation.cases.car_external_aero.geometry.audit import (
    run_geometry_audit,
)
from fluent_automation.cases.car_external_aero.geometry.prepare import (
    run_geometry_prepare,
)
from fluent_automation.cases.car_external_aero.meshing import run_car_meshing
from fluent_automation.local_ansys.job_schema import AnsysJob
from fluent_automation.local_ansys.registry import (
    WorkflowContext,
    WorkflowRegistry,
    WorkflowResult,
    WorkflowSpec,
)


def validate_geometry_audit_job(job: AnsysJob) -> None:
    source = job.inputs["source_geometry"]
    if not isinstance(source, str) or not source.lower().endswith(".scdoc"):
        raise ValueError("source_geometry must be a .scdoc file")


def validate_geometry_prepare_job(job: AnsysJob) -> None:
    source = job.inputs["source_geometry"]
    if not isinstance(source, str) or not source.lower().endswith(".scdoc"):
        raise ValueError("source_geometry must be a .scdoc file")
    for field in ("audit_manifest", "geometry_approval"):
        value = job.inputs[field]
        if not isinstance(value, str) or not value.lower().endswith(".json"):
            raise ValueError(f"{field} must be a .json file")


def validate_car_mesh_job(job: AnsysJob) -> None:
    geometry = job.inputs["geometry"]
    approval = job.inputs["geometry_approval"]
    if not isinstance(geometry, str) or not geometry.lower().endswith(".stl"):
        raise ValueError("geometry must be a .stl file")
    if not isinstance(approval, str) or not approval.lower().endswith(".json"):
        raise ValueError("geometry_approval must be a .json file")
    mesh_profile = job.parameters["mesh_profile"]
    if mesh_profile != "coarse_closure":
        raise ValueError("mesh_profile must be 'coarse_closure'")


def validate_car_solver_job(job: AnsysJob) -> None:
    case = job.inputs["case"]
    approval = job.inputs["geometry_approval"]
    if not isinstance(case, str) or not case.lower().endswith(".cas.h5"):
        raise ValueError("case must be a .cas.h5 file")
    if not isinstance(approval, str) or not approval.lower().endswith(".json"):
        raise ValueError("geometry_approval must be a .json file")
    if (
        type(job.parameters["first_order_iterations"]) is not int
        or job.parameters["first_order_iterations"] != 50
        or type(job.parameters["second_order_iterations"]) is not int
        or job.parameters["second_order_iterations"] != 150
    ):
        raise ValueError("iterations must be exactly 50 first-order and 150 second-order")


def validate_car_reload_job(job: AnsysJob) -> None:
    case_data = job.inputs["case_data"]
    approval = job.inputs["geometry_approval"]
    if not isinstance(case_data, str) or not case_data.lower().endswith(".cas.h5"):
        raise ValueError("case_data must be a .cas.h5 file")
    if not isinstance(approval, str) or not approval.lower().endswith(".json"):
        raise ValueError("geometry_approval must be a .json file")
    if (
        type(job.parameters["expected_iterations"]) is not int
        or job.parameters["expected_iterations"] != 200
    ):
        raise ValueError("expected_iterations must be exactly 200")


def run_car_mesh(context: WorkflowContext) -> WorkflowResult:
    result = run_car_meshing(
        Path(str(context.job.inputs["geometry"])),
        Path(str(context.job.inputs["geometry_approval"])),
        context.run_root,
        mesh_profile=str(context.job.parameters["mesh_profile"]),
    )
    acceptance = result.get("acceptance")
    acceptance = acceptance if isinstance(acceptance, dict) else {"ok": False}
    artifacts = result.get("artifacts")
    artifacts = artifacts if isinstance(artifacts, dict) else {}
    return WorkflowResult(
        ok=bool(result.get("ok")),
        acceptance=dict(acceptance),
        artifacts={str(key): str(value) for key, value in artifacts.items()},
    )


def run_car_solver_workflow(context: WorkflowContext) -> WorkflowResult:
    from fluent_automation.cases.car_external_aero.solver import run_car_solver

    result = run_car_solver(
        Path(str(context.job.inputs["case"])),
        Path(str(context.job.inputs["geometry_approval"])),
        context.run_root,
        first_order_iterations=int(
            context.job.parameters["first_order_iterations"]
        ),
        second_order_iterations=int(
            context.job.parameters["second_order_iterations"]
        ),
    )
    acceptance = result.get("acceptance")
    acceptance = acceptance if isinstance(acceptance, dict) else {"ok": False}
    artifacts = result.get("artifacts")
    artifacts = artifacts if isinstance(artifacts, dict) else {}
    return WorkflowResult(
        ok=bool(result.get("ok")),
        acceptance=dict(acceptance),
        artifacts={str(key): str(value) for key, value in artifacts.items()},
    )


def run_car_reload(context: WorkflowContext) -> WorkflowResult:
    from fluent_automation.cases.car_external_aero.reload_audit import (
        run_car_reload_audit,
    )

    result = run_car_reload_audit(
        Path(str(context.job.inputs["case_data"])),
        Path(str(context.job.inputs["geometry_approval"])),
        context.run_root,
        int(context.job.parameters["expected_iterations"]),
    )
    acceptance = result.get("acceptance")
    acceptance = acceptance if isinstance(acceptance, dict) else {"ok": False}
    artifacts = result.get("artifacts")
    artifacts = artifacts if isinstance(artifacts, dict) else {}
    return WorkflowResult(
        ok=bool(result.get("ok")),
        acceptance=dict(acceptance),
        artifacts={str(key): str(value) for key, value in artifacts.items()},
    )


def register_car_external_aero_workflows(registry: WorkflowRegistry) -> None:
    registry.register(
        WorkflowSpec(
            name="car_external_aero.geometry_audit",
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
            name="car_external_aero.mesh",
            application="fluent",
            mode="meshing",
            input_fields=frozenset({"geometry", "geometry_approval"}),
            parameter_fields=frozenset({"mesh_profile"}),
            handler=run_car_mesh,
            validator=validate_car_mesh_job,
        )
    )
    registry.register(
        WorkflowSpec(
            name="car_external_aero.geometry_prepare",
            application="spaceclaim",
            mode="batch",
            input_fields=frozenset(
                {"source_geometry", "audit_manifest", "geometry_approval"}
            ),
            parameter_fields=frozenset(),
            handler=run_geometry_prepare,
            validator=validate_geometry_prepare_job,
        )
    )
    registry.register(
        WorkflowSpec(
            name="car_external_aero.solve",
            application="fluent",
            mode="solver",
            input_fields=frozenset({"case", "geometry_approval"}),
            parameter_fields=frozenset(
                {"first_order_iterations", "second_order_iterations"}
            ),
            handler=run_car_solver_workflow,
            validator=validate_car_solver_job,
        )
    )
    registry.register(
        WorkflowSpec(
            name="car_external_aero.reload_audit",
            application="fluent",
            mode="solver",
            input_fields=frozenset({"case_data", "geometry_approval"}),
            parameter_fields=frozenset({"expected_iterations"}),
            handler=run_car_reload,
            validator=validate_car_reload_job,
        )
    )


__all__ = ["register_car_external_aero_workflows"]
