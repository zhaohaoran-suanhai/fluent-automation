from __future__ import annotations

from types import SimpleNamespace

import fluent_automation.cases.steel_filling.workflow as steel_workflow
from fluent_automation.cases.steel_filling.workflow import (
    acceptance_from_snapshots,
    capture_fluid_vof_snapshot,
    patch_empty_fluid_domain,
    solver_artifact_paths,
    summarize_vof,
)
from fluent_automation.local_ansys.config import FluentConfig


def test_solver_launcher_uses_the_run_root_as_working_directory(
    monkeypatch, tmp_path
) -> None:
    captured: dict[str, object] = {}
    run_root = tmp_path / "run"
    report_path = run_root / "evidence" / "launch_report.json"

    monkeypatch.setattr(
        steel_workflow.FluentConfig,
        "from_env",
        lambda: FluentConfig(),
    )

    def fake_launch(**kwargs):
        captured.update(kwargs)
        return object(), object()

    monkeypatch.setattr(steel_workflow, "launch_fluent_session", fake_launch)

    steel_workflow._launch_solver(run_root, report_path)

    assert captured["cwd"] == run_root
    assert captured["report_path"] == report_path


class RecordingPatch:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def calculate_patch(self, **kwargs) -> None:
        self.calls.append(kwargs)


def test_patch_targets_only_fluid_and_sets_liquid_vof_to_zero() -> None:
    patch = RecordingPatch()
    session = SimpleNamespace(
        solution=SimpleNamespace(initialization=SimpleNamespace(patch=patch))
    )

    patch_empty_fluid_domain(session)

    assert patch.calls == [
        {
            "domain": "liquid",
            "cell_zones": ["fluid"],
            "registers": [],
            "variable": "mp",
            "reference_frame": "Relative to Cell Zone",
            "use_custom_field_function": False,
            "custom_field_function_name": "",
            "value": 0.0,
        }
    ]


def test_summarize_vof_computes_interface_count_and_liquid_volume() -> None:
    summary = summarize_vof(
        liquid_vof=[0.0, 0.25, 1.0],
        cell_volume=[2.0, 4.0, 3.0],
    )

    assert summary == {
        "cell_count": 3,
        "minimum": 0.0,
        "maximum": 1.0,
        "interface_cell_count": 1,
        "liquid_volume_m3": 4.0,
    }


def test_acceptance_requires_empty_initial_domain_interface_and_volume_growth() -> None:
    result = acceptance_from_snapshots(
        initial={
            "minimum": 0.0,
            "maximum": 0.0,
            "interface_cell_count": 0,
            "liquid_volume_m3": 0.0,
        },
        step_2={
            "minimum": 0.0,
            "maximum": 1.0,
            "interface_cell_count": 12,
            "liquid_volume_m3": 0.001,
        },
        step_10={
            "minimum": 0.0,
            "maximum": 1.0,
            "interface_cell_count": 28,
            "liquid_volume_m3": 0.004,
        },
    )

    assert result["initial_domain_empty"] is True
    assert result["interface_after_2_steps"] is True
    assert result["liquid_volume_increased_after_2_steps"] is True
    assert result["liquid_volume_increased_by_10_steps"] is True
    assert result["ok"] is True


def test_acceptance_rejects_an_all_liquid_initialization() -> None:
    result = acceptance_from_snapshots(
        initial={
            "minimum": 1.0,
            "maximum": 1.0,
            "interface_cell_count": 0,
            "liquid_volume_m3": 0.425,
        },
        step_2={
            "minimum": 1.0,
            "maximum": 1.0,
            "interface_cell_count": 0,
            "liquid_volume_m3": 0.425,
        },
        step_10={
            "minimum": 1.0,
            "maximum": 1.0,
            "interface_cell_count": 0,
            "liquid_volume_m3": 0.425,
        },
    )

    assert result["initial_domain_empty"] is False
    assert result["interface_after_2_steps"] is False
    assert result["ok"] is False


class FakeFieldData:
    def get_scalar_field_data(self, *, field_name, surfaces, node_value):
        assert surfaces == ["fluid"]
        assert node_value is False
        values = {
            "liquid-vof": [0.0, 0.5, 1.0],
            "cell-volume": [1.0, 2.0, 3.0],
        }
        return {"fluid": values[field_name]}


def test_capture_fluid_vof_snapshot_reads_cell_values_from_the_fluid_zone() -> None:
    session = SimpleNamespace(
        fields=SimpleNamespace(field_data=FakeFieldData())
    )

    snapshot = capture_fluid_vof_snapshot(session)

    assert snapshot["cell_count"] == 3
    assert snapshot["interface_cell_count"] == 1
    assert snapshot["liquid_volume_m3"] == 4.0


def test_solver_artifact_paths_use_only_canonical_names(tmp_path) -> None:
    paths = solver_artifact_paths(tmp_path, "20260713_000000")

    assert paths["checkpoint"] == tmp_path / "evidence" / "solver_checkpoint.json"
    assert paths["acceptance"] == tmp_path / "evidence" / "acceptance.json"
    assert paths["transcript"].name == "solver-20260713_000000.trn"
    assert paths["initialized_base"].name == "steel-filling-initialized"
    assert paths["step_2_base"].name == "steel-filling-step-00002"
    assert paths["step_10_base"].name == "steel-filling-step-00010"
