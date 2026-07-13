import json
import subprocess
from pathlib import Path

import pytest

from fluent_automation.local_ansys.errors import JobExecutionError, JobStage
from fluent_automation.local_ansys.spaceclaim.config import SpaceClaimConfig
from fluent_automation.local_ansys.spaceclaim.launcher import (
    build_spaceclaim_command,
    launch_spaceclaim_script,
)


def make_layout(tmp_path: Path) -> tuple[SpaceClaimConfig, Path, Path, Path, Path]:
    install_root = tmp_path / "ANSYS Inc"
    executable = install_root / "v241" / "scdm" / "SpaceClaim.exe"
    executable.parent.mkdir(parents=True)
    executable.write_bytes(b"")
    scripts_root = tmp_path / "trusted scripts"
    scripts_root.mkdir()
    script = scripts_root / "doctor.py"
    script.write_text("# trusted", encoding="utf-8")
    run_root = tmp_path / "results" / "含 空格"
    run_root.mkdir(parents=True)
    output = run_root / "logs" / "script output.log"
    output.parent.mkdir()
    report = run_root / "evidence" / "launch report.json"
    report.parent.mkdir()
    return SpaceClaimConfig(executable=executable), install_root, scripts_root, script, run_root


def test_build_command_uses_fixed_headless_argument_vector(tmp_path: Path) -> None:
    config, _install_root, _scripts_root, script, run_root = make_layout(tmp_path)
    output = run_root / "logs" / "script output.log"

    command = build_spaceclaim_command(config, script, output)

    assert command == [
        str(config.executable),
        f"/RunScript={script}",
        "/ScriptAPI=V241",
        f"/ScriptOutput={output}",
        "/Headless=True",
        "/ExitAfterScript=True",
        "/Splash=False",
        "/UseCurrentDirectory=True",
    ]


def test_launch_runs_without_shell_and_writes_report(tmp_path: Path) -> None:
    config, install_root, scripts_root, script, run_root = make_layout(tmp_path)
    output = run_root / "logs" / "script output.log"
    report_path = run_root / "evidence" / "launch report.json"
    captured: dict[str, object] = {}

    def fake_run(command, **kwargs):
        captured["command"] = command
        captured.update(kwargs)
        output.write_text("script complete", encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, "stdout", "")

    report = launch_spaceclaim_script(
        config=config,
        script_path=script,
        run_root=run_root,
        script_output=output,
        report_path=report_path,
        install_roots=(install_root,),
        script_roots=(scripts_root,),
        run_function=fake_run,
    )

    assert captured["cwd"] == run_root
    assert captured["timeout"] == 600
    assert captured["capture_output"] is True
    assert captured["text"] is True
    assert captured["encoding"] == "utf-8"
    assert captured["errors"] == "replace"
    assert captured["check"] is False
    assert "shell" not in captured
    assert report.return_code == 0
    assert report.exit_confirmed is True
    payload = json.loads(report_path.read_text(encoding="utf-8"))
    assert payload["route"] == "spaceclaim-command-line"
    assert payload["return_code"] == 0


def test_launch_writes_fallback_script_log_when_spaceclaim_creates_none(
    tmp_path: Path,
) -> None:
    config, install_root, scripts_root, script, run_root = make_layout(tmp_path)
    output = run_root / "logs" / "native-script-output.log"

    def fake_run(command, **kwargs):
        return subprocess.CompletedProcess(command, 0, "captured stdout", "")

    launch_spaceclaim_script(
        config=config,
        script_path=script,
        run_root=run_root,
        script_output=output,
        report_path=run_root / "evidence" / "launch report.json",
        install_roots=(install_root,),
        script_roots=(scripts_root,),
        run_function=fake_run,
    )

    assert output.is_file()
    assert "native /ScriptOutput was not created" in output.read_text(encoding="utf-8")
    assert "captured stdout" in output.read_text(encoding="utf-8")


def test_launch_rejects_script_outside_trusted_script_roots(tmp_path: Path) -> None:
    config, install_root, scripts_root, _script, run_root = make_layout(tmp_path)
    untrusted = tmp_path / "untrusted.py"
    untrusted.write_text("# no", encoding="utf-8")

    with pytest.raises(JobExecutionError) as captured:
        launch_spaceclaim_script(
            config=config,
            script_path=untrusted,
            run_root=run_root,
            script_output=run_root / "logs" / "script.log",
            report_path=run_root / "evidence" / "launch.json",
            install_roots=(install_root,),
            script_roots=(scripts_root,),
            run_function=lambda command, **kwargs: None,
        )

    assert captured.value.stage is JobStage.PROCESS_START


def test_launch_classifies_nonzero_script_exit(tmp_path: Path) -> None:
    config, install_root, scripts_root, script, run_root = make_layout(tmp_path)
    report_path = run_root / "evidence" / "launch report.json"

    def failed(command, **kwargs):
        return subprocess.CompletedProcess(command, 17, "", "geometry script failed")

    with pytest.raises(JobExecutionError) as captured:
        launch_spaceclaim_script(
            config=config,
            script_path=script,
            run_root=run_root,
            script_output=run_root / "logs" / "script.log",
            report_path=report_path,
            install_roots=(install_root,),
            script_roots=(scripts_root,),
            run_function=failed,
        )

    assert captured.value.stage is JobStage.MESH_OR_GEOMETRY
    assert json.loads(report_path.read_text(encoding="utf-8"))["return_code"] == 17


def test_launch_classifies_timeout_and_writes_report(tmp_path: Path) -> None:
    config, install_root, scripts_root, script, run_root = make_layout(tmp_path)
    report_path = run_root / "evidence" / "launch report.json"

    def timed_out(command, **kwargs):
        raise subprocess.TimeoutExpired(command, kwargs["timeout"], output="partial")

    with pytest.raises(JobExecutionError) as captured:
        launch_spaceclaim_script(
            config=config,
            script_path=script,
            run_root=run_root,
            script_output=run_root / "logs" / "script.log",
            report_path=report_path,
            install_roots=(install_root,),
            script_roots=(scripts_root,),
            run_function=timed_out,
        )

    assert captured.value.stage is JobStage.PROCESS_START
    payload = json.loads(report_path.read_text(encoding="utf-8"))
    assert payload["error_type"] == "TimeoutExpired"
    assert payload["exit_confirmed"] is False
