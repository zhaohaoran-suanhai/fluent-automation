from __future__ import annotations

from fluent_automation.journal import (
    build_mesh_check_journal,
    build_smoke_journal,
    write_smoke_journal,
)


def test_build_smoke_journal_keeps_session_lifecycle_under_runtime_control():
    journal = build_smoke_journal()

    assert "/report/system/proc-stats" in journal
    assert "/exit yes" not in journal


def test_build_mesh_check_journal_reads_mesh():
    journal = build_mesh_check_journal()

    assert "/file/read-case" in journal
    assert "lid_driven_cavity.msh" in journal
    assert "/mesh/check" in journal
    assert "/exit yes" not in journal


def test_write_smoke_journal(tmp_path):
    output = tmp_path / "smoke.jou"

    write_smoke_journal(output)

    assert output.exists()
    assert output.read_text(encoding="utf-8").startswith("; Generated")
