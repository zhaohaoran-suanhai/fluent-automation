from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

from examples.steadytest_001.steadytest_001 import (
    DEFAULT_CGNS_PATH,
    DEFAULT_OUTPUT_ROOT,
    STEADYTEST_CGNS_ENV,
    create_validation_run,
    default_cgns_path,
    validation_config,
)
from fluent_automation.cgns import build_cgns_mesh_import_journal
from fluent_automation.config import FluentConfig
from fluent_automation.transcript import inspect_validation_transcript


def test_build_cgns_mesh_import_journal_reads_cgns_and_checks_mesh():
    journal = build_cgns_mesh_import_journal(
        Path(r"C:\cases\ANSYS_steadytest_001.cgns"),
        Path(r"examples\results\steadytest_001\run\validate.trn"),
    )

    assert '/file/start-transcript "' in journal
    assert '/file/import/cgns/mesh "C:/cases/ANSYS_steadytest_001.cgns"' in journal
    assert "/mesh/check" in journal
    assert "/mesh/quality" in journal
    assert "/exit yes" not in journal


def test_common_cgns_module_does_not_own_steadytest_defaults():
    import fluent_automation.cgns as cgns

    assert not hasattr(cgns, "DEFAULT_CGNS_PATH")
    assert not hasattr(cgns, "DEFAULT_OUTPUT_ROOT")
    assert not hasattr(cgns, "JOURNAL_NAME")


def test_steadytest_case_owns_relative_defaults():
    assert Path("examples/steadytest_001/input/ANSYS_steadytest_001.cgns") == DEFAULT_CGNS_PATH
    assert Path("examples/results/steadytest_001") == DEFAULT_OUTPUT_ROOT


def test_default_cgns_path_uses_environment_override(monkeypatch, tmp_path):
    cgns = tmp_path / "ANSYS_steadytest_001.cgns"
    monkeypatch.setenv(STEADYTEST_CGNS_ENV, str(cgns))

    assert default_cgns_path() == cgns


def test_create_validation_run_dry_run_writes_artifacts_without_running_fluent(tmp_path):
    cgns = tmp_path / "ANSYS_steadytest_001.cgns"
    cgns.write_text("placeholder", encoding="utf-8")
    fluent = tmp_path / "fluent.exe"
    fluent.write_text("", encoding="utf-8")

    def fail_if_called(*args, **kwargs):
        raise AssertionError("Fluent runner should not be called during dry-run")

    run = create_validation_run(
        cgns_path=cgns,
        output_root=tmp_path / "results",
        timestamp="20260706_120000",
        config=FluentConfig(fluent_exe=fluent, dimension="3ddp", processors=2, gui=False),
        dry_run=True,
        runner=fail_if_called,
    )

    assert run.return_code == 0
    assert run.journal_path.exists()
    assert run.summary_path.exists()
    assert run.transcript_path == (
        tmp_path / "results" / "20260706_120000" / "validate_steadytest_001.trn"
    )

    journal = run.journal_path.read_text(encoding="utf-8")
    cgns_path = str(cgns.resolve()).replace("\\", "/")
    transcript_path = str(run.transcript_path.resolve()).replace("\\", "/")
    assert f'/file/import/cgns/mesh "{cgns_path}"' in journal
    assert f'/file/start-transcript "{transcript_path}"' in journal

    summary = json.loads(run.summary_path.read_text(encoding="utf-8"))
    assert summary["dry_run"] is True
    assert summary["return_code"] == 0
    assert summary["journal"] == str(run.journal_path)
    assert summary["transcript"] == str(run.transcript_path)


def test_create_validation_run_dry_run_allows_missing_default_input(tmp_path):
    fluent = tmp_path / "fluent.exe"
    fluent.write_text("", encoding="utf-8")

    run = create_validation_run(
        cgns_path=tmp_path / "missing.cgns",
        output_root=tmp_path / "results",
        timestamp="20260706_120000",
        config=FluentConfig(fluent_exe=fluent),
        dry_run=True,
    )

    assert run.return_code == 0
    assert run.journal_path.exists()


def test_create_validation_run_requires_input_for_real_fluent_run(tmp_path):
    fluent = tmp_path / "fluent.exe"
    fluent.write_text("", encoding="utf-8")

    try:
        create_validation_run(
            cgns_path=tmp_path / "missing.cgns",
            output_root=tmp_path / "results",
            timestamp="20260706_120000",
            config=FluentConfig(fluent_exe=fluent),
            dry_run=False,
        )
    except FileNotFoundError as exc:
        assert "CGNS file was not found" in str(exc)
    else:
        raise AssertionError("Missing CGNS input should fail real validation runs")


def test_create_validation_run_uses_unified_runtime_session_runner(tmp_path):
    cgns = tmp_path / "ANSYS_steadytest_001.cgns"
    cgns.write_text("placeholder", encoding="utf-8")
    calls: list[tuple[Path, Path | None]] = []
    result_root = tmp_path / "results"
    transcript = result_root / "20260706_120000" / "validate_steadytest_001.trn"

    def runtime_runner(journal, config, *, report_path=None):
        calls.append((journal, report_path))
        transcript.write_text(
            "\n".join(
                [
                    '> /file/import/cgns/mesh "mesh.cgns"',
                    "> /mesh/check",
                    "Checking mesh...",
                    "> /mesh/quality",
                    "Mesh Quality:",
                ]
            ),
            encoding="utf-8",
        )
        return 0

    run = create_validation_run(
        cgns_path=cgns,
        output_root=result_root,
        timestamp="20260706_120000",
        config=FluentConfig(),
        runner=runtime_runner,
    )

    assert calls == [(run.journal_path, run.result_dir / "launch_report.json")]
    assert run.command[:3] == ["fluent_automation.runtime", "solver", "read-journal"]
    assert "fluent.exe" not in " ".join(run.command).lower()


def test_inspect_transcript_rejects_journal_execution_errors(tmp_path):
    transcript = tmp_path / "failed.trn"
    transcript.write_text(
        "\n".join(
            [
                '> /file/read-case "mesh.cgns"',
                "Error: Null Domain Pointer",
                "Warning: An error or interrupt occurred while reading the journal file.",
            ]
        ),
        encoding="utf-8",
    )

    inspection = inspect_validation_transcript(transcript)

    assert inspection.validation_ok is False
    assert "Error:" in inspection.failure_markers
    assert "Warning: An error or interrupt occurred" in inspection.failure_markers


def test_inspect_transcript_accepts_completed_mesh_checks_with_quality_warning(tmp_path):
    transcript = tmp_path / "passed.trn"
    transcript.write_text(
        "\n".join(
            [
                '> /file/import/cgns/mesh "mesh.cgns"',
                "> /mesh/check",
                "Checking mesh............................",
                "Done.",
                "> /mesh/quality",
                "Mesh Quality:",
                "Warning: minimum Orthogonal Quality below 0.01.",
                "> /file/stop-transcript",
            ]
        ),
        encoding="utf-8",
    )

    inspection = inspect_validation_transcript(transcript)

    assert inspection.validation_ok is True
    assert inspection.failure_markers == []


def test_validation_config_defaults_to_single_processor_for_safe_import():
    base_config = FluentConfig(fluent_exe=Path("fluent.exe"), processors=4)

    config = validation_config(base_config)

    assert config.processors == 1
    assert config.dimension == "3ddp"


def test_validation_config_accepts_processor_override():
    base_config = FluentConfig(fluent_exe=Path("fluent.exe"), processors=4)

    config = validation_config(base_config, processors=2, gui=True)

    assert config.processors == 2
    assert config.gui is True


def test_legacy_script_is_thin_compatibility_entrypoint():
    import examples.steadytest_001.steadytest_001 as steadytest
    import scripts.run_cgns_validation as legacy

    assert legacy.main is steadytest.main
    assert not hasattr(legacy, "DEFAULT_CGNS_PATH")
    assert not hasattr(legacy, "create_validation_run")


def test_old_cgns_validation_module_is_removed():
    assert importlib.util.find_spec("fluent_automation.cgns_validation") is None


def test_direct_scripts_support_dry_run_from_repository_root(tmp_path):
    cgns = tmp_path / "ANSYS_steadytest_001.cgns"
    cgns.write_text("placeholder", encoding="utf-8")

    commands = [
        [
            sys.executable,
            "scripts/run_cgns_validation.py",
            "--dry-run",
            "--cgns",
            str(cgns),
            "--output-root",
            str(tmp_path / "legacy-results"),
        ],
        [
            sys.executable,
            "examples/steadytest_001/run_validation.py",
            "--dry-run",
            "--cgns",
            str(cgns),
            "--output-root",
            str(tmp_path / "case-results"),
        ],
    ]

    for command in commands:
        completed = subprocess.run(command, check=False, capture_output=True, text=True)

        assert completed.returncode == 0, completed.stderr
        summary = json.loads(completed.stdout)
        assert summary["dry_run"] is True
        assert summary["return_code"] == 0
