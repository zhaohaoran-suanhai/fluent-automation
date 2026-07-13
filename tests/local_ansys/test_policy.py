import json
from pathlib import Path

import pytest

from fluent_automation.local_ansys.policy import PolicyError, RunnerPolicy


def write_policy(tmp_path: Path) -> tuple[Path, Path, Path, Path]:
    inputs = tmp_path / "inputs"
    results = tmp_path / "repo" / "examples" / "results"
    install = tmp_path / "ANSYS Inc"
    for path in (inputs, results, install):
        path.mkdir(parents=True)
    policy = tmp_path / "policy.json"
    policy.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "ansys_install_roots": [str(install)],
                "input_roots": [str(inputs)],
                "output_root": str(results),
                "max_concurrent_jobs": 1,
                "process_exit_grace_seconds": 15,
                "allow_owned_process_cleanup": True,
            }
        ),
        encoding="utf-8",
    )
    return policy, inputs, results, install


def test_policy_accepts_contained_input_and_new_output(tmp_path: Path) -> None:
    policy_path, inputs, results, install = write_policy(tmp_path)
    source = inputs / "mesh.msh.h5"
    source.write_bytes(b"mesh")

    policy = RunnerPolicy.load(policy_path)

    assert policy.ansys_install_roots == (install.resolve(),)
    assert policy.validate_input(source) == source.resolve()
    assert policy.validate_new_output(results / "case" / "run-1") == (
        results / "case" / "run-1"
    ).resolve()


def test_policy_rejects_existing_or_outside_output(tmp_path: Path) -> None:
    policy_path, _inputs, results, _install = write_policy(tmp_path)
    policy = RunnerPolicy.load(policy_path)
    existing = results / "existing"
    existing.mkdir()

    with pytest.raises(PolicyError, match="already exists"):
        policy.validate_new_output(existing)
    with pytest.raises(PolicyError, match="outside output root"):
        policy.validate_new_output(tmp_path / "outside")


def test_policy_rejects_outside_or_missing_input(tmp_path: Path) -> None:
    policy_path, _inputs, _results, _install = write_policy(tmp_path)
    policy = RunnerPolicy.load(policy_path)
    outside = tmp_path / "outside.msh.h5"
    outside.write_bytes(b"mesh")

    with pytest.raises(PolicyError, match="outside input roots"):
        policy.validate_input(outside)
    with pytest.raises(PolicyError, match="does not exist"):
        policy.validate_input(tmp_path / "missing.msh.h5")


def test_policy_rejects_unknown_fields_and_non_single_concurrency(tmp_path: Path) -> None:
    policy_path, _inputs, _results, _install = write_policy(tmp_path)
    payload = json.loads(policy_path.read_text(encoding="utf-8"))
    payload["unexpected"] = True
    policy_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(PolicyError, match="unknown fields"):
        RunnerPolicy.load(policy_path)

    del payload["unexpected"]
    payload["max_concurrent_jobs"] = 2
    policy_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(PolicyError, match="max_concurrent_jobs"):
        RunnerPolicy.load(policy_path)
