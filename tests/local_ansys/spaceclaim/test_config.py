from pathlib import Path

import pytest

from fluent_automation.local_ansys.spaceclaim.config import SpaceClaimConfig


def make_executable(tmp_path: Path) -> Path:
    executable = tmp_path / "ANSYS Inc" / "v241" / "scdm" / "SpaceClaim.exe"
    executable.parent.mkdir(parents=True)
    executable.write_bytes(b"")
    return executable


def test_from_explicit_env_file_prefers_file(tmp_path: Path, monkeypatch) -> None:
    executable = make_executable(tmp_path)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            (
                f"SPACECLAIM_EXE={executable}",
                "SPACECLAIM_SCRIPT_API=V241",
                "SPACECLAIM_TIMEOUT_SECONDS=321",
            )
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("SPACECLAIM_EXE", "ignored.exe")

    config = SpaceClaimConfig.from_env(env_file)

    assert config.executable == executable
    assert config.script_api == "V241"
    assert config.timeout_seconds == 321


def test_defaults_are_v241_and_ten_minutes(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("SPACECLAIM_EXE", raising=False)
    monkeypatch.delenv("SPACECLAIM_SCRIPT_API", raising=False)
    monkeypatch.delenv("SPACECLAIM_TIMEOUT_SECONDS", raising=False)

    config = SpaceClaimConfig.from_env(tmp_path / "missing.env")

    assert config.executable == Path("SpaceClaim.exe")
    assert config.script_api == "V241"
    assert config.timeout_seconds == 600


def test_ensure_executable_allowed_accepts_installed_spaceclaim(tmp_path: Path) -> None:
    executable = make_executable(tmp_path)
    install_root = tmp_path / "ANSYS Inc"

    resolved = SpaceClaimConfig(executable=executable).ensure_executable_allowed(
        (install_root,)
    )

    assert resolved == executable.resolve()


@pytest.mark.parametrize(
    "config",
    (
        SpaceClaimConfig(executable=Path("missing") / "SpaceClaim.exe"),
        SpaceClaimConfig(executable=Path("not-spaceclaim.exe")),
    ),
)
def test_ensure_executable_allowed_rejects_missing_or_wrong_name(
    tmp_path: Path, config: SpaceClaimConfig
) -> None:
    with pytest.raises(FileNotFoundError):
        config.ensure_executable_allowed((tmp_path,))


def test_ensure_executable_allowed_rejects_outside_install_roots(tmp_path: Path) -> None:
    executable = make_executable(tmp_path)
    other_root = tmp_path / "other-root"
    other_root.mkdir()

    with pytest.raises(PermissionError, match="outside allowed install roots"):
        SpaceClaimConfig(executable=executable).ensure_executable_allowed((other_root,))


@pytest.mark.parametrize(
    ("script_api", "timeout_seconds"),
    (("241", 600), ("V24.1", 600), ("V241", 0), ("V241", -1)),
)
def test_reject_invalid_api_or_timeout(script_api: str, timeout_seconds: int) -> None:
    with pytest.raises(ValueError):
        SpaceClaimConfig(script_api=script_api, timeout_seconds=timeout_seconds)
