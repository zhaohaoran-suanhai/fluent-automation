import json
from pathlib import Path

from fluent_automation.local_ansys.job_schema import AnsysJob
from fluent_automation.local_ansys.policy import RunnerPolicy
from fluent_automation.local_ansys.registry import WorkflowContext, WorkflowRegistry
from fluent_automation.local_ansys.spaceclaim.diagnostics import (
    GEOMETRY_OPS_DOCTOR_SCRIPT,
    PREPROCESS_CHECKS,
    PREPROCESS_DOCTOR_SCRIPT,
    SWEEP_CHECKS,
    SWEEP_DOCTOR_SCRIPT,
    register_spaceclaim_workflows,
    run_spaceclaim_doctor,
    run_spaceclaim_geometry_ops_doctor,
    run_spaceclaim_preprocess_doctor,
    run_spaceclaim_sweep_doctor,
)
from fluent_automation.local_ansys.spaceclaim.reports import SpaceClaimLaunchReport


def make_context(
    tmp_path: Path, workflow: str = "doctor.spaceclaim"
) -> WorkflowContext:
    install_root = tmp_path / "ANSYS Inc"
    install_root.mkdir()
    input_root = tmp_path / "inputs"
    input_root.mkdir()
    output_root = tmp_path / "results"
    output_root.mkdir()
    run_root = output_root / "doctor"
    for directory in (run_root, run_root / "logs", run_root / "artifacts", run_root / "evidence"):
        directory.mkdir()
    job = AnsysJob(
        schema_version=1,
        application="spaceclaim",
        mode="batch",
        workflow=workflow,
        inputs={},
        output_root=run_root,
        parameters={},
    )
    policy = RunnerPolicy(
        ansys_install_roots=(install_root,),
        input_roots=(input_root,),
        output_root=output_root,
        max_concurrent_jobs=1,
        process_exit_grace_seconds=1,
        allow_owned_process_cleanup=True,
    )
    return WorkflowContext(job=job, policy=policy, run_root=run_root)


def test_register_spaceclaim_doctor_has_exact_contract() -> None:
    registry = WorkflowRegistry()

    register_spaceclaim_workflows(registry)

    job = AnsysJob(
        schema_version=1,
        application="spaceclaim",
        mode="batch",
        workflow="doctor.spaceclaim",
        inputs={},
        output_root=Path("unused"),
        parameters={},
    )
    spec = registry.resolve(job)
    assert spec.name == "doctor.spaceclaim"
    assert spec.input_fields == frozenset()
    assert spec.parameter_fields == frozenset()


def test_register_geometry_ops_doctor_has_exact_contract() -> None:
    registry = WorkflowRegistry()

    register_spaceclaim_workflows(registry)

    job = AnsysJob(
        schema_version=1,
        application="spaceclaim",
        mode="batch",
        workflow="doctor.spaceclaim.geometry_ops",
        inputs={},
        output_root=Path("unused"),
        parameters={},
    )
    spec = registry.resolve(job)
    assert spec.name == "doctor.spaceclaim.geometry_ops"
    assert spec.input_fields == frozenset()
    assert spec.parameter_fields == frozenset()


def test_register_preprocess_doctor_has_exact_contract() -> None:
    registry = WorkflowRegistry()

    register_spaceclaim_workflows(registry)

    job = AnsysJob(
        schema_version=1,
        application="spaceclaim",
        mode="batch",
        workflow="doctor.spaceclaim.preprocess",
        inputs={},
        output_root=Path("unused"),
        parameters={},
    )
    spec = registry.resolve(job)
    assert spec.name == "doctor.spaceclaim.preprocess"
    assert spec.application == "spaceclaim"
    assert spec.mode == "batch"
    assert spec.input_fields == frozenset()
    assert spec.parameter_fields == frozenset()


def test_register_sweep_doctor_has_exact_contract() -> None:
    registry = WorkflowRegistry()

    register_spaceclaim_workflows(registry)

    job = AnsysJob(
        schema_version=1,
        application="spaceclaim",
        mode="batch",
        workflow="doctor.spaceclaim.sweep",
        inputs={},
        output_root=Path("unused"),
        parameters={},
    )
    spec = registry.resolve(job)
    assert spec.name == "doctor.spaceclaim.sweep"
    assert spec.application == "spaceclaim"
    assert spec.mode == "batch"
    assert spec.input_fields == frozenset()
    assert spec.parameter_fields == frozenset()


def test_doctor_script_reports_numeric_application_version() -> None:
    source = (
        Path("src/fluent_automation/local_ansys/spaceclaim/scripts/doctor.py")
        .read_text(encoding="utf-8")
    )

    assert "MajorReleaseNumber" in source
    assert "MinorReleaseNumber" in source
    assert "ServicePack" in source


def test_geometry_ops_doctor_script_has_fixed_v241_contract() -> None:
    source = GEOMETRY_OPS_DOCTOR_SCRIPT.read_text(encoding="utf-8")

    assert source.startswith("# Python Script, API Version = V241")
    assert "from SpaceClaim.Api.V241.Geometry import Point" in source
    assert 'getattr(value, "Master", value)' in source
    assert '"errors": {}' in source
    assert "def run_check(" in source
    assert "ExtrudeType.Cut" not in source
    assert '"doctor_body"' in source
    assert '"doctor_fluid"' in source
    assert (
        'NamedSelection.Create(body_selection, Selection.Empty(), "doctor_body")'
        in source
    )
    assert 'NamedSelection.Rename("doctor_body", "doctor_fluid")' in source
    assert "geometry.Radius * 2.0" in source
    assert "planar_faces[0]" in source
    assert "planar_faces[1]" in source
    assert "Point.Create(0.050, 0, 0)" in source
    assert "Point.Create(0.050, 0, 0.011)" in source
    assert "close(expected, 0.022" in source
    assert "close(distance, 0.050" in source
    assert "reloaded.MainPart.Groups" in source
    assert "reloaded.Groups" not in source
    for required in (
        "CylinderBody.Create",
        "MeasureHelper.CircleDiameter",
        "MeasureHelper.CylinderDiameter",
        "MeasureHelper.MinDistanceBetweenObjects",
        "Selection.Create",
        "NamedSelection.Create",
        "NamedSelection.Rename",
        "SaveAsSnapshot",
        "Document.Open",
    ):
        assert required in source
    for forbidden in (
        "Batterie",
        ".stp",
        "CheckLicense",
        "ANSYSLMD",
        "subprocess",
        "os.system",
        "exec(",
        "eval(",
    ):
        assert forbidden not in source


def test_geometry_ops_doctor_records_each_failed_capability_independently() -> None:
    source = GEOMETRY_OPS_DOCTOR_SCRIPT.read_text(encoding="utf-8")

    for check_name in (
        "create_body",
        "measure_circle",
        "measure_cylinder",
        "measure_distance",
        "selection",
        "named_selection",
        "save_snapshot",
        "reload_snapshot",
    ):
        assert f'run_check("{check_name}"' in source
    assert "write_json(request[\"result_path\"], result)" in source
    assert "raise" not in source


def test_preprocess_doctor_script_has_fixed_v241_contract() -> None:
    source = PREPROCESS_DOCTOR_SCRIPT.read_text(encoding="utf-8")

    assert source.startswith("# Python Script, API Version = V241")
    for required in (
        "CylinderBody.Create",
        "ExtrudeType.Add",
        "ExtrudeType.Cut",
        "MeasureHelper.CircleDiameter",
        "MeasureHelper.CylinderDiameter",
        "StitchFaces",
        "FindProblemAreas",
        "Fill.Execute",
        "VolumeExtract.Create",
        "CreatedVolumes",
        "NamedSelection.Create",
        "SaveAsSnapshot",
        "Document.Open",
        "ContainsPoint",
        '"wall_point_inside": wall_point_inside',
        '"bore_point_inside": bore_point_inside',
        '"exterior_point_inside": exterior_point_inside',
    ):
        assert required in source
    for forbidden in (
        "Batterie",
        ".stp",
        "CheckLicense",
        "ANSYSLMD",
        "subprocess",
        "os.system",
        "exec(",
        "eval(",
        "f\"",
        "f'",
    ):
        assert forbidden not in source


def test_preprocess_doctor_records_each_capability_independently() -> None:
    source = PREPROCESS_DOCTOR_SCRIPT.read_text(encoding="utf-8")

    for check_name in PREPROCESS_CHECKS:
        assert f'run_check("{check_name}"' in source
    assert 'write_json(request["result_path"], result)' in source
    assert (
        "return len(bodies) == 2 and names == expected_names and repeated"
        in source
    )
    assert "PartExtensions.GetAllBodies(reloaded.MainPart)" in source
    assert "def close_volume(" in source
    assert '"positive_volumes_internal"' in source
    assert '"volume_repeatable"' in source
    assert "raise" not in source


def test_sweep_doctor_script_has_fixed_v241_contract() -> None:
    source = SWEEP_DOCTOR_SCRIPT.read_text(encoding="utf-8")

    assert source.startswith("# Python Script, API Version = V241")
    for required in (
        "SketchCircle.Create",
        "CurveSegment.Create",
        "CurveSegment.CreateArc",
        "DesignCurve.Create",
        "Sweep.Execute",
        "SweepNormalTrajectory",
        "NamedSelection.Create",
        "SaveAsSnapshot",
        "Document.Open",
        "ContainsPoint",
        '"expected_volume_mm3"',
        '"measured_volume_mm3"',
    ):
        assert required in source
    for check_name in SWEEP_CHECKS:
        assert f'run_check("{check_name}"' in source
    for forbidden in (
        "Batterie",
        ".stp",
        "CheckLicense",
        "ANSYSLMD",
        "subprocess",
        "os.system",
        "exec(",
        "eval(",
        'f"',
        "f'",
    ):
        assert forbidden not in source
    assert 'write_json(request["result_path"], result)' in source
    assert "raise" not in source


def test_run_spaceclaim_doctor_writes_fixed_request_and_acceptance(tmp_path: Path) -> None:
    context = make_context(tmp_path)

    def fake_launch(**kwargs):
        request = json.loads(
            (context.run_root / "spaceclaim_request.json").read_text(encoding="utf-8")
        )
        assert request == {
            "schema_version": 1,
            "operation": "doctor",
            "result_path": str(
                (context.run_root / "artifacts" / "spaceclaim-doctor.json").resolve()
            ),
        }
        Path(request["result_path"]).write_text(
            json.dumps(
                {
                    "ok": True,
                    "application_version": "2024 R1",
                    "api_version": "V241",
                    "python_version": "2.7",
                }
            ),
            encoding="utf-8",
        )
        kwargs["script_output"].write_text("doctor complete", encoding="utf-8")
        report = SpaceClaimLaunchReport(
            executable="SpaceClaim.exe",
            script_api="V241",
            return_code=0,
            exit_confirmed=True,
        )
        report.write(kwargs["report_path"])
        return report

    result = run_spaceclaim_doctor(context, launch_function=fake_launch)

    assert result.ok is True
    assert result.acceptance == {
        "ok": True,
        "api_version": "V241",
        "application_version": "2024 R1",
    }
    assert set(result.artifacts) == {"doctor", "launch_report", "script_output"}
    assert all(Path(path).is_file() for path in result.artifacts.values())


def test_run_spaceclaim_doctor_rejects_wrong_api_version(tmp_path: Path) -> None:
    context = make_context(tmp_path)

    def fake_launch(**kwargs):
        request = json.loads(
            (context.run_root / "spaceclaim_request.json").read_text(encoding="utf-8")
        )
        Path(request["result_path"]).write_text(
            json.dumps({"ok": True, "api_version": "V23"}), encoding="utf-8"
        )
        kwargs["script_output"].write_text("doctor complete", encoding="utf-8")
        report = SpaceClaimLaunchReport(return_code=0, exit_confirmed=True)
        report.write(kwargs["report_path"])
        return report

    result = run_spaceclaim_doctor(context, launch_function=fake_launch)

    assert result.ok is False
    assert result.acceptance["ok"] is False


def test_run_geometry_ops_doctor_requires_every_check(tmp_path: Path) -> None:
    context = make_context(tmp_path, "doctor.spaceclaim.geometry_ops")
    expected_checks = {
        "create_body": True,
        "measure_circle": True,
        "measure_cylinder": True,
        "measure_distance": True,
        "selection": True,
        "named_selection": True,
        "save_snapshot": True,
        "reload_snapshot": True,
    }

    def fake_launch(**kwargs):
        request = json.loads(
            (context.run_root / "spaceclaim_request.json").read_text(
                encoding="utf-8"
            )
        )
        assert request == {
            "schema_version": 1,
            "operation": "geometry_ops_doctor",
            "result_path": str(
                (
                    context.run_root
                    / "artifacts"
                    / "spaceclaim-geometry-ops-doctor.json"
                ).resolve()
            ),
            "scdoc_path": str(
                (
                    context.run_root
                    / "artifacts"
                    / "spaceclaim-geometry-ops-doctor.scdoc"
                ).resolve()
            ),
        }
        Path(request["result_path"]).write_text(
            json.dumps(
                {
                    "ok": True,
                    "api_version": "V241",
                    "checks": expected_checks,
                }
            ),
            encoding="utf-8",
        )
        Path(request["scdoc_path"]).write_bytes(b"SCDOC")
        kwargs["script_output"].write_text(
            "geometry ops complete", encoding="utf-8"
        )
        report = SpaceClaimLaunchReport(return_code=0, exit_confirmed=True)
        report.write(kwargs["report_path"])
        return report

    result = run_spaceclaim_geometry_ops_doctor(
        context, launch_function=fake_launch
    )

    assert result.ok is True
    assert result.acceptance == {
        "ok": True,
        "api_version": "V241",
        "checks_passed": 8,
        "checks_total": 8,
    }
    assert set(result.artifacts) == {
        "doctor",
        "scdoc",
        "launch_report",
        "script_output",
    }


def test_run_geometry_ops_doctor_rejects_one_failed_check(tmp_path: Path) -> None:
    context = make_context(tmp_path, "doctor.spaceclaim.geometry_ops")

    def fake_launch(**kwargs):
        request = json.loads(
            (context.run_root / "spaceclaim_request.json").read_text(
                encoding="utf-8"
            )
        )
        Path(request["result_path"]).write_text(
            json.dumps(
                {
                    "ok": True,
                    "api_version": "V241",
                    "checks": {
                        "create_body": True,
                        "measure_circle": False,
                    },
                }
            ),
            encoding="utf-8",
        )
        Path(request["scdoc_path"]).write_bytes(b"SCDOC")
        kwargs["script_output"].write_text(
            "geometry ops incomplete", encoding="utf-8"
        )
        report = SpaceClaimLaunchReport(return_code=0, exit_confirmed=True)
        report.write(kwargs["report_path"])
        return report

    result = run_spaceclaim_geometry_ops_doctor(
        context, launch_function=fake_launch
    )

    assert result.ok is False
    assert result.acceptance["ok"] is False


def test_run_preprocess_doctor_requires_exact_checks(tmp_path: Path) -> None:
    context = make_context(tmp_path, "doctor.spaceclaim.preprocess")
    expected_checks = {
        "create_hollow_tube": True,
        "measure_hollow_tube": True,
        "stitch_problem_probe": True,
        "fill_caps": True,
        "volume_extract": True,
        "name_boundaries": True,
        "save_snapshot": True,
        "reload_snapshot": True,
        "point_containment": True,
    }

    def fake_launch(**kwargs):
        request = json.loads(
            (context.run_root / "spaceclaim_request.json").read_text(
                encoding="utf-8"
            )
        )
        assert request == {
            "schema_version": 1,
            "operation": "preprocess_doctor",
            "result_path": str(
                (
                    context.run_root
                    / "artifacts"
                    / "spaceclaim-preprocess-doctor.json"
                ).resolve()
            ),
            "scdoc_path": str(
                (
                    context.run_root
                    / "artifacts"
                    / "spaceclaim-preprocess-doctor.scdoc"
                ).resolve()
            ),
        }
        Path(request["result_path"]).write_text(
            json.dumps(
                {
                    "ok": True,
                    "api_version": "V241",
                    "checks": expected_checks,
                }
            ),
            encoding="utf-8",
        )
        Path(request["scdoc_path"]).write_bytes(b"SCDOC")
        kwargs["script_output"].write_text(
            "preprocess complete", encoding="utf-8"
        )
        report = SpaceClaimLaunchReport(return_code=0, exit_confirmed=True)
        report.write(kwargs["report_path"])
        return report

    result = run_spaceclaim_preprocess_doctor(
        context, launch_function=fake_launch
    )

    assert result.ok is True
    assert result.acceptance == {
        "ok": True,
        "api_version": "V241",
        "checks_passed": 9,
        "checks_total": 9,
    }
    assert set(result.artifacts) == {
        "doctor",
        "scdoc",
        "launch_report",
        "script_output",
    }


def test_run_preprocess_doctor_rejects_extra_check(tmp_path: Path) -> None:
    context = make_context(tmp_path, "doctor.spaceclaim.preprocess")

    def fake_launch(**kwargs):
        request = json.loads(
            (context.run_root / "spaceclaim_request.json").read_text(
                encoding="utf-8"
            )
        )
        checks = {name: True for name in PREPROCESS_CHECKS}
        checks["unexpected"] = True
        Path(request["result_path"]).write_text(
            json.dumps(
                {"ok": True, "api_version": "V241", "checks": checks}
            ),
            encoding="utf-8",
        )
        Path(request["scdoc_path"]).write_bytes(b"SCDOC")
        kwargs["script_output"].write_text("done", encoding="utf-8")
        report = SpaceClaimLaunchReport(return_code=0, exit_confirmed=True)
        report.write(kwargs["report_path"])
        return report

    result = run_spaceclaim_preprocess_doctor(
        context, launch_function=fake_launch
    )

    assert result.ok is False
    assert result.acceptance["ok"] is False


def test_run_sweep_doctor_requires_exact_checks(tmp_path: Path) -> None:
    context = make_context(tmp_path, "doctor.spaceclaim.sweep")
    expected_checks = {name: True for name in SWEEP_CHECKS}

    def fake_launch(**kwargs):
        request = json.loads(
            (context.run_root / "spaceclaim_request.json").read_text(
                encoding="utf-8"
            )
        )
        assert request == {
            "schema_version": 1,
            "operation": "sweep_doctor",
            "result_path": str(
                (
                    context.run_root
                    / "artifacts"
                    / "spaceclaim-sweep-doctor.json"
                ).resolve()
            ),
            "scdoc_path": str(
                (
                    context.run_root
                    / "artifacts"
                    / "spaceclaim-sweep-doctor.scdoc"
                ).resolve()
            ),
        }
        Path(request["result_path"]).write_text(
            json.dumps(
                {
                    "ok": True,
                    "api_version": "V241",
                    "checks": expected_checks,
                }
            ),
            encoding="utf-8",
        )
        Path(request["scdoc_path"]).write_bytes(b"SCDOC")
        kwargs["script_output"].write_text("sweep complete", encoding="utf-8")
        report = SpaceClaimLaunchReport(return_code=0, exit_confirmed=True)
        report.write(kwargs["report_path"])
        return report

    result = run_spaceclaim_sweep_doctor(
        context, launch_function=fake_launch
    )

    assert result.ok is True
    assert result.acceptance == {
        "ok": True,
        "api_version": "V241",
        "checks_passed": 8,
        "checks_total": 8,
    }
    assert set(result.artifacts) == {
        "doctor",
        "scdoc",
        "launch_report",
        "script_output",
    }


def test_run_sweep_doctor_rejects_missing_check(tmp_path: Path) -> None:
    context = make_context(tmp_path, "doctor.spaceclaim.sweep")

    def fake_launch(**kwargs):
        request = json.loads(
            (context.run_root / "spaceclaim_request.json").read_text(
                encoding="utf-8"
            )
        )
        checks = {name: True for name in SWEEP_CHECKS}
        checks.pop("reload_snapshot")
        Path(request["result_path"]).write_text(
            json.dumps(
                {"ok": True, "api_version": "V241", "checks": checks}
            ),
            encoding="utf-8",
        )
        Path(request["scdoc_path"]).write_bytes(b"SCDOC")
        kwargs["script_output"].write_text("incomplete", encoding="utf-8")
        report = SpaceClaimLaunchReport(return_code=0, exit_confirmed=True)
        report.write(kwargs["report_path"])
        return report

    result = run_spaceclaim_sweep_doctor(
        context, launch_function=fake_launch
    )

    assert result.ok is False
    assert result.acceptance["ok"] is False
