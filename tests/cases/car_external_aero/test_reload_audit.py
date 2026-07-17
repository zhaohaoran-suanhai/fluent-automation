from __future__ import annotations

from pathlib import Path

import pytest

from fluent_automation.cases.car_external_aero.reload_audit import (
    _read_iteration_state,
    _read_monitor_iteration_state,
    reload_acceptance,
    validate_reload_inputs,
)
from fluent_automation.cases.car_external_aero.solver import (
    solver_setup_contract,
)


class Approval:
    frontal_area_m2 = 1.3433476585419122
    streamwise_axis = "x"
    streamwise_sign = 1
    vertical_axis = "y"


def _setup() -> dict[str, object]:
    return {**solver_setup_contract(Approval()), "contract_exact": True}


def test_validate_reload_inputs_requires_paired_case_data_and_200(
    tmp_path: Path,
) -> None:
    case_path = tmp_path / "car.cas.h5"
    case_path.write_bytes(b"case")

    with pytest.raises(FileNotFoundError, match="car.dat.h5"):
        validate_reload_inputs(case_path, 200)

    data_path = tmp_path / "car.dat.h5"
    data_path.write_bytes(b"data")
    assert validate_reload_inputs(case_path, 200) == data_path

    with pytest.raises(ValueError, match="exactly 200"):
        validate_reload_inputs(case_path, 199)


def test_reload_requires_exact_setup_fields_reports_and_new_session_exit() -> None:
    acceptance = reload_acceptance(
        setup=_setup(),
        iteration_position=200,
        expected_iterations=200,
        data_valid=True,
        field_stats={
            "pressure@external-fluid": {
                "count": 20,
                "minimum": -5.0,
                "maximum": 20.0,
            }
        },
        report_definitions={
            "drag",
            "lift",
            "cd",
            "cl",
            "inlet-mass-flow",
            "outlet-mass-flow",
        },
        launch_connected=True,
        exit_confirmed=True,
    )

    assert acceptance["ok"] is True
    assert acceptance["ready_for_reload"] is True


def test_reload_rejects_missing_raw_force_report() -> None:
    acceptance = reload_acceptance(
        setup=_setup(),
        iteration_position=200,
        expected_iterations=200,
        data_valid=True,
        field_stats={"pressure@external-fluid": {"count": 1}},
        report_definitions={
            "lift",
            "cd",
            "cl",
            "inlet-mass-flow",
            "outlet-mass-flow",
        },
        launch_connected=True,
        exit_confirmed=True,
    )

    assert acceptance["ok"] is False
    assert acceptance["report_definitions_exact"] is False


def test_read_iteration_state_skips_non_string_and_unreadable_rp_vars() -> None:
    class RPVars:
        @staticmethod
        def allowed_values() -> list[object]:
            return ["number-of-iterations", ["bad"], "outer-iteration", "time"]

        def __call__(self, name: str) -> object:
            if name == "outer-iteration":
                raise RuntimeError("inactive")
            return 150

    assert _read_iteration_state(RPVars()) == {"number-of-iterations": 150}


def test_monitor_iteration_state_uses_persisted_x_axis() -> None:
    class Monitors:
        @staticmethod
        def get_monitor_set_names() -> list[str]:
            return ["residual"]

        @staticmethod
        def get_monitor_set_data(name: str) -> tuple[list[int], dict[str, list[float]]]:
            assert name == "residual"
            return [1, 50, 200], {"continuity": [1.0, 0.1, 0.01]}

    position, state = _read_monitor_iteration_state(Monitors())

    assert position == 200
    assert state == {
        "residual": {"count": 3, "first_iteration": 1, "last_iteration": 200}
    }
