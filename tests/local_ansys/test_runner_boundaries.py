from pathlib import Path


def test_runner_does_not_import_catalog_or_cases() -> None:
    source = Path("src/fluent_automation/local_ansys/runner.py").read_text(
        encoding="utf-8"
    )

    assert "workflow_catalog" not in source
    assert "fluent_automation.cases" not in source
    assert "build_builtin_registry" not in source
