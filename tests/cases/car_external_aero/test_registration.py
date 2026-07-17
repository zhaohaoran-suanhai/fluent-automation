from __future__ import annotations

from pathlib import Path

import pytest

from fluent_automation.cases.car_external_aero.geometry.audit import (
    run_geometry_audit,
)
from fluent_automation.cases.car_external_aero.geometry.prepare import (
    run_geometry_prepare,
)
from fluent_automation.cases.car_external_aero.registration import (
    register_car_external_aero_workflows,
    run_car_mesh,
    run_car_reload,
    run_car_solver_workflow,
)
from fluent_automation.local_ansys.job_schema import AnsysJob
from fluent_automation.local_ansys.registry import WorkflowRegistry


def _job(source: str) -> AnsysJob:
    return AnsysJob(
        schema_version=1,
        application="spaceclaim",
        mode="batch",
        workflow="car_external_aero.geometry_audit",
        inputs={"source_geometry": source},
        output_root=Path("results/audit"),
        parameters={},
    )


def _prepare_job() -> AnsysJob:
    return AnsysJob(
        schema_version=1,
        application="spaceclaim",
        mode="batch",
        workflow="car_external_aero.geometry_prepare",
        inputs={
            "source_geometry": "C:/input/car.scdoc",
            "audit_manifest": "C:/input/manifest.json",
            "geometry_approval": "C:/input/approval.json",
        },
        output_root=Path("results/prepare"),
        parameters={},
    )


def _mesh_job(mesh_profile: object = "coarse_closure") -> AnsysJob:
    return AnsysJob(
        schema_version=1,
        application="fluent",
        mode="meshing",
        workflow="car_external_aero.mesh",
        inputs={
            "geometry": "C:/input/car.stl",
            "geometry_approval": "C:/input/approval.json",
        },
        output_root=Path("results/mesh"),
        parameters={"mesh_profile": mesh_profile},
    )


def _solver_job(
    first_order_iterations: object = 50,
    second_order_iterations: object = 150,
) -> AnsysJob:
    return AnsysJob(
        schema_version=1,
        application="fluent",
        mode="solver",
        workflow="car_external_aero.solve",
        inputs={
            "case": "C:/input/car-canonical.cas.h5",
            "geometry_approval": "C:/input/approval.json",
        },
        output_root=Path("results/solve"),
        parameters={
            "first_order_iterations": first_order_iterations,
            "second_order_iterations": second_order_iterations,
        },
    )


def _reload_job(expected_iterations: object = 200) -> AnsysJob:
    return AnsysJob(
        schema_version=1,
        application="fluent",
        mode="solver",
        workflow="car_external_aero.reload_audit",
        inputs={
            "case_data": "C:/input/car-000200.cas.h5",
            "geometry_approval": "C:/input/approval.json",
        },
        output_root=Path("results/reload"),
        parameters={"expected_iterations": expected_iterations},
    )


def test_register_geometry_audit_accepts_only_native_scdoc() -> None:
    registry = WorkflowRegistry()
    register_car_external_aero_workflows(registry)

    spec = registry.resolve(_job("C:/input/car.scdoc"))

    assert spec.handler is run_geometry_audit
    assert spec.application == "spaceclaim"
    assert spec.mode == "batch"
    assert spec.input_fields == frozenset({"source_geometry"})
    assert spec.parameter_fields == frozenset()


@pytest.mark.parametrize("mesh_profile", ("production", "", 800, None))
def test_mesh_rejects_unsupported_profile(mesh_profile: object) -> None:
    registry = WorkflowRegistry()
    register_car_external_aero_workflows(registry)

    with pytest.raises(ValueError, match="mesh_profile"):
        registry.resolve(_mesh_job(mesh_profile))


def test_register_solver_has_exact_contract() -> None:
    registry = WorkflowRegistry()
    register_car_external_aero_workflows(registry)

    spec = registry.resolve(_solver_job())

    assert spec.handler is run_car_solver_workflow
    assert spec.application == "fluent"
    assert spec.mode == "solver"
    assert spec.input_fields == frozenset({"case", "geometry_approval"})
    assert spec.parameter_fields == frozenset(
        {"first_order_iterations", "second_order_iterations"}
    )


def test_register_reload_has_exact_contract() -> None:
    registry = WorkflowRegistry()
    register_car_external_aero_workflows(registry)

    spec = registry.resolve(_reload_job())

    assert spec.handler is run_car_reload
    assert spec.application == "fluent"
    assert spec.mode == "solver"
    assert spec.input_fields == frozenset(
        {"case_data", "geometry_approval"}
    )
    assert spec.parameter_fields == frozenset({"expected_iterations"})


@pytest.mark.parametrize("iterations", (199, 201, 200.0, True, "200"))
def test_reload_rejects_changed_iteration_contract(iterations: object) -> None:
    registry = WorkflowRegistry()
    register_car_external_aero_workflows(registry)

    with pytest.raises(ValueError, match="expected_iterations"):
        registry.resolve(_reload_job(iterations))


@pytest.mark.parametrize(
    ("first", "second"),
    [(49, 150), (50, 149), (50.0, 150), (True, 150), (50, "150")],
)
def test_solver_rejects_changed_iteration_contract(
    first: object, second: object
) -> None:
    registry = WorkflowRegistry()
    register_car_external_aero_workflows(registry)

    with pytest.raises(ValueError, match="iterations"):
        registry.resolve(_solver_job(first, second))


@pytest.mark.parametrize("suffix", (".step", ".stp", ".msh.h5", ".SCDOC.bak"))
def test_geometry_audit_rejects_non_scdoc(suffix: str) -> None:
    registry = WorkflowRegistry()
    register_car_external_aero_workflows(registry)

    with pytest.raises(ValueError, match="source_geometry must be a .scdoc"):
        registry.resolve(_job(f"C:/input/car{suffix}"))


def test_register_geometry_prepare_has_exact_contract() -> None:
    registry = WorkflowRegistry()
    register_car_external_aero_workflows(registry)

    spec = registry.resolve(_prepare_job())

    assert spec.handler is run_geometry_prepare
    assert spec.application == "spaceclaim"
    assert spec.mode == "batch"
    assert spec.input_fields == frozenset(
        {"source_geometry", "audit_manifest", "geometry_approval"}
    )
    assert spec.parameter_fields == frozenset()


def test_register_mesh_has_exact_contract() -> None:
    registry = WorkflowRegistry()
    register_car_external_aero_workflows(registry)

    spec = registry.resolve(_mesh_job())

    assert spec.handler is run_car_mesh
    assert spec.application == "fluent"
    assert spec.mode == "meshing"
    assert spec.input_fields == frozenset({"geometry", "geometry_approval"})
    assert spec.parameter_fields == frozenset({"mesh_profile"})
