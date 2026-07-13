from __future__ import annotations

from pathlib import Path

from fluent_automation.local_ansys.diagnostics.fluent_meshing import run_meshing_smoke


def test_meshing_smoke_reads_checks_and_writes(monkeypatch, tmp_path: Path) -> None:
    calls = []

    class FileTui:
        def read_mesh(self, path):
            calls.append(("read", path))

        def write_mesh(self, path):
            calls.append(("write", path))
            Path(path).write_bytes(b"roundtrip")

    class MeshTui:
        def check_mesh(self):
            calls.append(("check", None))

    class Session:
        tui = type("Tui", (), {"file": FileTui(), "mesh": MeshTui()})()

    monkeypatch.setattr(
        "fluent_automation.local_ansys.diagnostics.fluent_meshing.launch_fluent_session",
        lambda **kwargs: (Session(), type("Report", (), {"launch_kwargs": {}})()),
    )
    monkeypatch.setattr(
        "fluent_automation.local_ansys.diagnostics.fluent_meshing.close_fluent_session",
        lambda *args, **kwargs: None,
    )
    mesh = tmp_path / "input.msh.h5"
    mesh.write_bytes(b"mesh")
    output = tmp_path / "run" / "artifacts" / "roundtrip.msh.h5"

    report = run_meshing_smoke(mesh, output, tmp_path / "launch.json")

    assert report["ok"] is True
    assert report["output_size_bytes"] == len(b"roundtrip")
    assert [name for name, _value in calls] == ["read", "check", "write"]


def test_meshing_smoke_rejects_wrong_extension(tmp_path: Path) -> None:
    mesh = tmp_path / "input.cas.h5"
    mesh.touch()

    try:
        run_meshing_smoke(mesh, tmp_path / "output.msh.h5", tmp_path / "launch.json")
    except ValueError as exc:
        assert ".msh.h5" in str(exc)
    else:
        raise AssertionError("wrong input extension was accepted")
