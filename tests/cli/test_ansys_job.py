from pathlib import Path

from fluent_automation.cli import ansys_job


def test_cli_builds_catalog_and_injects_it(monkeypatch, tmp_path: Path) -> None:
    registry = object()
    captured = {}
    monkeypatch.setattr(ansys_job, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(ansys_job, "build_workflow_registry", lambda: registry)

    def fake_run(job_path, policy_path, injected_registry):
        captured.update(
            job_path=job_path,
            policy_path=policy_path,
            registry=injected_registry,
        )
        return 0

    monkeypatch.setattr(ansys_job, "run_job", fake_run)

    code = ansys_job.main(["--job", str(tmp_path / "job.json")])

    assert code == 0
    assert captured["registry"] is registry
    assert captured["policy_path"] == tmp_path / "config" / "ansys-runner.local.json"
