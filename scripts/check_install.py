from __future__ import annotations

import importlib.metadata
import sys

from fluent_automation.config import FluentConfig


def main() -> int:
    config = FluentConfig.from_env()
    print(f"Python: {sys.version.split()[0]}")
    print(f"Python executable: {sys.executable}")
    print(f"Fluent executable: {config.fluent_exe}")
    print(f"Fluent exists: {config.fluent_exe.exists()}")
    print(f"AWP root inferred: {config.awp_root}")

    for package in ["ansys-fluent-core", "python-dotenv", "PyYAML", "pytest", "ruff"]:
        try:
            version = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            version = "not installed"
        print(f"{package}: {version}")

    return 0 if config.fluent_exe.exists() else 1


if __name__ == "__main__":
    raise SystemExit(main())
