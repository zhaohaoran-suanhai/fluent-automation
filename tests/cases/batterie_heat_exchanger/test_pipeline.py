from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

import fluent_automation.cases.batterie_heat_exchanger.pipeline as pipeline_module
from fluent_automation.cases.batterie_heat_exchanger.pipeline import (
    DEFAULT_APPROVAL,
    StageEvidence,
    advance_pipeline,
    build_stage_job,
    discover_coherent_chain,
    validate_stage_result,
)

READY_FLAGS = {
    "geometry_measure": "ready_for_centerline_sweep",
    "geometry_build_fluid": "ready_for_meshing",
    "mesh": "ready_for_preliminary_flow",
    "solve": "ready_for_solver_smoke",
    "reload_audit": "ready_for_reload",
}


def write_stage(
    results_root: Path,
    stage: str,
    run_id: str,
    *,
    source_hash: str,
    inputs: dict[str, str],
    exit_confirmed: bool = True,
    workflow: str | None = None,
    mode: str | None = None,
    output_root: Path | None = None,
    mismatched_data_stem: bool = False,
) -> Path:
    stage_dir = {
        "geometry_measure": "geometry_measure",
        "geometry_build_fluid": "geometry_build_fluid",
        "mesh": "meshing",
        "solve": "solve",
        "reload_audit": "reload_audit",
    }[stage]
    run_root = results_root / stage_dir / run_id
    (run_root / "evidence").mkdir(parents=True)
    (run_root / "artifacts").mkdir()
    artifacts: dict[str, str]
    if stage == "geometry_measure":
        measurement = run_root / "artifacts" / "coil_measurement.json"
        inventory = run_root / "artifacts" / "centerline_surface_inventory.json"
        measurement.write_text(
            json.dumps({"source_sha256": source_hash}), encoding="utf-8"
        )
        inventory.write_text(
            json.dumps({"source_sha256": source_hash}), encoding="utf-8"
        )
        artifacts = {
            "measurement": str(measurement.resolve()),
            "centerline_surface_inventory": str(inventory.resolve()),
        }
    elif stage == "geometry_build_fluid":
        scdoc = run_root / "artifacts" / "fluid-domain.scdoc"
        scdoc.write_bytes(b"SCDOC")
        artifacts = {"scdoc": str(scdoc.resolve())}
    elif stage == "mesh":
        mesh = run_root / "artifacts" / "batterie-internal-fluid.msh.h5"
        mesh.write_bytes(b"mesh")
        artifacts = {"mesh": str(mesh.resolve())}
    elif stage == "solve":
        solver = run_root / "solver"
        solver.mkdir()
        case = solver / "batterie-isothermal-step-00005.cas.h5"
        data_name = (
            "different-step-00005.dat.h5"
            if mismatched_data_stem
            else "batterie-isothermal-step-00005.dat.h5"
        )
        data = solver / data_name
        case.write_bytes(b"case")
        data.write_bytes(b"data")
        artifacts = {"case": str(case.resolve()), "data": str(data.resolve())}
    else:
        audit = run_root / "evidence" / "reload-audit.json"
        audit.write_text("{}", encoding="utf-8")
        artifacts = {"reload_audit": str(audit.resolve())}

    launch = run_root / "evidence" / "launch_report.json"
    launch.write_text(
        json.dumps(
            {
                "process_started": True,
                "connected": stage not in {"geometry_measure", "geometry_build_fluid"},
                "return_code": 0,
                "exit_confirmed": exit_confirmed,
            }
        ),
        encoding="utf-8",
    )
    artifacts["launch_report"] = str(launch.resolve())
    acceptance = {
        "ok": True,
        READY_FLAGS[stage]: True,
        "source_sha256": source_hash,
    }
    (run_root / "acceptance.json").write_text(
        json.dumps(acceptance), encoding="utf-8"
    )
    (run_root / "checkpoint.json").write_text(
        json.dumps(
            {
                "ok": True,
                "workflow": workflow or f"batterie_heat_exchanger.{stage}",
                "stage": "complete",
                "artifacts": artifacts,
            }
        ),
        encoding="utf-8",
    )
    (run_root / "process_audit.json").write_text(
        json.dumps({"ownership": {"remaining_pids": []}}), encoding="utf-8"
    )
    (run_root / "job.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "application": (
                    "spaceclaim"
                    if stage in {"geometry_measure", "geometry_build_fluid"}
                    else "fluent"
                ),
                "mode": mode
                or (
                    "batch"
                    if stage in {"geometry_measure", "geometry_build_fluid"}
                    else "meshing" if stage == "mesh" else "solver"
                ),
                "workflow": workflow or f"batterie_heat_exchanger.{stage}",
                "inputs": inputs,
                "output_root": str((output_root or run_root).resolve()),
                "parameters": (
                    {"iterations": 5}
                    if stage == "solve"
                    else {"expected_iterations": 5}
                    if stage == "reload_audit"
                    else {}
                ),
            }
        ),
        encoding="utf-8",
    )
    return run_root


def write_approval(path: Path, source: Path) -> Path:
    payload = json.loads(DEFAULT_APPROVAL.read_text(encoding="utf-8"))
    payload["source_sha256"] = hashlib.sha256(source.read_bytes()).hexdigest()
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_validate_stage_result_requires_confirmed_exit(tmp_path: Path) -> None:
    run = write_stage(
        tmp_path,
        "geometry_measure",
        "001",
        source_hash="hash",
        inputs={"source_geometry": "source.step"},
        exit_confirmed=False,
    )

    with pytest.raises(ValueError, match="exit_confirmed"):
        validate_stage_result("geometry_measure", run, source_sha256="hash")


@pytest.mark.parametrize(
    ("override", "message"),
    [
        ({"workflow": "doctor.solver"}, "workflow"),
        ({"mode": "solver"}, "mode"),
        ({"output_root": Path("wrong-output")}, "output_root"),
    ],
)
def test_validate_stage_result_requires_exact_job_identity(
    tmp_path: Path, override: dict[str, object], message: str
) -> None:
    source = tmp_path / "source.step"
    source.write_bytes(b"source")
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    if "output_root" in override:
        override["output_root"] = tmp_path / str(override["output_root"])
    run = write_stage(
        tmp_path,
        "geometry_measure",
        "001",
        source_hash=source_hash,
        inputs={"source_geometry": str(source)},
        **override,
    )

    with pytest.raises(ValueError, match=message):
        validate_stage_result("geometry_measure", run, source_sha256=source_hash)


def test_validate_stage_result_rejects_mismatched_solve_case_data_pair(
    tmp_path: Path,
) -> None:
    run = write_stage(
        tmp_path,
        "solve",
        "001",
        source_hash="hash",
        inputs={"mesh": "mesh.msh.h5"},
        mismatched_data_stem=True,
    )

    with pytest.raises(ValueError, match="case/data"):
        validate_stage_result(
            "solve",
            run,
            source_sha256="hash",
            upstream=StageEvidence(
                stage="mesh",
                run_root=tmp_path,
                job={},
                acceptance={},
                artifacts={"mesh": "mesh.msh.h5"},
            ),
        )


def test_validate_stage_result_rejects_artifact_outside_run_root(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source.step"
    source.write_bytes(b"source")
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    run = write_stage(
        tmp_path,
        "geometry_measure",
        "001",
        source_hash=source_hash,
        inputs={"source_geometry": str(source)},
    )
    checkpoint_path = run / "checkpoint.json"
    checkpoint = json.loads(checkpoint_path.read_text(encoding="utf-8"))
    outside = tmp_path / "outside.json"
    outside.write_text(json.dumps({"source_sha256": source_hash}), encoding="utf-8")
    checkpoint["artifacts"]["measurement"] = str(outside)
    checkpoint_path.write_text(json.dumps(checkpoint), encoding="utf-8")

    with pytest.raises(ValueError, match="outside the run root"):
        validate_stage_result("geometry_measure", run, source_sha256=source_hash)


def test_discovery_prefers_longest_coherent_chain_over_latest_orphan(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source.step"
    source.write_bytes(b"source")
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    measure = write_stage(
        tmp_path,
        "geometry_measure",
        "001",
        source_hash=source_hash,
        inputs={"source_geometry": str(source)},
    )
    measure_evidence = validate_stage_result(
        "geometry_measure", measure, source_sha256=source_hash
    )
    build = write_stage(
        tmp_path,
        "geometry_build_fluid",
        "001",
        source_hash=source_hash,
        inputs={
            "source_geometry": str(source),
            "measurement": measure_evidence.artifacts["measurement"],
            "centerline_surface_inventory": measure_evidence.artifacts[
                "centerline_surface_inventory"
            ],
        },
    )
    build_evidence = validate_stage_result(
        "geometry_build_fluid",
        build,
        source_sha256=source_hash,
        upstream=measure_evidence,
    )
    mesh = write_stage(
        tmp_path,
        "mesh",
        "001",
        source_hash=source_hash,
        inputs={"geometry": build_evidence.artifacts["scdoc"]},
    )
    mesh_evidence = validate_stage_result(
        "mesh", mesh, source_sha256=source_hash, upstream=build_evidence
    )
    write_stage(
        tmp_path,
        "solve",
        "001",
        source_hash=source_hash,
        inputs={"mesh": mesh_evidence.artifacts["mesh"]},
    )
    write_stage(
        tmp_path,
        "geometry_measure",
        "999",
        source_hash=source_hash,
        inputs={"source_geometry": str(source)},
    )

    chain = discover_coherent_chain(tmp_path, source_sha256=source_hash)

    assert list(chain) == ["geometry_measure", "geometry_build_fluid", "mesh", "solve"]
    assert chain["geometry_measure"].run_root.name == "001"


def test_build_stage_job_wires_approved_build_inputs(tmp_path: Path) -> None:
    source = tmp_path / "source.step"
    source.write_bytes(b"source")
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    measure_root = write_stage(
        tmp_path,
        "geometry_measure",
        "001",
        source_hash=source_hash,
        inputs={"source_geometry": str(source)},
    )
    measure = validate_stage_result(
        "geometry_measure", measure_root, source_sha256=source_hash
    )
    approval = tmp_path / "approval.json"
    output = tmp_path / "next-build"

    job = build_stage_job(
        "geometry_build_fluid",
        source=source,
        approval=approval,
        output_root=output,
        upstream={"geometry_measure": measure},
        iterations=5,
    )

    assert job["application"] == "spaceclaim"
    assert job["mode"] == "batch"
    assert job["inputs"]["geometry_approval"] == str(approval.resolve())
    assert job["inputs"]["measurement"] == measure.artifacts["measurement"]


def test_advance_pipeline_resumes_solve_and_generates_only_reload_job(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    source = tmp_path / "source.step"
    source.write_bytes(b"source")
    approval = write_approval(tmp_path / "approval.json", source)
    monkeypatch.setattr(pipeline_module, "DEFAULT_APPROVAL", approval)
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    results = tmp_path / "results"
    measure = write_stage(
        results,
        "geometry_measure",
        "001",
        source_hash=source_hash,
        inputs={"source_geometry": str(source)},
    )
    m = validate_stage_result("geometry_measure", measure, source_sha256=source_hash)
    build = write_stage(
        results,
        "geometry_build_fluid",
        "001",
        source_hash=source_hash,
        inputs={
            "source_geometry": str(source),
            "measurement": m.artifacts["measurement"],
            "centerline_surface_inventory": m.artifacts["centerline_surface_inventory"],
        },
    )
    b = validate_stage_result("geometry_build_fluid", build, source_sha256=source_hash, upstream=m)
    mesh = write_stage(
        results,
        "mesh",
        "001",
        source_hash=source_hash,
        inputs={"geometry": b.artifacts["scdoc"]},
    )
    me = validate_stage_result("mesh", mesh, source_sha256=source_hash, upstream=b)
    write_stage(
        results,
        "solve",
        "001",
        source_hash=source_hash,
        inputs={"mesh": me.artifacts["mesh"]},
    )
    pipeline_root = results / "pipelines" / "test-pipeline"
    jobs_root = results / "jobs"

    state = advance_pipeline(
        source,
        pipeline_root,
        results,
        jobs_root,
    )

    assert state["status"] == "pending"
    assert state["next_stage"] == "reload_audit"
    job = json.loads(Path(state["job_path"]).read_text(encoding="utf-8"))
    assert job["workflow"] == "batterie_heat_exchanger.reload_audit"
    assert job["inputs"]["case_data"].endswith("00005.cas.h5")

    repeated = advance_pipeline(
        source,
        pipeline_root,
        results,
        jobs_root,
    )
    assert repeated["job_path"] == state["job_path"]

    changed_iterations = advance_pipeline(
        source,
        pipeline_root,
        results,
        jobs_root,
        iterations=7,
    )
    assert changed_iterations["status"] == "configuration_mismatch"
    assert changed_iterations["requested_iterations"] == 7
    assert changed_iterations["pipeline_iterations"] == 5
    assert changed_iterations.get("job_path") is None

    reload_root = Path(str(job["output_root"]))
    write_stage(
        results,
        "reload_audit",
        reload_root.name,
        source_hash=source_hash,
        inputs={"case_data": job["inputs"]["case_data"]},
    )
    completed = advance_pipeline(
        source,
        pipeline_root,
        results,
        jobs_root,
    )
    assert completed["status"] == "complete"
    assert (pipeline_root / "pipeline-complete.json").is_file()


def test_advance_pipeline_requires_explicit_retry_for_failed_output(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    source = tmp_path / "source.step"
    source.write_bytes(b"source")
    approval = write_approval(tmp_path / "approval.json", source)
    monkeypatch.setattr(pipeline_module, "DEFAULT_APPROVAL", approval)
    results = tmp_path / "results"
    pipeline_root = results / "pipelines" / "retry-pipeline"
    jobs_root = results / "jobs"
    pending = advance_pipeline(
        source,
        pipeline_root,
        results,
        jobs_root,
    )
    Path(str(pending["output_root"])).mkdir(parents=True)

    failed = advance_pipeline(
        source,
        pipeline_root,
        results,
        jobs_root,
    )
    retried = advance_pipeline(
        source,
        pipeline_root,
        results,
        jobs_root,
        retry_failed=True,
    )

    assert failed["status"] == "failed"
    assert retried["status"] == "pending"
    assert retried["attempt"] == 2
    assert retried["output_root"] != pending["output_root"]


def test_advance_pipeline_rejects_self_approved_manifest_and_invalidates_complete(
    tmp_path: Path,
) -> None:
    source = tmp_path / "new-source.step"
    source.write_bytes(b"new source")
    untrusted = write_approval(tmp_path / "self-approved.json", source)
    results = tmp_path / "results"
    pipeline_root = results / "pipelines" / "existing"
    pipeline_root.mkdir(parents=True)
    (pipeline_root / "pipeline-complete.json").write_text(
        json.dumps({"status": "complete", "source": "old.step"}),
        encoding="utf-8",
    )

    state = advance_pipeline(
        source,
        pipeline_root,
        results,
        results / "jobs",
        approval=untrusted,
    )

    assert state["status"] == "manual_review_required"
    assert "trusted" in str(state["reason"])
    assert not (pipeline_root / "pipeline-complete.json").exists()
    assert not (results / "jobs").exists()


def test_advance_pipeline_uses_case_packaged_approval_authority(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source = tmp_path / "source.step"
    source.write_bytes(b"source")
    trusted = write_approval(tmp_path / "packaged-approved.json", source)
    monkeypatch.setattr(pipeline_module, "DEFAULT_APPROVAL", trusted)

    state = advance_pipeline(
        source,
        tmp_path / "pipeline",
        tmp_path / "results",
        tmp_path / "jobs",
    )

    assert state["status"] == "pending"
    assert state["next_stage"] == "geometry_measure"
