from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values

DEFAULT_FLUENT_EXE = Path("fluent.exe")
DEFAULT_FLUENT_VERSION = "24.1.0"


def _as_bool(value: str | bool | None, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


@dataclass(frozen=True)
class FluentConfig:
    fluent_exe: Path = DEFAULT_FLUENT_EXE
    version: str = DEFAULT_FLUENT_VERSION
    dimension: str = "3ddp"
    processors: int = 4
    gui: bool = False
    license_server: str | None = None

    @classmethod
    def from_env(cls, env_file: Path | None = None) -> FluentConfig:
        explicit_env_file = env_file is not None
        if env_file is None:
            env_file = Path.cwd() / ".env"
        file_values = dotenv_values(env_file) if env_file.exists() else {}

        def value(name: str, default: str | None = None) -> str | None:
            file_value = file_values.get(name)
            if explicit_env_file and file_value is not None:
                return file_value
            return os.getenv(name) or file_value or default

        return cls(
            fluent_exe=Path(value("FLUENT_EXE", str(DEFAULT_FLUENT_EXE)) or ""),
            version=value("FLUENT_VERSION", DEFAULT_FLUENT_VERSION) or "",
            dimension=value("FLUENT_DIMENSION", "3ddp") or "",
            processors=int(value("FLUENT_NPROCS", "4") or "4"),
            gui=_as_bool(value("FLUENT_GUI"), default=False),
            license_server=(
                value("FLUENT_LICENSE_SERVER")
                or value("ANSYSLMD_LICENSE_FILE")
                or None
            ),
        )

    @property
    def awp_root(self) -> Path | None:
        if self.fluent_exe.name.lower() != "fluent.exe" or len(self.fluent_exe.parents) < 4:
            return None
        return self.fluent_exe.parents[3]

    def fluent_available(self) -> bool:
        return self.fluent_exe.exists() or shutil.which(str(self.fluent_exe)) is not None

    def ensure_fluent_exists(self) -> None:
        if not self.fluent_available():
            raise FileNotFoundError(
                f"Fluent executable was not found: {self.fluent_exe}. "
                "Update FLUENT_EXE in .env if Fluent is installed elsewhere."
            )
