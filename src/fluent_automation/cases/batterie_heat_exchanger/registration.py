from __future__ import annotations

from pathlib import Path

from fluent_automation.cases.batterie_heat_exchanger.geometry.audit import (
    run_geometry_audit,
)
from fluent_automation.cases.batterie_heat_exchanger.geometry.fluid_domain import (
    run_fluid_domain_build,
)
from fluent_automation.cases.batterie_heat_exchanger.geometry.measurement import (
    run_geometry_measurement,
)
from fluent_automation.cases.batterie_heat_exchanger.meshing import (
    run_batterie_meshing,
)
from fluent_automation.cases.batterie_heat_exchanger.reload_audit import (
    run_batterie_reload_audit,
)
from fluent_automation.cases.batterie_heat_exchanger.solver import (
    run_batterie_isothermal_solver,
    solver_artifact_paths,
)
from fluent_automation.local_ansys.job_schema import AnsysJob
from fluent_automation.local_ansys.registry import (
    WorkflowContext,
    WorkflowRegistry,
    WorkflowResult,
    WorkflowSpec,
)


def validate_geometry_audit_job(job: AnsysJob) -> None:
    source = job.inputs["source_geometry"]
    if not isinstance(source, str) or not source.lower().endswith((".stp", ".step")):
        raise ValueError("source_geometry must be a STEP file")


def validate_fluid_domain_job(job: AnsysJob) -> None:
    validate_geometry_audit_job(job)
    for field in (
        "measurement",
        "centerline_surface_inventory",
        "geometry_approval",
    ):
        value = job.inputs[field]
        if not isinstance(value, str) or not value.lower().endswith(".json"):
            raise ValueError(f"{field} must be a JSON file")


def validate_batterie_mesh_job(job: AnsysJob) -> None:
    geometry = job.inputs["geometry"]
    if not isinstance(geometry, str) or not geometry.lower().endswith(".scdoc"):
        raise ValueError("geometry must be a .scdoc file")


def validate_batterie_solver_job(job: AnsysJob) -> None:
    mesh = job.inputs["mesh"]
    iterations = job.parameters["iterations"]
    if not isinstance(mesh, str) or not mesh.lower().endswith(".msh.h5"):
        raise ValueError("mesh must be a .msh.h5 path")
    if type(iterations) is not int or not 1 <= iterations <= 10:
        raise ValueError("iterations must be an integer from 1 through 10")


def validate_batterie_reload_job(job: AnsysJob) -> None:
    case_data = job.inputs["case_data"]
    expected_iterations = job.parameters["expected_iterations"]
    if not isinstance(case_data, str) or not case_data.lower().endswith(".cas.h5"):
        raise ValueError("case_data must be a .cas.h5 path")
    if type(expected_iterations) is not int or not 1 <= expected_iterations <= 10:
        raise ValueError("expected_iterations must be an integer from 1 through 10")


def run_batterie_mesh(context: WorkflowContext) -> WorkflowResult:
    result = run_batterie_meshing(
        Path(str(context.job.inputs["geometry"])), context.run_root
    )
    acceptance = result.get("acceptance")
    acceptance = acceptance if isinstance(acceptance, dict) else {"ok": False}
    return WorkflowResult(
        ok=bool(result.get("ok")),
        acceptance=acceptance,
        artifacts={
            "mesh": str(
                context.run_root
                / "artifacts"
                / "batterie-internal-fluid.msh.h5"
            ),
            "quality": str(
                context.run_root / "artifacts" / "mesh-quality.json"
            ),
            "checkpoint": str(
                context.run_root / "evidence" / "meshing-checkpoint.json"
            ),
            "transcript": str(
                context.run_root / "evidence" / "meshing-transcript.trn"
            ),
            "launch_report": str(
                context.run_root / "evidence" / "launch_report.json"
            ),
        },
    )


def run_batterie_solver(context: WorkflowContext) -> WorkflowResult:
    iterations = int(context.job.parameters["iterations"])
    result = run_batterie_isothermal_solver(
        Path(str(context.job.inputs["mesh"])),
        context.run_root,
        iterations,
    )
    acceptance = result.get("acceptance")
    acceptance = acceptance if isinstance(acceptance, dict) else {"ok": False}
    paths = solver_artifact_paths(context.run_root, iterations)
    return WorkflowResult(
        ok=bool(result.get("ok")),
        acceptance=acceptance,
        artifacts={
            "case": str(paths["case"]),
            "data": str(paths["data"]),
            "setup_audit": str(paths["setup_audit"]),
            "mass_flow_audit": str(paths["mass_flow_audit"]),
            "checkpoint": str(paths["checkpoint"]),
            "transcript": str(paths["transcript"]),
            "launch_report": str(paths["launch_report"]),
        },
    )


def run_batterie_reload(context: WorkflowContext) -> WorkflowResult:
    result = run_batterie_reload_audit(
        Path(str(context.job.inputs["case_data"])),
        context.run_root,
        int(context.job.parameters["expected_iterations"]),
    )
    acceptance = result.get("acceptance")
    acceptance = acceptance if isinstance(acceptance, dict) else {"ok": False}
    return WorkflowResult(
        ok=bool(result.get("ok")),
        acceptance=acceptance,
        artifacts={
            "reload_audit": str(
                context.run_root / "evidence" / "reload-audit.json"
            ),
            "launch_report": str(
                context.run_root / "evidence" / "launch_report.json"
            ),
        },
    )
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
    registry.register(
        WorkflowSpec(
            name="batterie_heat_exchanger.geometry_build_fluid",
            application="spaceclaim",
            mode="batch",
            input_fields=frozenset(
                {
                    "source_geometry",
                    "measurement",
                    "centerline_surface_inventory",
                    "geometry_approval",
                }
            ),
            parameter_fields=frozenset(),
            handler=run_fluid_domain_build,
            validator=validate_fluid_domain_job,
        )
    )
    registry.register(
        WorkflowSpec(
            name="batterie_heat_exchanger.mesh",
            application="fluent",
            mode="meshing",
            input_fields=frozenset({"geometry"}),
            parameter_fields=frozenset(),
            handler=run_batterie_mesh,
            validator=validate_batterie_mesh_job,
        )
    )
    registry.register(
        WorkflowSpec(
            name="batterie_heat_exchanger.reload_audit",
            application="fluent",
            mode="solver",
            input_fields=frozenset({"case_data"}),
            parameter_fields=frozenset({"expected_iterations"}),
            handler=run_batterie_reload,
            validator=validate_batterie_reload_job,
        )
    )
    registry.register(
        WorkflowSpec(
            name="batterie_heat_exchanger.solve",
            application="fluent",
            mode="solver",
            input_fields=frozenset({"mesh"}),
            parameter_fields=frozenset({"iterations"}),
            handler=run_batterie_solver,
            validator=validate_batterie_solver_job,
        )
    )


__all__ = ["register_batterie_heat_exchanger_workflows"]
