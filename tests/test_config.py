from __future__ import annotations

from pathlib import Path

from fluent_automation.config import DEFAULT_FLUENT_EXE, FluentConfig


def test_default_fluent_executable_uses_relative_command():
    assert Path("fluent.exe") == DEFAULT_FLUENT_EXE


def test_config_from_env_defaults_to_relative_fluent_command(tmp_path, monkeypatch):
    env_file = tmp_path / ".env.missing"
    monkeypatch.delenv("FLUENT_EXE", raising=False)

    config = FluentConfig.from_env(env_file)

    assert config.fluent_exe == Path("fluent.exe")


def test_fluent_available_accepts_executable_on_path(monkeypatch):
    import fluent_automation.config as config_module

    monkeypatch.setattr(
        config_module.shutil,
        "which",
        lambda command: r"C:\Fluent\fluent.exe" if command == "fluent.exe" else None,
    )
    config = FluentConfig(fluent_exe=Path("fluent.exe"))

    assert config.fluent_available() is True


def test_ensure_fluent_exists_rejects_missing_command(monkeypatch):
    import fluent_automation.config as config_module

    monkeypatch.setattr(config_module.shutil, "which", lambda command: None)
    config = FluentConfig(fluent_exe=Path("missing-fluent.exe"))

    try:
        config.ensure_fluent_exists()
    except FileNotFoundError as exc:
        assert "Fluent executable was not found" in str(exc)
    else:
        raise AssertionError("Missing Fluent command should raise FileNotFoundError")


def test_awp_root_is_not_inferred_from_relative_fluent_command():
    config = FluentConfig(fluent_exe=Path("fluent.exe"))

    assert config.awp_root is None


def test_awp_root_is_inferred_from_full_fluent_path():
    fluent = Path(r"D:\ANSYS Inc\v241\fluent\ntbin\win64\fluent.exe")
    config = FluentConfig(fluent_exe=fluent)

    assert config.awp_root == Path(r"D:\ANSYS Inc\v241")


def test_config_from_env_file(tmp_path, monkeypatch):
    fluent = tmp_path / "fluent.exe"
    fluent.write_text("", encoding="utf-8")
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                f"FLUENT_EXE={fluent}",
                "FLUENT_VERSION=24.1.0",
                "FLUENT_DIMENSION=2ddp",
                "FLUENT_NPROCS=2",
                "FLUENT_GUI=true",
            ]
        ),
        encoding="utf-8",
    )
    monkeypatch.delenv("FLUENT_EXE", raising=False)

    config = FluentConfig.from_env(env_file)

    assert config.fluent_exe == fluent
    assert config.dimension == "2ddp"
    assert config.processors == 2
    assert config.gui is True


def test_journal_command_uses_batch_flags():
    config = FluentConfig(fluent_exe=Path("fluent.exe"), processors=8, gui=False)

    assert config.journal_command(Path("run.jou")) == [
        "fluent.exe",
        "3ddp",
        "-g",
        "-t8",
        "-i",
        "run.jou",
    ]


def test_journal_command_supports_2d_dimension():
    config = FluentConfig(fluent_exe=Path("fluent.exe"), dimension="2ddp", processors=2, gui=False)

    assert config.journal_command(Path("run.jou"))[:4] == ["fluent.exe", "2ddp", "-g", "-t2"]
