from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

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

    @classmethod
    def from_env(cls, env_file: Path | None = None) -> FluentConfig:
        if env_file is None:
            env_file = Path.cwd() / ".env"
        if env_file.exists():
            load_dotenv(env_file)

        return cls(
            fluent_exe=Path(os.getenv("FLUENT_EXE", str(DEFAULT_FLUENT_EXE))),
            version=os.getenv("FLUENT_VERSION", DEFAULT_FLUENT_VERSION),
            dimension=os.getenv("FLUENT_DIMENSION", "3ddp"),
            processors=int(os.getenv("FLUENT_NPROCS", "4")),
            gui=_as_bool(os.getenv("FLUENT_GUI"), default=False),
        )

    @property
    def awp_root(self) -> Path | None:
        # fluent.exe lives under <AWP_ROOT>\fluent\ntbin\win64\fluent.exe.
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

    def journal_command(self, journal: Path) -> list[str]:
        cmd = [str(self.fluent_exe), self.dimension]
        if not self.gui:
            cmd.append("-g")
        cmd.extend([f"-t{self.processors}", "-i", str(journal)])
        return cmd
