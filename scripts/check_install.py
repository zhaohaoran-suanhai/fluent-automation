from __future__ import annotations

import importlib.metadata
import sys

from fluent_automation.local_ansys.config import FluentConfig

CHECKED_PACKAGES = (
    "ansys-fluent-core",
    "python-dotenv",
    "PyYAML",
    "pytest",
    "ruff",
)


def package_versions(packages: tuple[str, ...] = CHECKED_PACKAGES) -> dict[str, str]:
    versions = {}
    for package in packages:
        try:
            version = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            version = "not installed"
        versions[package] = version
    return versions


def missing_required_packages(versions: dict[str, str]) -> list[str]:
    return [package for package, version in versions.items() if version == "not installed"]


def main() -> int:
    config = FluentConfig.from_env()
    print(f"Python: {sys.version.split()[0]}")
    print(f"Python executable: {sys.executable}")
    print(f"Fluent executable: {config.fluent_exe}")
    print(f"Fluent available: {config.fluent_available()}")
    print(f"AWP root inferred: {config.awp_root or 'not inferred'}")

    versions = package_versions()
    for package, version in versions.items():
        print(f"{package}: {version}")

    missing_packages = missing_required_packages(versions)
    if missing_packages:
        print(
            "Missing packages: "
            + ", ".join(missing_packages)
            + ". Run: python -m pip install -r requirements-dev.txt"
        )

    return 0 if config.fluent_available() and not missing_packages else 1


if __name__ == "__main__":
    raise SystemExit(main())
