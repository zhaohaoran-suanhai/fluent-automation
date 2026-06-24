from __future__ import annotations

from pathlib import Path

from fluent_automation.config import FluentConfig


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
