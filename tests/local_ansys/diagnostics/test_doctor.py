from pathlib import Path

from fluent_automation.local_ansys.config import FluentConfig
from fluent_automation.local_ansys.diagnostics.doctor import run_doctor


def make_config(tmp_path: Path) -> FluentConfig:
    fluent = tmp_path / "v241" / "fluent" / "ntbin" / "win64" / "fluent.exe"
    fluent.parent.mkdir(parents=True)
    fluent.write_bytes(b"")
    return FluentConfig(fluent_exe=fluent, license_server="configured")


def test_level_one_doctor_never_calls_launch_function(tmp_path) -> None:
    called = False

    def forbidden_launch(**kwargs):
        nonlocal called
        called = True
        raise AssertionError("Level 1 must not start Fluent")

    result = run_doctor(
        config=make_config(tmp_path),
        mode="solver",
        level=1,
        cwd=tmp_path,
        environ={},
        launch_function=forbidden_launch,
    )

    assert result["ok"] is True
    assert result["preflight"]["level"] == 1
    assert result["launch"] is None
    assert called is False


def test_level_two_doctor_launches_gets_version_and_exits(tmp_path) -> None:
    class FakeSession:
        exited = False

        def get_fluent_version(self):
            return "24.1.0"

        def exit(self):
            self.exited = True

    session = FakeSession()

    result = run_doctor(
        config=make_config(tmp_path),
        mode="meshing",
        level=2,
        cwd=tmp_path,
        environ={},
        launch_function=lambda **kwargs: session,
        report_path=tmp_path / "launch_report.json",
    )

    assert result["ok"] is True
    assert result["launch"]["connected"] is True
    assert result["launch"]["fluent_version_reported"] == "24.1.0"
    assert result["launch"]["exit_confirmed"] is True
    assert session.exited is True
