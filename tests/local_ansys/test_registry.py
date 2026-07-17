import json
from pathlib import Path

import pytest

from fluent_automation.local_ansys.job_schema import AnsysJob
from fluent_automation.local_ansys.policy import RunnerPolicy
from fluent_automation.local_ansys.registry import (
    WorkflowContext,
    WorkflowRegistry,
    WorkflowResult,
    WorkflowSpec,
)
from fluent_automation.workflow_catalog import build_workflow_registry


def make_job(tmp_path: Path, *, mode: str = "solver") -> AnsysJob:
    return AnsysJob(
        schema_version=1,
        application="fluent",
        mode=mode,
        workflow="doctor.solver",
        inputs={},
        output_root=tmp_path / "run",
        parameters={"level": 2},
    )


def make_policy(tmp_path: Path) -> RunnerPolicy:
    install = tmp_path / "ANSYS Inc"
    inputs = tmp_path / "inputs"
    results = tmp_path / "results"
    for path in (install, inputs, results):
        path.mkdir()
    return RunnerPolicy(
        ansys_install_roots=(install,),
        input_roots=(inputs,),
        output_root=results,
        max_concurrent_jobs=1,
        process_exit_grace_seconds=15,
        allow_owned_process_cleanup=True,
    )


def test_registry_rejects_duplicate_and_mode_mismatch(tmp_path: Path) -> None:
    registry = WorkflowRegistry()
    spec = WorkflowSpec(
        name="doctor.solver",
        application="fluent",
        mode="solver",
        input_fields=frozenset(),
        parameter_fields=frozenset({"level"}),
        handler=lambda context: WorkflowResult(ok=True),
    )
    registry.register(spec)

    with pytest.raises(ValueError, match="already registered"):
        registry.register(spec)
    with pytest.raises(ValueError, match="mode mismatch"):
        registry.resolve(make_job(tmp_path, mode="meshing"))


def test_registry_rejects_missing_or_extra_keys(tmp_path: Path) -> None:
    registry = WorkflowRegistry()
    registry.register(
        WorkflowSpec(
            name="doctor.solver",
            application="fluent",
            mode="solver",
            input_fields=frozenset(),
            parameter_fields=frozenset({"level"}),
            handler=lambda context: WorkflowResult(ok=True),
        )
    )
    missing = make_job(tmp_path)
    missing = AnsysJob(**{**missing.__dict__, "parameters": {}})
    extra = make_job(tmp_path)
    extra = AnsysJob(**{**extra.__dict__, "inputs": {"mesh": "file"}})

    with pytest.raises(ValueError, match="parameter fields"):
        registry.resolve(missing)
    with pytest.raises(ValueError, match="input fields"):
        registry.resolve(extra)


def test_catalog_contains_trusted_workflows() -> None:
    registry = build_workflow_registry()

    assert registry.names == (
        "batterie_heat_exchanger.geometry_audit",
        "batterie_heat_exchanger.geometry_build_fluid",
        "batterie_heat_exchanger.geometry_measure",
        "batterie_heat_exchanger.mesh",
        "batterie_heat_exchanger.reload_audit",
        "batterie_heat_exchanger.solve",
        "car_external_aero.geometry_audit",
        "car_external_aero.geometry_prepare",
        "car_external_aero.mesh",
        "car_external_aero.reload_audit",
        "car_external_aero.solve",
        "cgns_validation.validate",
        "doctor.meshing",
        "doctor.solver",
        "doctor.spaceclaim",
        "doctor.spaceclaim.geometry_ops",
        "doctor.spaceclaim.preprocess",
        "doctor.spaceclaim.sweep",
        "fluent_meshing.smoke",
        "steel_filling.mesh",
        "steel_filling.reload_audit",
        "steel_filling.solve",
    )


def test_solver_doctor_adapter_writes_evidence(monkeypatch, tmp_path: Path) -> None:
    captured = {}

    def fake_doctor(**kwargs):
        captured.update(kwargs)
        return {"ok": True, "level": 2, "launch": {"connected": True}}

    monkeypatch.setattr(
        "fluent_automation.local_ansys.diagnostics.registration.run_doctor",
        fake_doctor,
    )
    registry = build_workflow_registry()
    job = make_job(tmp_path)
    run_root = tmp_path / "run"
    context = WorkflowContext(job=job, policy=make_policy(tmp_path), run_root=run_root)

    result = registry.resolve(job).handler(context)

    assert result.ok is True
    assert result.acceptance == {"ok": True, "connected": True}
    assert captured["mode"] == "solver"
    assert captured["level"] == 2
    assert captured["cwd"] == run_root
    doctor_report = run_root / "evidence" / "doctor.json"
    assert json.loads(doctor_report.read_text(encoding="utf-8"))["ok"] is True


def test_reload_audit_adapter_returns_workflow_result(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(
        "fluent_automation.cases.steel_filling.registration.audit_steel_filling_result",
        lambda **kwargs: {"ok": True, "inlet_liquid_volume_fraction": 1.0},
    )
    registry = build_workflow_registry()
    job = AnsysJob(
        schema_version=1,
        application="fluent",
        mode="solver",
        workflow="steel_filling.reload_audit",
        inputs={"case_data": str(tmp_path / "result.cas.h5")},
        output_root=tmp_path / "run",
        parameters={},
    )
    context = WorkflowContext(
        job=job,
        policy=make_policy(tmp_path),
        run_root=tmp_path / "run",
    )

    result = registry.resolve(job).handler(context)

    assert result.ok is True
    assert result.acceptance["inlet_liquid_volume_fraction"] == 1.0


def test_builtin_registry_rejects_invalid_parameter_types(tmp_path: Path) -> None:
    registry = build_workflow_registry()
    invalid_iterations = AnsysJob(
        schema_version=1,
        application="fluent",
        mode="solver",
        workflow="steel_filling.solve",
        inputs={
            "template_case": "template.cas.h5",
            "mesh": "mesh.msh.h5",
        },
        output_root=tmp_path / "run",
        parameters={"iterations": "20"},
    )
    invalid_doctor = AnsysJob(
        schema_version=1,
        application="fluent",
        mode="solver",
        workflow="doctor.solver",
        inputs={},
        output_root=tmp_path / "doctor",
        parameters={"level": 1},
    )

    with pytest.raises(ValueError, match="positive integer"):
        registry.resolve(invalid_iterations)
    with pytest.raises(ValueError, match="level 2"):
        registry.resolve(invalid_doctor)
