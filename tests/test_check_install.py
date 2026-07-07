from __future__ import annotations

from scripts.check_install import missing_required_packages


def test_missing_required_packages_reports_not_installed_packages():
    versions = {
        "ansys-fluent-core": "not installed",
        "python-dotenv": "1.2.2",
        "PyYAML": "6.0.3",
        "pytest": "9.1.1",
        "ruff": "0.15.19",
    }

    assert missing_required_packages(versions) == ["ansys-fluent-core"]


def test_missing_required_packages_accepts_complete_environment():
    versions = {
        "ansys-fluent-core": "0.37.0",
        "python-dotenv": "1.2.2",
        "PyYAML": "6.0.3",
        "pytest": "9.1.1",
        "ruff": "0.15.19",
    }

    assert missing_required_packages(versions) == []
