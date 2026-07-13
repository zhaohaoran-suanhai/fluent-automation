from __future__ import annotations

from pathlib import Path

import pytest

from fluent_automation.cases.steel_filling.workflow import (
    reload_audit_acceptance,
    validate_steel_filling_inputs,
)


def test_solver_inputs_require_expected_extensions_and_files(tmp_path: Path) -> None:
    template = tmp_path / "template.cas.h5"
    mesh = tmp_path / "mesh.msh.h5"
    template.touch()
    mesh.touch()

    validate_steel_filling_inputs(template_case=template, mesh=mesh)

    with pytest.raises(ValueError, match=".cas.h5"):
        validate_steel_filling_inputs(template_case=mesh, mesh=mesh)


def test_reload_audit_requires_paired_data_file(tmp_path: Path) -> None:
    case = tmp_path / "result.cas.h5"
    case.touch()

    with pytest.raises(FileNotFoundError, match="result.dat.h5"):
        validate_steel_filling_inputs(case_data=case)

    (tmp_path / "result.dat.h5").touch()
    validate_steel_filling_inputs(case_data=case)


def test_reload_acceptance_requires_vof_two_phases_inlet_and_field_data() -> None:
    valid = reload_audit_acceptance(
        multiphase={"models": "vof", "number_of_phases": 2},
        inlet_liquid_vof=1.0,
        phase_fields=["air-vof", "liquid-vof"],
        field_stats={"liquid-vof@fluid": {"count": 3}},
    )
    wrong_model = reload_audit_acceptance(
        multiphase={"models": "mixture", "number_of_phases": 2},
        inlet_liquid_vof=1.0,
        phase_fields=["liquid-vof"],
        field_stats={"liquid-vof@fluid": {"count": 3}},
    )

    assert valid == {
        "vof_model_enabled": True,
        "two_phases": True,
        "inlet_liquid_vof_is_one": True,
        "liquid_vof_field_readable": True,
        "ok": True,
    }
    assert wrong_model["ok"] is False
