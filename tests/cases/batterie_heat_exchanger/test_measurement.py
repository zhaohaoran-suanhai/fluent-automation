from __future__ import annotations

import json
from pathlib import Path

from fluent_automation.cases.batterie_heat_exchanger.geometry.audit import (
    sha256_file,
)
from fluent_automation.cases.batterie_heat_exchanger.geometry.measurement import (
    MEASUREMENT_SCRIPT,
    run_geometry_measurement,
)
from fluent_automation.local_ansys.job_schema import AnsysJob
from fluent_automation.local_ansys.policy import RunnerPolicy
from fluent_automation.local_ansys.registry import WorkflowContext
from fluent_automation.local_ansys.spaceclaim.reports import (
    SpaceClaimLaunchReport,
)

VIEW_KEYS = (
    "view_trimetric_path",
    "view_front_path",
    "view_right_path",
    "view_top_path",
    "view_annular_candidates_path",
)


def make_context(tmp_path: Path) -> tuple[WorkflowContext, Path]:
    install_root = tmp_path / "ANSYS Inc"
    install_root.mkdir()
    input_root = tmp_path / "inputs"
    input_root.mkdir()
    source = input_root / "Batterie circ Ø400 200ht.stp"
    source.write_bytes(b"ISO-10303-21;\nSI_UNIT(.MILLI.,.METRE.);\nEND;")
    output_root = tmp_path / "results"
    output_root.mkdir()
    run_root = output_root / "measurement"
    for directory in (
        run_root,
        run_root / "logs",
        run_root / "artifacts",
        run_root / "evidence",
    ):
        directory.mkdir()
    job = AnsysJob(
        schema_version=1,
        application="spaceclaim",
        mode="batch",
        workflow="batterie_heat_exchanger.geometry_measure",
        inputs={"source_geometry": str(source)},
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
    return WorkflowContext(job=job, policy=policy, run_root=run_root), source


def measurement_payload(*, ready: bool) -> dict[str, object]:
    return {
        "ok": True,
        "measurement_source": "spaceclaim-v241",
        "source_unit": "mm",
        "raw_measurements_complete": True,
        "connected_coil_count": 1,
        "connected_inner_wall_count": 1 if ready else 2,
        "true_terminal_count": 2,
        "unclassified_interface_count": 0 if ready else 4,
        "inner_diameter_mm": 13.5,
        "outer_diameter_mm": 16.25,
        "wall_thickness_mm": 1.375,
        "dimension_consistency_ok": True,
        "terminal_faces": [
            {"signature": "terminal-a"},
            {"signature": "terminal-b"},
        ],
    }


def fake_launcher(context: WorkflowContext, *, ready: bool):
    def launch(**kwargs):
        request = json.loads(
            (context.run_root / "spaceclaim_request.json").read_text(
                encoding="utf-8"
            )
        )
        assert set(request) == {
            "schema_version",
            "operation",
            "source_path",
            "source_sha256",
            "measurement_path",
            "measurement_scdoc_path",
            *VIEW_KEYS,
        }
        assert request["operation"] == "coil_measurement"
        Path(request["measurement_path"]).write_text(
            json.dumps(measurement_payload(ready=ready)), encoding="utf-8"
        )
        Path(request["measurement_scdoc_path"]).write_bytes(b"SCDOC")
        for key in VIEW_KEYS:
            Path(request[key]).write_bytes(b"PNG")
        kwargs["script_output"].write_text(
            "measurement complete", encoding="utf-8"
        )
        report = SpaceClaimLaunchReport(return_code=0, exit_confirmed=True)
        report.write(kwargs["report_path"])
        return report

    return launch


def test_measurement_script_uses_v241_measurement_and_topology_apis() -> None:
    source = MEASUREMENT_SCRIPT.read_text(encoding="utf-8")

    assert source.startswith("# Python Script, API Version = V241")
    for required in (
        "MeasureHelper.CircleDiameter",
        "MeasureHelper.CylinderDiameter",
        "MeasureHelper.MinDistanceBetweenObjects",
        "Selection.Create",
        "ConvertToAdjacent",
        "GetDescendants",
        "SaveAsSnapshot",
        "StitchFaces",
    ):
        assert required in source
    for forbidden in (
        '*record["center_mm"]',
        '*record["normal"]',
        "screenshot",
        "CheckLicense",
        "ANSYSLMD",
        "subprocess",
        "os.system",
        "exec(",
        "eval(",
        'request["source_path"], "w"',
    ):
        assert forbidden not in source


def test_measurement_script_keeps_ironpython_27_compatible_sequence_building() -> None:
    source = MEASUREMENT_SCRIPT.read_text(encoding="utf-8")

    assert 'values.extend(record["center_mm"])' in source
    assert 'values.extend(record["normal"])' in source


def test_measurement_wraps_design_edges_before_v241_coincidence_check() -> None:
    source = MEASUREMENT_SCRIPT.read_text(encoding="utf-8")

    assert (
        "Selection.Create(left_edge).IsCoincident(right_edge.Master.Shape)"
        in source
    )
    assert "left_edge.IsCoincident(" not in source


def test_measurement_copies_source_and_keeps_unresolved_topology_not_ready(
    tmp_path: Path,
) -> None:
    context, source = make_context(tmp_path)
    original_hash = sha256_file(source)

    result = run_geometry_measurement(
        context, launch_function=fake_launcher(context, ready=False)
    )

    assert result.ok is True
    assert result.acceptance["evidence_ok"] is True
    assert result.acceptance["ready_for_extraction"] is False
    assert result.acceptance["source_unchanged"] is True
    assert sha256_file(source) == original_hash
    source_copy = Path(result.artifacts["source_copy"])
    assert source_copy.read_bytes() == source.read_bytes()
    assert all(Path(path).is_file() for path in result.artifacts.values())


def test_measurement_sets_ready_only_for_complete_spaceclaim_topology(
    tmp_path: Path,
) -> None:
    context, _source = make_context(tmp_path)

    result = run_geometry_measurement(
        context, launch_function=fake_launcher(context, ready=True)
    )

    assert result.ok is True
    assert result.acceptance["ready_for_extraction"] is True
    assert result.acceptance["true_terminal_count"] == 2


def test_measurement_fails_for_non_spaceclaim_measurement_provenance(
    tmp_path: Path,
) -> None:
    context, _source = make_context(tmp_path)

    def invalid_launch(**kwargs):
        request = json.loads(
            (context.run_root / "spaceclaim_request.json").read_text(
                encoding="utf-8"
            )
        )
        payload = measurement_payload(ready=True)
        payload["measurement_source"] = "manual"
        Path(request["measurement_path"]).write_text(
            json.dumps(payload), encoding="utf-8"
        )
        Path(request["measurement_scdoc_path"]).write_bytes(b"SCDOC")
        for key in VIEW_KEYS:
            Path(request[key]).write_bytes(b"PNG")
        kwargs["script_output"].write_text(
            "measurement invalid", encoding="utf-8"
        )
        report = SpaceClaimLaunchReport(return_code=0, exit_confirmed=True)
        report.write(kwargs["report_path"])
        return report

    result = run_geometry_measurement(context, launch_function=invalid_launch)

    assert result.ok is False
    assert result.acceptance["evidence_ok"] is False
    assert result.acceptance["ready_for_extraction"] is False
