from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

import fluent_automation.cases.batterie_heat_exchanger.reload_audit as reload_module
from fluent_automation.cases.batterie_heat_exchanger.reload_audit import (
    reload_acceptance,
    run_batterie_reload_audit,
    validate_reload_inputs,
)
from fluent_automation.local_ansys.reports import LaunchReport


def exact_setup() -> dict[str, object]:
    return {
        "solver_type": "pressure-based",
        "time": "steady",
        "material": "water-liquid",
        "viscous_model": "laminar",
        "energy_enabled": False,
        "cell_zone_names": ["fluid"],
        "boundary_zone_types": {
            "inlet": "velocity_inlet",
            "outlet": "pressure_outlet",
            "wall": "wall",
        },
        "inlet_velocity_m_s": 0.05,
        "outlet_gauge_pressure_pa": 0.0,
        "wall_moving": False,
        "wall_shear_bc": "no-slip",
    }


def test_validate_reload_inputs_requires_paired_nonempty_case_data(
    tmp_path: Path,
) -> None:
    case = tmp_path / "result.cas.h5"
    case.write_bytes(b"case")

    with pytest.raises(FileNotFoundError, match="result.dat.h5"):
        validate_reload_inputs(case, 5)

    data = tmp_path / "result.dat.h5"
    data.write_bytes(b"data")
    assert validate_reload_inputs(case, 5) == data


@pytest.mark.parametrize("iterations", [0, 11, True, 1.5])
def test_validate_reload_inputs_rejects_invalid_iteration(
    tmp_path: Path, iterations: object
) -> None:
    case = tmp_path / "result.cas.h5"
    case.write_bytes(b"case")
    (tmp_path / "result.dat.h5").write_bytes(b"data")

    with pytest.raises(ValueError, match="1 through 10"):
        validate_reload_inputs(case, iterations)  # type: ignore[arg-type]


def test_reload_acceptance_requires_exact_setup_field_iteration_and_exit() -> None:
    accepted = reload_acceptance(
        setup=exact_setup(),
        iteration_position=5,
        expected_iterations=5,
        data_valid=True,
        field_stats={"pressure@fluid": {"count": 3, "minimum": 1.0, "maximum": 2.0}},
        launch_connected=True,
        exit_confirmed=True,
    )
    wrong_iteration = reload_acceptance(
        setup=exact_setup(),
        iteration_position=4,
        expected_iterations=5,
        data_valid=True,
        field_stats={"pressure@fluid": {"count": 3, "minimum": 1.0, "maximum": 2.0}},
        launch_connected=True,
        exit_confirmed=True,
    )

    assert accepted["ok"] is True
    assert accepted["ready_for_reload"] is True
    assert wrong_iteration["ok"] is False


def test_run_reload_audit_reads_case_data_fields_and_closes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    case = tmp_path / "result.cas.h5"
    case.write_bytes(b"case")
    (tmp_path / "result.dat.h5").write_bytes(b"data")
    events: list[object] = []

    class PressureData:
        def __getitem__(self, zone_name: str) -> list[float]:
            assert zone_name == "fluid"
            return [1.0, 2.0, 3.0]

    def get_solution_variable_data(**kwargs: object) -> PressureData:
        events.append(("solution_variable_data", kwargs))
        assert kwargs == {
            "variable_name": "SV_P",
            "zone_names": ["fluid"],
            "domain_name": "mixture",
        }
        return PressureData()

    class Session:
        file = SimpleNamespace(
            read_case_data=lambda **kwargs: events.append(
                ("read_case_data", kwargs["file_name"])
            )
        )
        @staticmethod
        def rp_vars(name: str) -> int:
            events.append(("rp_vars", name))
            if name != "number-of-iterations":
                raise AttributeError(name)
            return 5
        scheme = SimpleNamespace(scheme_eval=lambda expression: True)
        fields = SimpleNamespace(
            solution_variable_data=SimpleNamespace(
                get_data=get_solution_variable_data
            )
        )

        def exit(self) -> None:
            events.append("exit")

    report = LaunchReport(process_started=True, connected=True)
    monkeypatch.setattr(
        reload_module,
        "launch_fluent_session",
        lambda **kwargs: (Session(), report),
    )
    monkeypatch.setattr(reload_module, "audit_isothermal_setup", lambda session: exact_setup())
    monkeypatch.setattr(
        reload_module.FluentConfig,
        "from_env",
        classmethod(lambda cls: object()),
    )

    result = run_batterie_reload_audit(case, tmp_path / "run", 5)

    assert events[0] == ("read_case_data", case.resolve().as_posix())
    assert ("rp_vars", "number-of-iterations") in events
    assert any(event[0] == "solution_variable_data" for event in events if isinstance(event, tuple))
    assert events[-1] == "exit"
    assert result["ok"] is True
    assert result["acceptance"]["ready_for_reload"] is True
    assert result["field_stats"]["pressure@fluid"]["count"] == 3
