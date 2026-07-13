from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from fluent_automation.cases.cgns_validation.workflow import (
    run_cgns_validation,
    validate_cgns_input,
)
from fluent_automation.cgns import build_cgns_mesh_import_journal
from fluent_automation.local_ansys.config import FluentConfig
from fluent_automation.transcript import inspect_validation_transcript


def test_build_cgns_mesh_import_journal_reads_cgns_and_checks_mesh() -> None:
    journal = build_cgns_mesh_import_journal(
        Path("C:/cases/mesh.cgns"),
        Path("results/validate.trn"),
    )

    assert '/file/import/cgns/mesh "C:/cases/mesh.cgns"' in journal
    assert "/mesh/check" in journal
    assert "/mesh/quality" in journal
    assert "/exit yes" not in journal


def test_validate_cgns_input_requires_existing_cgns_file(tmp_path: Path) -> None:
    cgns = tmp_path / "mesh.cgns"
    cgns.touch()

    validate_cgns_input(cgns)

    with pytest.raises(ValueError, match=".cgns"):
        validate_cgns_input(tmp_path / "mesh.msh.h5")
    with pytest.raises(FileNotFoundError):
        validate_cgns_input(tmp_path / "missing.cgns")


def test_run_cgns_validation_uses_canonical_launcher_and_writes_evidence(
    monkeypatch, tmp_path: Path
) -> None:
    cgns = tmp_path / "mesh.cgns"
    cgns.touch()
    run_root = tmp_path / "run"
    (run_root / "artifacts").mkdir(parents=True)
    (run_root / "evidence").mkdir()
    transcript = run_root / "evidence" / "validate-cgns.trn"
    calls: list[str] = []
    launch_kwargs: dict[str, object] = {}

    class Session:
        def execute_tui(self, command: str) -> None:
            calls.append(command)
            transcript.write_text(
                "\n".join(
                    [
                        '> /file/import/cgns/mesh "mesh.cgns"',
                        "> /mesh/check",
                        "Checking mesh...",
                        "> /mesh/quality",
                        "Mesh Quality:",
                        "> /file/stop-transcript",
                    ]
                ),
                encoding="utf-8",
            )

    monkeypatch.setattr(
        "fluent_automation.cases.cgns_validation.workflow.FluentConfig.from_env",
        lambda: FluentConfig(processors=4),
    )

    def fake_launch(**kwargs):
        launch_kwargs.update(kwargs)
        return Session(), SimpleNamespace()

    monkeypatch.setattr(
        "fluent_automation.cases.cgns_validation.workflow.launch_fluent_session",
        fake_launch,
    )
    monkeypatch.setattr(
        "fluent_automation.cases.cgns_validation.workflow.close_fluent_session",
        lambda *args, **kwargs: None,
    )

    result = run_cgns_validation(cgns, run_root)

    assert result["ok"] is True
    assert launch_kwargs["config"].processors == 1
    assert calls == [
        f'/file/read-journal "{(run_root / "artifacts" / "validate-cgns.jou").as_posix()}"'
    ]
    assert (run_root / "evidence" / "cgns-validation.json").is_file()


def test_transcript_rejects_execution_errors_and_accepts_quality_warnings(
    tmp_path: Path,
) -> None:
    failed = tmp_path / "failed.trn"
    failed.write_text(
        "Error: Null Domain Pointer\n"
        "Warning: An error or interrupt occurred while reading the journal file.",
        encoding="utf-8",
    )
    passed = tmp_path / "passed.trn"
    passed.write_text(
        "> /mesh/check\nChecking mesh...\n> /mesh/quality\nMesh Quality:\n"
        "Warning: minimum Orthogonal Quality below 0.01.\n> /file/stop-transcript",
        encoding="utf-8",
    )

    assert inspect_validation_transcript(failed).validation_ok is False
    assert inspect_validation_transcript(passed).validation_ok is True
