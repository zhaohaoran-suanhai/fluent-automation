from __future__ import annotations

import ast
from pathlib import Path


def imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
    return modules


def test_local_ansys_package_exists_and_has_no_case_dependencies() -> None:
    root = Path("src/fluent_automation/local_ansys")
    assert root.is_dir()
    offenders: dict[str, list[str]] = {}
    for path in root.rglob("*.py"):
        forbidden = sorted(
            module
            for module in imported_modules(path)
            if module.startswith("fluent_automation.cases")
            or module == "fluent_automation.workflow_catalog"
        )
        if forbidden:
            offenders[path.as_posix()] = forbidden
    assert offenders == {}


def test_legacy_package_routes_are_absent() -> None:
    package_root = Path("src/fluent_automation")
    legacy_packages = {"runtime", "workflow", "workflows"}

    assert {
        name for name in legacy_packages if (package_root / name).exists()
    } == set()
    assert not (package_root / "config.py").exists()
    assert not (package_root / "launch_pyfluent.py").exists()


def test_each_python_package_directory_has_a_readme() -> None:
    package_root = Path("src/fluent_automation")
    package_directories = {
        path.parent for path in package_root.rglob("__init__.py")
    }

    missing = sorted(
        path.as_posix()
        for path in package_directories
        if not (path / "README.md").is_file()
    )

    assert missing == []


def test_production_code_does_not_import_legacy_package_routes() -> None:
    roots = [Path("src"), Path("examples"), Path("scripts")]
    prefixes = (
        "fluent_automation.runtime",
        "fluent_automation.workflow",
        "fluent_automation.workflows",
    )
    offenders: dict[str, list[str]] = {}

    for root in roots:
        for path in root.rglob("*.py"):
            forbidden = sorted(
                module
                for module in imported_modules(path)
                if module.startswith(prefixes)
                and module != "fluent_automation.workflow_catalog"
            )
            if forbidden:
                offenders[path.as_posix()] = forbidden

    assert offenders == {}


def test_registered_workflows_do_not_use_the_repository_as_fluent_cwd() -> None:
    paths = [
        *Path("src/fluent_automation/cases").rglob("*.py"),
        Path("src/fluent_automation/local_ansys/diagnostics/registration.py"),
    ]
    offenders = [
        path.as_posix()
        for path in paths
        if "cwd=Path.cwd()" in path.read_text(encoding="utf-8")
    ]

    assert offenders == []


def test_cases_do_not_launch_ansys_processes() -> None:
    forbidden = ("import subprocess", "os.system", "SpaceClaim.exe")
    offenders = [
        path.as_posix()
        for path in Path("src/fluent_automation/cases").rglob("*.py")
        if any(token in path.read_text(encoding="utf-8") for token in forbidden)
    ]

    assert offenders == []


def test_spaceclaim_route_does_not_modify_license_configuration() -> None:
    roots = (
        Path("src/fluent_automation/local_ansys/spaceclaim"),
        Path("src/fluent_automation/cases/batterie_heat_exchanger"),
    )
    forbidden = (
        "ansyslmd.ini",
        "Licensing Settings",
        "CheckLicense",
        "ANSYSLMD_LICENSE_FILE",
    )
    offenders = []
    for root in roots:
        for path in root.rglob("*.py"):
            if any(token in path.read_text(encoding="utf-8") for token in forbidden):
                offenders.append(path.as_posix())

    assert offenders == []
