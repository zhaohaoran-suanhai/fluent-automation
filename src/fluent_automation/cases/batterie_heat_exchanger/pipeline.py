from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from fluent_automation.local_ansys.approval import validate_geometry_approval

DEFAULT_APPROVAL = Path(__file__).with_name("approved_geometry.json")
STAGES = (
    "geometry_measure",
    "geometry_build_fluid",
    "mesh",
    "solve",
    "reload_audit",
)
STAGE_DIRECTORIES = {
    "geometry_measure": "geometry_measure",
    "geometry_build_fluid": "geometry_build_fluid",
    "mesh": "meshing",
    "solve": "solve",
    "reload_audit": "reload_audit",
}
READY_FLAGS = {
    "geometry_measure": "ready_for_centerline_sweep",
    "geometry_build_fluid": "ready_for_meshing",
    "mesh": "ready_for_preliminary_flow",
    "solve": "ready_for_solver_smoke",
    "reload_audit": "ready_for_reload",
}
REQUIRED_ARTIFACTS = {
    "geometry_measure": ("measurement", "centerline_surface_inventory"),
    "geometry_build_fluid": ("scdoc",),
    "mesh": ("mesh",),
    "solve": ("case", "data"),
    "reload_audit": ("reload_audit",),
}
STAGE_APPLICATION_MODE = {
    "geometry_measure": ("spaceclaim", "batch"),
    "geometry_build_fluid": ("spaceclaim", "batch"),
    "mesh": ("fluent", "meshing"),
    "solve": ("fluent", "solver"),
    "reload_audit": ("fluent", "solver"),
}


@dataclass(frozen=True)
class StageEvidence:
    stage: str
    run_root: Path
    job: dict[str, object]
    acceptance: dict[str, object]
    artifacts: dict[str, str]


def _read_json(path: Path) -> dict[str, object]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected a JSON object: {path}")
    return payload


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _same_path(value: object, expected: str) -> bool:
    return isinstance(value, str) and Path(value).resolve() == Path(expected).resolve()


def _validate_upstream(
    stage: str, job: dict[str, object], upstream: StageEvidence | None
) -> None:
    if stage == "geometry_measure":
        return
    if upstream is None:
        raise ValueError(f"{stage} requires upstream evidence")
    inputs = job.get("inputs")
    if not isinstance(inputs, dict):
        raise ValueError("job inputs are missing")
    expected: dict[str, str]
    if stage == "geometry_build_fluid":
        expected = {
            "measurement": upstream.artifacts["measurement"],
            "centerline_surface_inventory": upstream.artifacts[
                "centerline_surface_inventory"
            ],
        }
    elif stage == "mesh":
        expected = {"geometry": upstream.artifacts["scdoc"]}
    elif stage == "solve":
        expected = {"mesh": upstream.artifacts["mesh"]}
    else:
        expected = {"case_data": upstream.artifacts["case"]}
    mismatched = [
        name for name, value in expected.items() if not _same_path(inputs.get(name), value)
    ]
    if mismatched:
        raise ValueError(f"upstream artifact mismatch: {mismatched}")


def validate_stage_result(
    stage: str,
    run_root: Path,
    *,
    source_sha256: str,
    upstream: StageEvidence | None = None,
    expected_iterations: int = 5,
) -> StageEvidence:
    if stage not in STAGES:
        raise ValueError(f"unknown pipeline stage: {stage}")
    run_root = run_root.resolve()
    checkpoint = _read_json(run_root / "checkpoint.json")
    acceptance = _read_json(run_root / "acceptance.json")
    job = _read_json(run_root / "job.json")
    process_audit = _read_json(run_root / "process_audit.json")
    expected_workflow = f"batterie_heat_exchanger.{stage}"
    expected_application, expected_mode = STAGE_APPLICATION_MODE[stage]
    identity = {
        "workflow": job.get("workflow") == expected_workflow,
        "application": job.get("application") == expected_application,
        "mode": job.get("mode") == expected_mode,
        "output_root": _same_path(job.get("output_root"), str(run_root)),
    }
    parameters = job.get("parameters")
    if stage == "solve":
        identity["iterations"] = isinstance(parameters, dict) and parameters.get(
            "iterations"
        ) == expected_iterations
    elif stage == "reload_audit":
        identity["expected_iterations"] = isinstance(
            parameters, dict
        ) and parameters.get("expected_iterations") == expected_iterations
    failed_identity = [name for name, ok in identity.items() if not ok]
    if failed_identity:
        raise ValueError(f"job identity mismatch: {failed_identity}")
    if checkpoint.get("ok") is not True:
        raise ValueError("checkpoint.ok is not true")
    if checkpoint.get("workflow") != expected_workflow:
        raise ValueError("checkpoint workflow does not match the stage")
    if checkpoint.get("stage") != "complete":
        raise ValueError("checkpoint stage is not complete")
    if acceptance.get("ok") is not True:
        raise ValueError("acceptance.ok is not true")
    ready_flag = READY_FLAGS[stage]
    if acceptance.get(ready_flag) is not True:
        raise ValueError(f"{ready_flag} is not true")
    if stage in {"geometry_measure", "geometry_build_fluid"} and acceptance.get(
        "source_sha256"
    ) != source_sha256:
        raise ValueError("source_sha256 does not match the approved source")
    ownership = process_audit.get("ownership")
    if not isinstance(ownership, dict) or ownership.get("remaining_pids") != []:
        raise ValueError("remaining_pids is not empty")
    artifacts_raw = checkpoint.get("artifacts")
    if not isinstance(artifacts_raw, dict):
        raise ValueError("checkpoint artifacts are missing")
    artifacts = {
        str(name): str(value)
        for name, value in artifacts_raw.items()
        if isinstance(name, str) and isinstance(value, str)
    }
    missing = [name for name in REQUIRED_ARTIFACTS[stage] if name not in artifacts]
    if missing:
        raise ValueError(f"required artifacts are missing: {missing}")
    for name in REQUIRED_ARTIFACTS[stage]:
        path = Path(artifacts[name])
        try:
            path.resolve().relative_to(run_root)
        except ValueError as exc:
            raise ValueError(f"artifact is outside the run root: {name}") from exc
        if not path.is_file() or path.stat().st_size <= 0:
            raise ValueError(f"artifact is missing or empty: {name}")
    if stage == "geometry_measure":
        for name in ("measurement", "centerline_surface_inventory"):
            if _read_json(Path(artifacts[name])).get("source_sha256") != source_sha256:
                raise ValueError(f"{name} source_sha256 does not match")
    if stage == "solve":
        case = Path(artifacts["case"])
        data = Path(artifacts["data"])
        if not case.name.endswith(".cas.h5") or not data.name.endswith(".dat.h5"):
            raise ValueError("solve case/data extensions do not match")
        if case.name[:-7] != data.name[:-7]:
            raise ValueError("solve case/data stems do not match")
    launch_value = artifacts.get("launch_report")
    if launch_value is None:
        raise ValueError("launch_report artifact is missing")
    launch = _read_json(Path(launch_value))
    try:
        Path(launch_value).resolve().relative_to(run_root)
    except ValueError as exc:
        raise ValueError("launch_report is outside the run root") from exc
    if launch.get("process_started") is not True:
        raise ValueError("process_started is not true")
    if launch.get("exit_confirmed") is not True:
        raise ValueError("exit_confirmed is not true")
    if stage in {"mesh", "solve", "reload_audit"} and launch.get("connected") is not True:
        raise ValueError("connected is not true")
    _validate_upstream(stage, job, upstream)
    return StageEvidence(
        stage=stage,
        run_root=run_root,
        job=job,
        acceptance=acceptance,
        artifacts=artifacts,
    )


def discover_coherent_chain(
    results_root: Path, *, source_sha256: str, expected_iterations: int = 5
) -> dict[str, StageEvidence]:
    results_root = results_root.resolve()

    def search(
        index: int, upstream: StageEvidence | None
    ) -> dict[str, StageEvidence]:
        if index >= len(STAGES):
            return {}
        stage = STAGES[index]
        stage_root = results_root / STAGE_DIRECTORIES[stage]
        if not stage_root.is_dir():
            return {}
        best: dict[str, StageEvidence] = {}
        for run_root in sorted(stage_root.iterdir(), reverse=True):
            if not run_root.is_dir():
                continue
            try:
                evidence = validate_stage_result(
                    stage,
                    run_root,
                    source_sha256=source_sha256,
                    upstream=upstream,
                    expected_iterations=expected_iterations,
                )
            except (OSError, ValueError, KeyError, json.JSONDecodeError):
                continue
            tail = search(index + 1, evidence)
            candidate = {stage: evidence, **tail}
            if len(candidate) > len(best):
                best = candidate
        return best

    return search(0, None)


def build_stage_job(
    stage: str,
    *,
    source: Path,
    approval: Path,
    output_root: Path,
    upstream: Mapping[str, StageEvidence],
    iterations: int,
) -> dict[str, object]:
    source = source.resolve()
    approval = approval.resolve()
    output_root = output_root.resolve()
    inputs: dict[str, object]
    parameters: dict[str, object]
    if stage == "geometry_measure":
        application, mode = "spaceclaim", "batch"
        inputs, parameters = {"source_geometry": str(source)}, {}
    elif stage == "geometry_build_fluid":
        application, mode = "spaceclaim", "batch"
        measurement = upstream["geometry_measure"]
        inputs = {
            "source_geometry": str(source),
            "measurement": measurement.artifacts["measurement"],
            "centerline_surface_inventory": measurement.artifacts[
                "centerline_surface_inventory"
            ],
            "geometry_approval": str(approval),
        }
        parameters = {}
    elif stage == "mesh":
        application, mode = "fluent", "meshing"
        inputs = {"geometry": upstream["geometry_build_fluid"].artifacts["scdoc"]}
        parameters = {}
    elif stage == "solve":
        application, mode = "fluent", "solver"
        inputs = {"mesh": upstream["mesh"].artifacts["mesh"]}
        parameters = {"iterations": iterations}
    elif stage == "reload_audit":
        application, mode = "fluent", "solver"
        inputs = {"case_data": upstream["solve"].artifacts["case"]}
        parameters = {"expected_iterations": iterations}
    else:
        raise ValueError(f"unknown pipeline stage: {stage}")
    return {
        "schema_version": 1,
        "application": application,
        "mode": mode,
        "workflow": f"batterie_heat_exchanger.{stage}",
        "inputs": inputs,
        "output_root": str(output_root),
        "parameters": parameters,
    }


def _write_json_atomic(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    temporary.replace(path)


def advance_pipeline(
    source: Path,
    pipeline_root: Path,
    results_root: Path,
    jobs_root: Path,
    *,
    approval: Path | None = None,
    iterations: int = 5,
    retry_failed: bool = False,
) -> dict[str, object]:
    source = source.resolve()
    pipeline_root = pipeline_root.resolve()
    results_root = results_root.resolve()
    jobs_root = jobs_root.resolve()
    if type(iterations) is not int or not 1 <= iterations <= 10:
        raise ValueError("iterations must be an integer from 1 through 10")
    pipeline_root.mkdir(parents=True, exist_ok=True)
    state_path = pipeline_root / "pipeline-state.json"
    complete_path = pipeline_root / "pipeline-complete.json"
    approval_path = (DEFAULT_APPROVAL if approval is None else approval).resolve()
    trusted_approval = DEFAULT_APPROVAL.resolve()

    def manual_review(reason: str) -> dict[str, object]:
        complete_path.unlink(missing_ok=True)
        state: dict[str, object] = {
            "status": "manual_review_required",
            "source": str(source),
            "source_sha256": _sha256_file(source) if source.is_file() else None,
            "approval": str(approval_path),
            "reason": reason,
        }
        _write_json_atomic(state_path, state)
        return state

    if approval_path != trusted_approval:
        return manual_review("approval is not the case-packaged trusted manifest")
    try:
        approved = validate_geometry_approval(
            approval_path,
            source,
            case_id="batterie_heat_exchanger",
            contract_version=1,
            approved_route="centerline-sweep-d20-v1",
        )
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return manual_review(str(exc))

    jobs_root.mkdir(parents=True, exist_ok=True)
    prior = _read_json(state_path) if state_path.is_file() else {}
    prior_iterations = prior.get("iterations")
    if isinstance(prior_iterations, int) and prior_iterations != iterations:
        complete_path.unlink(missing_ok=True)
        mismatch: dict[str, object] = {
            "status": "configuration_mismatch",
            "source": str(source),
            "source_sha256": approved.source_sha256,
            "approval": str(approval_path),
            "pipeline_iterations": prior_iterations,
            "requested_iterations": iterations,
            "reason": "pipeline root is bound to a different iteration contract",
        }
        _write_json_atomic(state_path, mismatch)
        return mismatch
    if prior and any(
        (
            prior.get("source") != str(source),
            prior.get("source_sha256") != approved.source_sha256,
            prior.get("approval") != str(approval_path),
        )
    ):
        return manual_review(
            "pipeline root is already bound to a different source or approval identity"
        )
    chain = discover_coherent_chain(
        results_root,
        source_sha256=approved.source_sha256,
        expected_iterations=iterations,
    )
    stage_roots = {name: str(value.run_root) for name, value in chain.items()}
    if len(chain) == len(STAGES):
        state: dict[str, object] = {
            "status": "complete",
            "source": str(source),
            "source_sha256": approved.source_sha256,
            "approval": str(approval_path),
            "iterations": iterations,
            "stages": stage_roots,
        }
        _write_json_atomic(state_path, state)
        _write_json_atomic(complete_path, state)
        return state

    complete_path.unlink(missing_ok=True)
    next_stage = STAGES[len(chain)]
    prior_output = prior.get("output_root")
    if prior.get("status") == "pending" and prior.get("next_stage") == next_stage:
        if isinstance(prior_output, str) and not Path(prior_output).exists():
            return prior
        if not retry_failed:
            failed = {
                **prior,
                "status": "failed",
                "error": "pending output exists but did not pass stage validation",
            }
            _write_json_atomic(state_path, failed)
            return failed

    attempt = int(prior.get("attempt", 0)) + 1
    while True:
        output_root = (
            results_root
            / STAGE_DIRECTORIES[next_stage]
            / f"{pipeline_root.name}-{attempt:02d}"
        )
        if not output_root.exists():
            break
        attempt += 1
    job = build_stage_job(
        next_stage,
        source=source,
        approval=approval_path,
        output_root=output_root,
        upstream=chain,
        iterations=iterations,
    )
    job_path = jobs_root / f"{pipeline_root.name}-{next_stage}-{attempt:02d}.json"
    _write_json_atomic(job_path, job)
    state = {
        "status": "pending",
        "source": str(source),
        "source_sha256": approved.source_sha256,
        "approval": str(approval_path),
        "iterations": iterations,
        "stages": stage_roots,
        "next_stage": next_stage,
        "attempt": attempt,
        "job_path": str(job_path),
        "output_root": str(output_root),
    }
    _write_json_atomic(state_path, state)
    return state


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--pipeline-root", type=Path, required=True)
    parser.add_argument("--results-root", type=Path, required=True)
    parser.add_argument("--jobs-root", type=Path, required=True)
    parser.add_argument("--iterations", type=int, default=5)
    parser.add_argument("--retry-failed", action="store_true")
    args = parser.parse_args(argv)
    state = advance_pipeline(
        args.source,
        args.pipeline_root,
        args.results_root,
        args.jobs_root,
        iterations=args.iterations,
        retry_failed=args.retry_failed,
    )
    print(Path(args.pipeline_root).resolve() / "pipeline-state.json")
    if state.get("job_path"):
        print(state["job_path"])
    return 0 if state.get("status") in {"pending", "complete"} else 1


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "DEFAULT_APPROVAL",
    "StageEvidence",
    "advance_pipeline",
    "build_stage_job",
    "discover_coherent_chain",
    "validate_stage_result",
]
