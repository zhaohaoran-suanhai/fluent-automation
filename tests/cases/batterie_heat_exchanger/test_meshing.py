from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

import fluent_automation.cases.batterie_heat_exchanger.meshing as meshing_module
from fluent_automation.cases.batterie_heat_exchanger.meshing import (
    BASELINE_MESH_CONTROLS,
    _solver_zone_inventory,
    _switch_to_solver_for_zone_audit,
    mesh_acceptance,
    parse_meshing_transcript,
    run_batterie_meshing,
    validate_batterie_geometry,
)
from fluent_automation.local_ansys.errors import JobExecutionError, JobStage
from fluent_automation.local_ansys.reports import LaunchReport


def test_validate_batterie_geometry_requires_existing_scdoc(tmp_path: Path) -> None:
    geometry = tmp_path / "fluid-domain.scdoc"
    geometry.write_bytes(b"SCDOC")

    validate_batterie_geometry(geometry)

    with pytest.raises(ValueError, match="scdoc"):
        validate_batterie_geometry(tmp_path / "fluid-domain.step")


def test_meshing_classifies_geometry_import_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    geometry = tmp_path / "fluid-domain.scdoc"
    geometry.write_bytes(b"SCDOC")

    class Arguments:
        def set_state(self, state):
            raise RuntimeError(f"cannot import {state['FileName']}")

    workflow = SimpleNamespace(
        InitializeWorkflow=lambda **kwargs: None,
        TaskObject={"Import Geometry": SimpleNamespace(Arguments=Arguments())},
    )
    session = SimpleNamespace(workflow=workflow)
    monkeypatch.setattr(
        meshing_module,
        "launch_fluent_session",
        lambda **kwargs: (session, LaunchReport(process_started=True, connected=True)),
    )
    monkeypatch.setattr(meshing_module, "close_fluent_session", lambda *args, **kwargs: None)

    with pytest.raises(JobExecutionError) as captured:
        run_batterie_meshing(geometry, tmp_path / "run")

    assert captured.value.stage is JobStage.MESH_OR_GEOMETRY


def test_parse_meshing_transcript_extracts_quality_and_counts() -> None:
    transcript = """
    ---------------- Surface Quality improvement complete in : 0.01 minutes.
    The final maximum surface skewness is 0.42.
    name id cells (quality < 0.05) minimum quality cell count
    fluid 87 0 0.1375 456789
    Total Number of Cell Zones : 1
    [Quality Measure : Orthogonal Quality]
    ---------------- 456789 cells were created in : 0.10 minutes
    ---------------- The mesh has a minimum Orthogonal Quality of: 0.1375
    Mesh check complete.
    """

    result = parse_meshing_transcript(transcript)

    assert result == {
        "minimum_orthogonal_quality": 0.1375,
        "maximum_surface_skewness": 0.42,
        "cell_count": 456789,
        "cell_zone_count": 1,
        "mesh_check_complete": True,
    }


def test_parse_meshing_transcript_accepts_fluent_2024_r1_surface_summary() -> None:
    transcript = """
    Surface Meshing of fluid-domain complete in 0.13 minutes,
    with a maximum skewness of 0.46.
    """

    result = parse_meshing_transcript(transcript)

    assert result["maximum_surface_skewness"] == 0.46


def test_mesh_acceptance_requires_one_zone_named_boundaries_and_quality() -> None:
    quality = {
        "minimum_orthogonal_quality": 0.12,
        "maximum_surface_skewness": 0.4,
        "cell_count": 1000,
        "cell_zone_count": 1,
        "mesh_check_complete": True,
    }

    accepted = mesh_acceptance(
        quality,
        cell_zone_names=["fluid"],
        face_zone_names=["inlet", "outlet", "wall", "interior-fluid"],
        mesh_nonempty=True,
        tasks_up_to_date=True,
    )

    assert accepted["ok"] is True
    assert accepted["ready_for_preliminary_flow"] is True
    assert accepted["ready_for_heat_transfer_accuracy"] is False
    assert accepted["boundary_roles_complete"] is True


def test_mesh_acceptance_rejects_missing_outlet_or_low_quality() -> None:
    quality = {
        "minimum_orthogonal_quality": 0.02,
        "maximum_surface_skewness": 0.4,
        "cell_count": 1000,
        "cell_zone_count": 1,
        "mesh_check_complete": True,
    }

    accepted = mesh_acceptance(
        quality,
        cell_zone_names=["fluid"],
        face_zone_names=["inlet", "wall"],
        mesh_nonempty=True,
        tasks_up_to_date=True,
    )

    assert accepted["ok"] is False
    assert accepted["minimum_orthogonal_quality_ok"] is False
    assert accepted["boundary_roles_complete"] is False


def test_baseline_controls_resolve_twenty_mm_bore() -> None:
    assert BASELINE_MESH_CONTROLS == {
        "surface_min_size_mm": 1.0,
        "surface_max_size_mm": 5.0,
        "surface_growth_rate": 1.2,
        "curvature_normal_angle_deg": 12.0,
        "cells_per_gap": 3.0,
        "volume_max_cell_length_mm": 5.0,
        "volume_growth_rate": 1.2,
    }


class _FakeNamedObjects:
    def __init__(self, names: list[str]) -> None:
        self._names = names

    def get_object_names(self) -> list[str]:
        return self._names


class _FakeZoneGroup:
    def __init__(self, **zones: list[str]) -> None:
        self.child_names = list(zones)
        for zone_type, names in zones.items():
            setattr(self, zone_type, _FakeNamedObjects(names))


def test_solver_zone_inventory_uses_2024_r1_settings_api() -> None:
    class _Setup:
        cell_zone_conditions = _FakeZoneGroup(fluid=["fluid"], solid=[])
        boundary_conditions = _FakeZoneGroup(
            velocity_inlet=["inlet"],
            pressure_outlet=["outlet"],
            wall=["wall"],
        )

    class _Session:
        setup = _Setup()

    inventory = _solver_zone_inventory(_Session())

    assert inventory == {
        "cell_zone_names": ["fluid"],
        "face_zone_names": ["inlet", "outlet", "wall"],
        "zone_types": {
            "fluid": "fluid",
            "inlet": "velocity_inlet",
            "outlet": "pressure_outlet",
            "wall": "wall",
        },
    }


def test_mesh_check_runs_after_switching_to_2024_r1_solver() -> None:
    class _Check:
        called = False

        def __call__(self) -> None:
            self.called = True

    check = _Check()

    class _Mesh:
        pass

    _Mesh.check = check

    class _Tui:
        mesh = _Mesh()

    class _Setup:
        cell_zone_conditions = _FakeZoneGroup(fluid=["fluid"])
        boundary_conditions = _FakeZoneGroup(wall=["wall"])

    class _Solver:
        tui = _Tui()
        setup = _Setup()

    solver = _Solver()

    class _Meshing:
        def switch_to_solver(self):
            return solver

    returned_solver, inventory = _switch_to_solver_for_zone_audit(_Meshing())

    assert returned_solver is solver
    assert check.called is True
    assert inventory["cell_zone_names"] == ["fluid"]
