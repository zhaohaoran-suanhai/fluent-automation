from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from fluent_automation.cases.car_external_aero.solver import (
    _set_discretization,
    _set_inlet_turbulence,
    collect_wall_y_plus,
    parse_mass_flow_reports,
    parse_report_file,
    parse_residual_history,
    report_definition_contract,
    solver_acceptance,
    solver_setup_contract,
    validate_car_solver_inputs,
)


class Approval:
    frontal_area_m2 = 1.3433476585419122
    streamwise_axis = "x"
    streamwise_sign = 1
    vertical_axis = "y"


def _nonempty_pair(tmp_path: Path) -> tuple[Path, Path]:
    case_path = tmp_path / "car.cas.h5"
    data_path = tmp_path / "car.dat.h5"
    case_path.write_bytes(b"case")
    data_path.write_bytes(b"data")
    return case_path, data_path


def _setup() -> dict[str, object]:
    return {**solver_setup_contract(Approval()), "contract_exact": True}


def _acceptance(tmp_path: Path, **overrides: object) -> dict[str, object]:
    case_path, data_path = _nonempty_pair(tmp_path)
    arguments: dict[str, object] = {
        "setup": _setup(),
        "initialized": True,
        "first_order_iterations": 50,
        "second_order_iterations": 150,
        "completed_iterations": 200,
        "inlet_mass_flow": -12.0,
        "outlet_mass_flow": 11.94,
        "cd_history": [0.300 + index * 0.0001 for index in range(20)],
        "cl_history": [0.05] * 20,
        "residual_history": {
            "continuity": [1.0, 0.1],
            "x-velocity": [1.0, 0.1],
            "k": [1.0, 0.1],
            "omega": [1.0, 0.1],
        },
        "fatal_markers": [],
        "wall_y_plus": {
            role: {"count": 10, "minimum": 0.2, "maximum": 420.0}
            for role in ("car_body", "wheels", "ground")
        },
        "case_path": case_path,
        "data_path": data_path,
    }
    arguments.update(overrides)
    return solver_acceptance(**arguments)


def test_solver_setup_contract_is_fixed_for_approved_car() -> None:
    assert solver_setup_contract(Approval()) == {
        "solver_type": "pressure-based",
        "time": "steady",
        "material": "air",
        "density_kg_m3": 1.225,
        "viscosity_pa_s": 1.7894e-05,
        "viscous_model": "k-omega",
        "k_omega_model": "sst",
        "energy": False,
        "cell_zone": "external-fluid",
        "boundary_types": {
            "inlet": "velocity-inlet",
            "outlet": "pressure-outlet",
            "side_left": "symmetry",
            "side_right": "symmetry",
            "top": "symmetry",
            "ground": "wall",
            "car_body": "wall",
            "wheels": "wall",
        },
        "inlet_velocity_m_s": [30.0, 0.0, 0.0],
        "inlet_turbulence_intensity": 0.01,
        "inlet_turbulent_viscosity_ratio": 10.0,
        "outlet_gauge_pressure_pa": 0.0,
        "stationary_no_slip_walls": ["car_body", "wheels", "ground"],
        "reference_area_m2": Approval.frontal_area_m2,
        "reference_density_kg_m3": 1.225,
        "reference_velocity_m_s": 30.0,
        "drag_vector": [1.0, 0.0, 0.0],
        "lift_vector": [0.0, 1.0, 0.0],
    }


def test_solver_acceptance_requires_mass_and_cd_stability(tmp_path: Path) -> None:
    acceptance = _acceptance(tmp_path)

    assert acceptance["ok"] is True
    assert acceptance["mass_imbalance_percent"] == pytest.approx(0.5)
    assert acceptance["cd_relative_range"] < 0.10


def test_solver_acceptance_rejects_unstable_cd(tmp_path: Path) -> None:
    acceptance = _acceptance(tmp_path, cd_history=[0.2, 0.4] * 10)

    assert acceptance["ok"] is False
    assert acceptance["cd_stable"] is False


def test_solver_acceptance_requires_exact_200_iterations(tmp_path: Path) -> None:
    assert _acceptance(tmp_path, completed_iterations=199)["ok"] is False
    assert _acceptance(tmp_path, first_order_iterations=49)["ok"] is False


def test_solver_acceptance_rejects_nonfinite_history(tmp_path: Path) -> None:
    acceptance = _acceptance(tmp_path, cd_history=[0.3] * 19 + [float("nan")])

    assert acceptance["ok"] is False
    assert acceptance["histories_finite"] is False


def test_wall_y_plus_is_reported_but_not_a_value_gate(tmp_path: Path) -> None:
    acceptance = _acceptance(
        tmp_path,
        wall_y_plus={
            role: {"count": 100, "minimum": 0.001, "maximum": 10000.0}
            for role in ("car_body", "wheels", "ground")
        },
    )

    assert acceptance["ok"] is True
    assert acceptance["wall_y_plus_reported"] is True


def test_solver_acceptance_rejects_missing_y_plus_role(tmp_path: Path) -> None:
    acceptance = _acceptance(
        tmp_path,
        wall_y_plus={
            "car_body": {"count": 10, "minimum": 1.0, "maximum": 2.0}
        },
    )

    assert acceptance["ok"] is False
    assert acceptance["wall_y_plus_reported"] is False


def test_validate_solver_inputs_requires_canonical_case_and_fixed_iterations(
    tmp_path: Path,
) -> None:
    case_path = tmp_path / "car.cas.h5"
    approval_path = tmp_path / "approval.json"
    case_path.write_bytes(b"case")
    approval_path.write_text("{}", encoding="utf-8")

    validate_car_solver_inputs(case_path, approval_path, 50, 150)

    with pytest.raises(ValueError, match="exactly 50"):
        validate_car_solver_inputs(case_path, approval_path, 49, 150)
    with pytest.raises(ValueError, match="cas.h5"):
        validate_car_solver_inputs(tmp_path / "car.msh.h5", approval_path, 50, 150)


def test_report_definition_contract_covers_force_coefficients_and_mass_flow() -> None:
    contract = report_definition_contract(solver_setup_contract(Approval()))

    assert contract == {
        "inlet-mass-flow": {
            "kind": "flux",
            "report_type": "flux-massflow",
            "boundaries": ["inlet"],
        },
        "outlet-mass-flow": {
            "kind": "flux",
            "report_type": "flux-massflow",
            "boundaries": ["outlet"],
        },
        "drag": {
            "kind": "force",
            "force_vector": [1.0, 0.0, 0.0],
            "zones": ["car_body", "wheels"],
        },
        "lift": {
            "kind": "force",
            "force_vector": [0.0, 1.0, 0.0],
            "zones": ["car_body", "wheels"],
        },
        "cd": {
            "kind": "drag",
            "force_vector": [1.0, 0.0, 0.0],
            "zones": ["car_body", "wheels"],
        },
        "cl": {
            "kind": "lift",
            "force_vector": [0.0, 1.0, 0.0],
            "zones": ["car_body", "wheels"],
        },
    }


def test_parse_report_file_reads_fluent_parenthesized_history() -> None:
    text = '''
("Iteration" "cd" "cl")
(1 3.000000e-01 5.000000e-02)
(2 3.010000e-01 4.900000e-02)
'''

    assert parse_report_file(text) == {
        "iteration": [1, 2],
        "cd": [0.3, 0.301],
        "cl": [0.05, 0.049],
    }


def test_parse_report_file_reads_v241_plain_history_rows() -> None:
    text = '''
"aero-history"
"Iteration" "cd etc.."
("Iteration" "cd" "cl")
1 3.000000e-01 5.000000e-02
2 3.010000e-01 4.900000e-02
'''

    assert parse_report_file(text) == {
        "iteration": [1, 2],
        "cd": [0.3, 0.301],
        "cl": [0.05, 0.049],
    }


def test_parse_mass_flow_reports_reads_named_v241_tables() -> None:
    text = '''
     inlet-mass-flow
 -------------------
                  Mass Flow Rate              [kg/s]
-------------------------------- -------------------
                           inlet           11778.859

    outlet-mass-flow
 -------------------
                  Mass Flow Rate              [kg/s]
-------------------------------- -------------------
                          outlet          -11778.853
'''

    assert parse_mass_flow_reports(text) == {
        "inlet_kg_s": 11778.859,
        "outlet_kg_s": -11778.853,
    }


def test_parse_residual_history_reads_all_solver_rows() -> None:
    text = '''
 iter  continuity  x-velocity  y-velocity  z-velocity  k  omega
 1 1e-2 2e-3 3e-3 4e-3 5e-3 6e-3
 2 9e-3 1e-3 2e-3 3e-3 4e-3 5e-3
'''

    parsed = parse_residual_history(text)

    assert parsed["iteration"] == [1, 2]
    assert parsed["continuity"] == [0.01, 0.009]
    assert parsed["omega"] == [0.006, 0.005]


def test_parse_residual_history_ignores_report_and_time_columns() -> None:
    text = '''
 iter continuity x-velocity y-velocity z-velocity k omega cl cd time/iter
 199 1e-1 2e-3 3e-3 4e-3 5e-3 6e-3 0.17 0.55 0:00:01 1
 200 9e-2 1e-3 2e-3 3e-3 4e-3 5e-3 0.18 0.54 0:00:00 0
'''

    parsed = parse_residual_history(text)

    assert parsed["iteration"] == [199, 200]
    assert parsed["continuity"] == [0.1, 0.09]
    assert parsed["omega"] == [0.006, 0.005]
    assert "cd" not in parsed


def test_v241_inlet_turbulence_uses_direct_intensity_and_ratio() -> None:
    inlet = SimpleNamespace(
        turbulence=SimpleNamespace(
            turbulent_specification=None,
            turbulent_intensity=None,
            turbulent_viscosity_ratio_real=None,
        )
    )

    _set_inlet_turbulence(inlet, intensity=0.01, viscosity_ratio=10.0)

    assert inlet.turbulence.turbulent_specification == (
        "Intensity and Viscosity Ratio"
    )
    assert inlet.turbulence.turbulent_intensity == 0.01
    assert inlet.turbulence.turbulent_viscosity_ratio_real == 10.0


class SchemeCollection(dict[str, str]):
    def get_object_names(self) -> list[str]:
        return ["pressure", "omega"]


def test_discretization_sets_all_sst_equations_not_only_listed_objects() -> None:
    schemes = SchemeCollection()
    session = SimpleNamespace(
        solution=SimpleNamespace(
            methods=SimpleNamespace(
                p_v_coupling=SimpleNamespace(flow_scheme=None),
                discretization_scheme=schemes,
            )
        )
    )

    applied = _set_discretization(session, order="first")

    assert applied == {
        "pressure": "standard",
        "mom": "first-order-upwind",
        "k": "first-order-upwind",
        "omega": "first-order-upwind",
    }


def test_collect_wall_y_plus_uses_v241_allowed_field_name() -> None:
    calls: list[tuple[str, tuple[str, ...]]] = []

    class FieldData:
        def get_scalar_field_data(
            self,
            *,
            field_name: str,
            surfaces: list[str],
            node_value: bool,
        ) -> object:
            calls.append((field_name, tuple(surfaces)))
            return SimpleNamespace(data=[1.0, 3.0])

    stats = collect_wall_y_plus(SimpleNamespace(field_data=FieldData()))

    assert calls == [
        ("y-plus", ("car_body",)),
        ("y-plus", ("wheels",)),
        ("y-plus", ("ground",)),
    ]
    assert stats["car_body"] == {
        "count": 2,
        "minimum": 1.0,
        "maximum": 3.0,
    }
