import json

from fluent_automation.workflow.artifacts import WorkflowArtifacts
from fluent_automation.workflow.checkpoint import write_checkpoint


def test_workflow_artifacts_use_standard_layout(tmp_path) -> None:
    artifacts = WorkflowArtifacts.from_run_root(tmp_path / "run")

    assert artifacts.launch_report == tmp_path / "run" / "evidence" / "launch_report.json"
    assert artifacts.checkpoint == tmp_path / "run" / "evidence" / "checkpoint.json"
    assert artifacts.acceptance == tmp_path / "run" / "evidence" / "acceptance.json"
    assert artifacts.final_case == tmp_path / "run" / "solver" / "final.cas.h5"
    assert artifacts.final_data == tmp_path / "run" / "solver" / "final.dat.h5"


def test_write_checkpoint_records_stage_and_payload(tmp_path) -> None:
    target = tmp_path / "evidence" / "checkpoint.json"

    write_checkpoint(target, stage="mesh-check", payload={"cells": 42})

    saved = json.loads(target.read_text(encoding="utf-8"))
    assert saved["stage"] == "mesh-check"
    assert saved["payload"] == {"cells": 42}
    assert saved["updated_at"]
