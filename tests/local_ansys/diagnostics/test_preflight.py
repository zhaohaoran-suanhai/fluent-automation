from pathlib import Path

from fluent_automation.local_ansys.config import FluentConfig
from fluent_automation.local_ansys.diagnostics.preflight import run_preflight


def test_preflight_reports_static_runtime_configuration(tmp_path) -> None:
    fluent = tmp_path / "v241" / "fluent" / "ntbin" / "win64" / "fluent.exe"
    fluent.parent.mkdir(parents=True)
    fluent.write_bytes(b"")
    config = FluentConfig(
        fluent_exe=fluent,
        version="24.1.0",
        dimension="3ddp",
        processors=4,
        gui=False,
        license_server="configured-license-source",
    )

    report = run_preflight(
        config,
        mode="solver",
        cwd=tmp_path,
        environ={},
        level=1,
    )

    assert report.ok is True
    assert report.level == 1
    assert report.route == "pyfluent"
    assert report.fluent_exe_found is True
    assert report.awp_root_found is True
    assert report.license_environment_present is True
    assert report.launch_kwargs["mode"] == "solver"
    assert report.launch_kwargs["processor_count"] == 4
    assert "configured-license-source" not in report.to_json()


def test_preflight_rejects_missing_executable(tmp_path) -> None:
    config = FluentConfig(fluent_exe=Path("missing-fluent.exe"))

    report = run_preflight(config, mode="solver", cwd=tmp_path, environ={}, level=0)

    assert report.ok is False
    assert "fluent_executable_not_found" in report.errors


def test_preflight_rejects_unknown_mode(tmp_path) -> None:
    fluent = tmp_path / "fluent.exe"
    fluent.write_bytes(b"")
    config = FluentConfig(fluent_exe=fluent)

    report = run_preflight(config, mode="post", cwd=tmp_path, environ={}, level=1)

    assert report.ok is False
    assert "unsupported_mode:post" in report.errors
