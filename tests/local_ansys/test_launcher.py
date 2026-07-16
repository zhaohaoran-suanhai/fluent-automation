import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from fluent_automation.local_ansys.config import FluentConfig
from fluent_automation.local_ansys.errors import (
    FluentLaunchError,
    JobExecutionError,
    JobStage,
    LaunchStage,
)
from fluent_automation.local_ansys.launcher import (
    apply_runtime_environment,
    build_launch_kwargs,
    close_fluent_session,
    launch_fluent_session,
)
from fluent_automation.local_ansys.reports import LaunchReport


def make_config(tmp_path: Path) -> FluentConfig:
    fluent = tmp_path / "v241" / "fluent" / "ntbin" / "win64" / "fluent.exe"
    fluent.parent.mkdir(parents=True)
    fluent.write_bytes(b"")
    return FluentConfig(
        fluent_exe=fluent,
        version="24.1.0",
        dimension="3ddp",
        processors=4,
        gui=False,
        license_server="configured-license-source",
    )


def test_build_launch_kwargs_supports_solver_and_meshing(tmp_path) -> None:
    config = make_config(tmp_path)

    solver = build_launch_kwargs(config, mode="solver", cwd=tmp_path)
    meshing = build_launch_kwargs(config, mode="meshing", cwd=tmp_path)

    assert solver["mode"] == "solver"
    assert solver["dimension"] == 3
    assert solver["precision"] == "double"
    assert solver["processor_count"] == 4
    assert solver["start_timeout"] == 60
    assert meshing["mode"] == "meshing"


def test_build_launch_kwargs_accepts_explicit_nonstandard_options(tmp_path) -> None:
    config = make_config(tmp_path)

    kwargs = build_launch_kwargs(
        config,
        mode="solver",
        cwd=tmp_path,
        extra_launch_kwargs={"start_transcript": True, "cleanup_on_exit": True},
    )

    assert kwargs["start_transcript"] is True
    assert kwargs["cleanup_on_exit"] is True


def test_apply_runtime_environment_preserves_existing_license_source(tmp_path) -> None:
    config = make_config(tmp_path)
    environ = {"ANSYSLMD_LICENSE_FILE": "already-configured"}

    applied = apply_runtime_environment(config, environ)

    assert environ["ANSYSLMD_LICENSE_FILE"] == "already-configured"
    assert environ["AWP_ROOT241"] == str(config.awp_root)
    assert applied["license_environment_present"] is True


def test_launch_session_returns_connected_report_without_real_fluent(tmp_path) -> None:
    config = make_config(tmp_path)
    captured = {}

    def fake_launch(**kwargs):
        captured.update(kwargs)
        return SimpleNamespace(get_fluent_version=lambda: "24.1.0")

    session, report = launch_fluent_session(
        config=config,
        mode="solver",
        cwd=tmp_path,
        environ={},
        launch_function=fake_launch,
    )

    assert session.get_fluent_version() == "24.1.0"
    assert report.connected is True
    assert report.fluent_version_reported == "24.1.0"
    assert report.failure_stage is None
    assert captured["mode"] == "solver"


def test_launch_session_writes_failure_report(tmp_path) -> None:
    config = make_config(tmp_path)
    output = tmp_path / "launch_report.json"

    def fail_launch(**kwargs):
        raise RuntimeError("Cannot initialize ANSYS Licensing context")

    with pytest.raises(FluentLaunchError) as captured:
        launch_fluent_session(
            config=config,
            mode="solver",
            cwd=tmp_path,
            environ={},
            launch_function=fail_launch,
            report_path=output,
        )

    assert captured.value.report.failure_stage is LaunchStage.LICENSING
    assert output.exists()
    assert "configured-license-source" not in output.read_text(encoding="utf-8")


def test_launch_session_classifies_missing_executable_and_writes_report(tmp_path) -> None:
    output = tmp_path / "launch_report.json"
    config = FluentConfig(fluent_exe=tmp_path / "missing-fluent.exe")

    with pytest.raises(FluentLaunchError) as captured:
        launch_fluent_session(
            config=config,
            mode="solver",
            cwd=tmp_path,
            environ={},
            launch_function=lambda **kwargs: None,
            report_path=output,
        )

    assert captured.value.report.failure_stage is LaunchStage.CONFIGURATION
    assert output.exists()


def test_close_session_updates_exit_state_and_rewrites_report(tmp_path) -> None:
    class FakeSession:
        exited = False

        def exit(self):
            self.exited = True

    session = FakeSession()
    report = LaunchReport(connected=True)
    output = tmp_path / "launch_report.json"

    close_fluent_session(session, report, report_path=output)

    assert session.exited is True
    assert report.exit_requested is True
    assert report.exit_confirmed is True
    assert '"exit_confirmed": true' in output.read_text(encoding="utf-8")


def test_close_session_classifies_exit_failure_and_rewrites_report(tmp_path) -> None:
    class FailingSession:
        def exit(self):
            raise RuntimeError("Fluent did not exit")

    report = LaunchReport(process_started=True, connected=True)
    output = tmp_path / "launch_report.json"

    with pytest.raises(JobExecutionError) as captured:
        close_fluent_session(FailingSession(), report, report_path=output)

    payload = json.loads(output.read_text(encoding="utf-8"))
    assert captured.value.stage is JobStage.PROCESS_CLEANUP
    assert payload["exit_requested"] is True
    assert payload["exit_confirmed"] is False
    assert payload["error_type"] == "RuntimeError"


def test_launch_report_write_failure_closes_session_and_is_artifact_error(
    monkeypatch, tmp_path
) -> None:
    config = make_config(tmp_path)

    class FakeSession:
        exited = False

        def get_fluent_version(self):
            return "24.1.0"

        def exit(self):
            self.exited = True

    session = FakeSession()
    monkeypatch.setattr(
        LaunchReport,
        "write",
        lambda self, path: (_ for _ in ()).throw(OSError("report write failed")),
    )

    with pytest.raises(JobExecutionError) as captured:
        launch_fluent_session(
            config=config,
            mode="solver",
            cwd=tmp_path,
            environ={},
            launch_function=lambda **kwargs: session,
            report_path=tmp_path / "launch_report.json",
        )

    assert captured.value.stage is JobStage.ARTIFACT_VALIDATION
    assert session.exited is True


def test_close_report_write_failure_is_artifact_error(monkeypatch, tmp_path) -> None:
    session = SimpleNamespace(exit=lambda: None)
    report = LaunchReport(process_started=True, connected=True)
    monkeypatch.setattr(
        LaunchReport,
        "write",
        lambda self, path: (_ for _ in ()).throw(OSError("report write failed")),
    )

    with pytest.raises(JobExecutionError) as captured:
        close_fluent_session(
            session,
            report,
            report_path=tmp_path / "launch_report.json",
        )

    assert captured.value.stage is JobStage.ARTIFACT_VALIDATION


def test_failure_report_write_error_does_not_replace_launch_failure(
    monkeypatch, tmp_path
) -> None:
    config = make_config(tmp_path)
    monkeypatch.setattr(
        LaunchReport,
        "write",
        lambda self, path: (_ for _ in ()).throw(OSError("report write failed")),
    )

    with pytest.raises(FluentLaunchError) as captured:
        launch_fluent_session(
            config=config,
            mode="solver",
            cwd=tmp_path,
            environ={},
            launch_function=lambda **kwargs: (_ for _ in ()).throw(
                RuntimeError("Cannot initialize ANSYS Licensing context")
            ),
            report_path=tmp_path / "launch_report.json",
        )

    assert captured.value.report.failure_stage is LaunchStage.LICENSING


def test_close_preserves_cleanup_failure_when_report_write_also_fails(
    monkeypatch, tmp_path
) -> None:
    report = LaunchReport(process_started=True, connected=True)
    monkeypatch.setattr(
        LaunchReport,
        "write",
        lambda self, path: (_ for _ in ()).throw(OSError("report write failed")),
    )

    with pytest.raises(JobExecutionError) as captured:
        close_fluent_session(
            SimpleNamespace(
                exit=lambda: (_ for _ in ()).throw(RuntimeError("exit failed"))
            ),
            report,
            report_path=tmp_path / "launch_report.json",
        )

    assert captured.value.stage is JobStage.PROCESS_CLEANUP
