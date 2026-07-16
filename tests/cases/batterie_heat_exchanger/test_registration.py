from pathlib import Path
from types import SimpleNamespace

import pytest

import fluent_automation.cases.batterie_heat_exchanger.registration as registration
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


def test_register_geometry_build_fluid_has_exact_contract() -> None:
    registry = WorkflowRegistry()
    register_batterie_heat_exchanger_workflows(registry)
    job = AnsysJob(
        schema_version=1,
        application="spaceclaim",
        mode="batch",
        workflow="batterie_heat_exchanger.geometry_build_fluid",
        inputs={
            "source_geometry": "geometry.stp",
            "measurement": "coil_measurement.json",
            "centerline_surface_inventory": "centerline_surface_inventory.json",
            "geometry_approval": "approved_geometry.json",
        },
        output_root=Path("unused"),
        parameters={},
    )

    spec = registry.resolve(job)

    assert spec.input_fields == frozenset(
        {
            "source_geometry",
            "measurement",
            "centerline_surface_inventory",
            "geometry_approval",
        }
    )
    assert spec.parameter_fields == frozenset()


def test_register_batterie_mesh_has_exact_contract() -> None:
    registry = WorkflowRegistry()
    register_batterie_heat_exchanger_workflows(registry)
    job = AnsysJob(
        schema_version=1,
        application="fluent",
        mode="meshing",
        workflow="batterie_heat_exchanger.mesh",
        inputs={"geometry": "fluid-domain.scdoc"},
        output_root=Path("unused"),
        parameters={},
    )

    spec = registry.resolve(job)

    assert spec.application == "fluent"
    assert spec.mode == "meshing"
    assert spec.input_fields == frozenset({"geometry"})
    assert spec.parameter_fields == frozenset()


def test_batterie_mesh_handler_preserves_existing_workflow_result(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        registration,
        "run_batterie_meshing",
        lambda geometry, run_root: {
            "ok": True,
            "acceptance": {"ok": True, "ready_for_preliminary_flow": True},
        },
    )
    registry = WorkflowRegistry()
    register_batterie_heat_exchanger_workflows(registry)
    job = AnsysJob(
        schema_version=1,
        application="fluent",
        mode="meshing",
        workflow="batterie_heat_exchanger.mesh",
        inputs={"geometry": "fluid-domain.scdoc"},
        output_root=tmp_path,
        parameters={},
    )

    result = registry.resolve(job).handler(
        SimpleNamespace(job=job, run_root=tmp_path)
    )

    assert result.ok is True
    assert result.acceptance["ready_for_preliminary_flow"] is True
    assert Path(result.artifacts["mesh"]) == (
        tmp_path / "artifacts" / "batterie-internal-fluid.msh.h5"
    )


def make_solver_job(*, mesh: object = "tube.msh.h5", iterations: object = 5) -> AnsysJob:
    return AnsysJob(
        schema_version=1,
        application="fluent",
        mode="solver",
        workflow="batterie_heat_exchanger.solve",
        inputs={"mesh": mesh},
        output_root=Path("unused"),
        parameters={"iterations": iterations},
    )


def test_register_batterie_solver_has_exact_contract() -> None:
    registry = WorkflowRegistry()
    register_batterie_heat_exchanger_workflows(registry)

    spec = registry.resolve(make_solver_job())

    assert spec.application == "fluent"
    assert spec.mode == "solver"
    assert spec.input_fields == frozenset({"mesh"})
    assert spec.parameter_fields == frozenset({"iterations"})


@pytest.mark.parametrize("mesh", ["tube.cas.h5", "tube.msh", 123])
def test_register_batterie_solver_rejects_invalid_mesh(mesh: object) -> None:
    registry = WorkflowRegistry()
    register_batterie_heat_exchanger_workflows(registry)

    with pytest.raises(ValueError, match=r"\.msh\.h5"):
        registry.resolve(make_solver_job(mesh=mesh))


@pytest.mark.parametrize("iterations", [0, 11, True, 1.5, "5"])
def test_register_batterie_solver_rejects_invalid_iterations(
    iterations: object,
) -> None:
    registry = WorkflowRegistry()
    register_batterie_heat_exchanger_workflows(registry)

    with pytest.raises(ValueError, match="1 through 10"):
        registry.resolve(make_solver_job(iterations=iterations))


def test_batterie_solver_handler_returns_iteration_specific_artifacts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        registration,
        "run_batterie_isothermal_solver",
        lambda mesh, run_root, iterations: {
            "ok": True,
            "acceptance": {"ok": True, "ready_for_solver_smoke": True},
        },
    )
    registry = WorkflowRegistry()
    register_batterie_heat_exchanger_workflows(registry)
    job = make_solver_job(iterations=7)
    context = SimpleNamespace(job=job, run_root=tmp_path)

    result = registry.resolve(job).handler(context)

    assert result.ok is True
    assert Path(result.artifacts["case"]) == (
        tmp_path / "solver" / "batterie-isothermal-step-00007.cas.h5"
    )
    assert Path(result.artifacts["data"]) == (
        tmp_path / "solver" / "batterie-isothermal-step-00007.dat.h5"
    )
    assert Path(result.artifacts["setup_audit"]) == (
        tmp_path / "evidence" / "setup-audit.json"
    )
    assert Path(result.artifacts["launch_report"]) == (
        tmp_path / "evidence" / "launch_report.json"
    )


def make_reload_job(
    *, case_data: object = "result.cas.h5", expected_iterations: object = 5
) -> AnsysJob:
    return AnsysJob(
        schema_version=1,
        application="fluent",
        mode="solver",
        workflow="batterie_heat_exchanger.reload_audit",
        inputs={"case_data": case_data},
        output_root=Path("unused"),
        parameters={"expected_iterations": expected_iterations},
    )


def test_register_batterie_reload_audit_has_exact_contract() -> None:
    registry = WorkflowRegistry()
    register_batterie_heat_exchanger_workflows(registry)

    spec = registry.resolve(make_reload_job())

    assert spec.application == "fluent"
    assert spec.mode == "solver"
    assert spec.input_fields == frozenset({"case_data"})
    assert spec.parameter_fields == frozenset({"expected_iterations"})


@pytest.mark.parametrize("case_data", ["result.dat.h5", "result.cas", 123])
def test_register_batterie_reload_rejects_invalid_case(case_data: object) -> None:
    registry = WorkflowRegistry()
    register_batterie_heat_exchanger_workflows(registry)

    with pytest.raises(ValueError, match=r"\.cas\.h5"):
        registry.resolve(make_reload_job(case_data=case_data))


def test_batterie_reload_handler_returns_audit_artifacts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        registration,
        "run_batterie_reload_audit",
        lambda case_data, run_root, expected_iterations: {
            "ok": True,
            "acceptance": {"ok": True, "ready_for_reload": True},
        },
    )
    registry = WorkflowRegistry()
    register_batterie_heat_exchanger_workflows(registry)
    job = make_reload_job(expected_iterations=5)

    result = registry.resolve(job).handler(
        SimpleNamespace(job=job, run_root=tmp_path)
    )

    assert result.ok is True
    assert result.acceptance["ready_for_reload"] is True
    assert Path(result.artifacts["reload_audit"]) == (
        tmp_path / "evidence" / "reload-audit.json"
    )
    assert Path(result.artifacts["launch_report"]) == (
        tmp_path / "evidence" / "launch_report.json"
    )
