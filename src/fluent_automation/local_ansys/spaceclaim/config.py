from __future__ import annotations

import os
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values


@dataclass(frozen=True)
class SpaceClaimConfig:
    executable: Path = Path("SpaceClaim.exe")
    script_api: str = "V241"
    timeout_seconds: int = 600

    def __post_init__(self) -> None:
        if not re.fullmatch(r"V[0-9]+", self.script_api):
            raise ValueError("SPACECLAIM_SCRIPT_API must match V followed by digits")
        if type(self.timeout_seconds) is not int or self.timeout_seconds <= 0:
            raise ValueError("SPACECLAIM_TIMEOUT_SECONDS must be positive")

    @classmethod
    def from_env(cls, env_file: Path | None = None) -> SpaceClaimConfig:
        explicit_env_file = env_file is not None
        selected = Path.cwd() / ".env" if env_file is None else env_file
        file_values = dotenv_values(selected) if selected.exists() else {}

        def value(name: str, default: str) -> str:
            file_value = file_values.get(name)
            if explicit_env_file and file_value is not None:
                return str(file_value)
            return os.getenv(name) or str(file_value or default)

        return cls(
            executable=Path(value("SPACECLAIM_EXE", "SpaceClaim.exe")),
            script_api=value("SPACECLAIM_SCRIPT_API", "V241"),
            timeout_seconds=int(value("SPACECLAIM_TIMEOUT_SECONDS", "600")),
        )

    def ensure_executable_allowed(self, install_roots: Sequence[Path]) -> Path:
        resolved = self.executable.resolve()
        if resolved.name.lower() != "spaceclaim.exe":
            raise FileNotFoundError(f"Not a SpaceClaim executable: {resolved}")
        if not resolved.is_file():
            raise FileNotFoundError(f"SpaceClaim executable was not found: {resolved}")
        if not any(resolved.is_relative_to(root.resolve()) for root in install_roots):
            raise PermissionError(
                f"SpaceClaim executable is outside allowed install roots: {resolved}"
            )
        return resolved
