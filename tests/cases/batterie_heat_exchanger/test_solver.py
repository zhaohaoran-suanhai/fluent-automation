import math
from pathlib import Path
from types import SimpleNamespace

import pytest

import fluent_automation.cases.batterie_heat_exchanger.solver as solver_module
from fluent_automation.cases.batterie_heat_exchanger.solver import (
    configure_isothermal_case,
    parse_solver_transcript,
    run_batterie_isothermal_solver,
    solver_acceptance,
    solver_artifact_paths,
    validate_solver_inputs,
)
from fluent_automation.local_ansys.errors import JobExecutionError, JobStage
from fluent_automation.local_ansys.reports import LaunchReport


def test_validate_solver_inputs_accepts_nonempty_mesh_and_five_iterations(
    tmp_path: Path,
) -> None:
    mesh = tmp_path / "tube.msh.h5"
    mesh.write_bytes(b"mesh")

    validate_solver_inputs(mesh, 5)


def test_solver_classifies_mesh_read_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    mesh = tmp_path / "tube.msh.h5"
    mesh.write_bytes(b"mesh")
    session = SimpleNamespace(
        file=SimpleNamespace(
            read_mesh=lambda **kwargs: (_ for _ in ()).throw(
                RuntimeError("cannot read mesh")
            )
        )
    )
    monkeypatch.setattr(
        solver_module,
        "launch_fluent_session",
        lambda **kwargs: (session, LaunchReport(process_started=True, connected=True)),
    )
    monkeypatch.setattr(solver_module, "close_fluent_session", lambda *args, **kwargs: None)

    with pytest.raises(JobExecutionError) as captured:
        run_batterie_isothermal_solver(mesh, tmp_path / "run", 5)

    assert captured.value.stage is JobStage.FILE_READ


def test_solver_preserves_primary_failure_when_cleanup_also_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    mesh = tmp_path / "tube.msh.h5"
    mesh.write_bytes(b"mesh")
    session = SimpleNamespace(
        file=SimpleNamespace(
            read_mesh=lambda **kwargs: (_ for _ in ()).throw(
                RuntimeError("cannot read mesh")
            )
        )
    )
    monkeypatch.setattr(
        solver_module,
        "launch_fluent_session",
        lambda **kwargs: (session, LaunchReport(process_started=True, connected=True)),
    )
    monkeypatch.setattr(
        solver_module,
        "close_fluent_session",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            JobExecutionError(JobStage.PROCESS_CLEANUP, "cleanup failed")
        ),
    )

    with pytest.raises(JobExecutionError) as captured:
        run_batterie_isothermal_solver(mesh, tmp_path / "run", 5)

    assert captured.value.stage is JobStage.FILE_READ


def test_solver_classifies_physics_setup_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    mesh = tmp_path / "tube.msh.h5"
    mesh.write_bytes(b"mesh")
    session = SimpleNamespace(
        file=SimpleNamespace(read_mesh=lambda **kwargs: None),
        tui=SimpleNamespace(mesh=SimpleNamespace(check=lambda: None)),
    )
    monkeypatch.setattr(
        solver_module,
        "launch_fluent_session",
        lambda **kwargs: (session, LaunchReport(process_started=True, connected=True)),
    )
    monkeypatch.setattr(solver_module, "close_fluent_session", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        solver_module,
        "configure_isothermal_case",
        lambda active: (_ for _ in ()).throw(RuntimeError("invalid setting")),
    )

    with pytest.raises(JobExecutionError) as captured:
        run_batterie_isothermal_solver(mesh, tmp_path / "run", 5)

    assert captured.value.stage is JobStage.PHYSICS_SETUP


def test_solver_classifies_iteration_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    mesh = tmp_path / "tube.msh.h5"
    mesh.write_bytes(b"mesh")
    reports = SimpleNamespace(flux={}, compute=lambda **kwargs: {})
    session = SimpleNamespace(
        file=SimpleNamespace(read_mesh=lambda **kwargs: None),
        tui=SimpleNamespace(
            mesh=SimpleNamespace(check=lambda: None),
            solve=SimpleNamespace(
                initialize=SimpleNamespace(hyb_initialization=lambda: None)
            ),
        ),
        solution=SimpleNamespace(
            report_definitions=reports,
            run_calculation=SimpleNamespace(
                iterate=lambda **kwargs: (_ for _ in ()).throw(
                    RuntimeError("iteration failed")
                )
            ),
        ),
    )
    monkeypatch.setattr(
        solver_module,
        "launch_fluent_session",
        lambda **kwargs: (session, LaunchReport(process_started=True, connected=True)),
    )
    monkeypatch.setattr(solver_module, "close_fluent_session", lambda *args, **kwargs: None)
    monkeypatch.setattr(solver_module, "configure_isothermal_case", lambda active: {})

    with pytest.raises(JobExecutionError) as captured:
        run_batterie_isothermal_solver(mesh, tmp_path / "run", 5)

    assert captured.value.stage is JobStage.SOLVER_EXECUTION


@pytest.mark.parametrize("iterations", [0, 11, True, 1.5])
def test_validate_solver_inputs_rejects_out_of_contract_iterations(
    tmp_path: Path, iterations: object
) -> None:
    mesh = tmp_path / "tube.msh.h5"
    mesh.write_bytes(b"mesh")

    with pytest.raises(ValueError, match="1 through 10"):
        validate_solver_inputs(mesh, iterations)  # type: ignore[arg-type]


def test_validate_solver_inputs_rejects_wrong_suffix_and_empty_mesh(
    tmp_path: Path,
) -> None:
    wrong = tmp_path / "tube.cas.h5"
    wrong.write_bytes(b"mesh")
    empty = tmp_path / "tube.msh.h5"
    empty.touch()

    with pytest.raises(ValueError, match=r"\.msh\.h5"):
        validate_solver_inputs(wrong, 5)
    with pytest.raises(FileNotFoundError):
        validate_solver_inputs(empty, 5)


def test_parse_solver_transcript_counts_rows_and_extracts_last_residuals() -> None:
    text = """
 iter  scalar-0
    1  1.000000e+00
    2  3.575222e-05
    3  6.455785e-06
    4  1.860030e-06
    5  4.945808e-06
    6  1.289551e-06
    7  1.198858e-05
    8  2.219268e-06
    9  6.618376e-07
   10  5.693450e-06

 iter  continuity  x-velocity  y-velocity  z-velocity     time/iter
    1  1.0000e-02  2.0000e-03  3.0000e-03  4.0000e-03  0:00:05   4
    2  5.0000e-03  1.0000e-03  1.5000e-03  2.0000e-03  0:00:00   3

     inlet-mass-flow
                           inlet         0.015565039

    outlet-mass-flow
                          outlet       -0.0029162217
"""

    parsed = parse_solver_transcript(text)

    assert parsed["iteration_count"] == 2
    assert parsed["last_iteration"] == 2
    assert parsed["last_residuals"] == {
        "continuity": 5.0e-3,
        "x_velocity": 1.0e-3,
        "y_velocity": 1.5e-3,
        "z_velocity": 2.0e-3,
    }
    assert parsed["finite_residuals"] is True
    assert parsed["fatal_markers"] == []
    assert parsed["mass_flow"] == {
        "inlet_kg_s": 0.015565039,
        "outlet_kg_s": -0.0029162217,
    }


@pytest.mark.parametrize(
    "marker", ["Divergence detected", "floating point exception", "SOLVER ERROR"]
)
def test_parse_solver_transcript_flags_fatal_markers(marker: str) -> None:
    parsed = parse_solver_transcript(marker)

    assert parsed["fatal_markers"]


def test_solver_artifact_paths_use_iteration_count(tmp_path: Path) -> None:
    paths = solver_artifact_paths(tmp_path, 5)

    assert paths["case"] == (
        tmp_path / "solver" / "batterie-isothermal-step-00005.cas.h5"
    )
    assert paths["data"] == (
        tmp_path / "solver" / "batterie-isothermal-step-00005.dat.h5"
    )
    assert paths["checkpoint"] == tmp_path / "evidence" / "solver-checkpoint.json"


def test_solver_acceptance_requires_smoke_evidence_not_convergence(
    tmp_path: Path,
) -> None:
    paths = solver_artifact_paths(tmp_path, 5)
    paths["case"].parent.mkdir(parents=True)
    paths["case"].write_bytes(b"case")
    paths["data"].write_bytes(b"data")
    setup = {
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
    transcript = {
        "iteration_count": 5,
        "last_iteration": 5,
        "last_residuals": {
            "continuity": 0.1,
            "x_velocity": 0.1,
            "y_velocity": 0.1,
            "z_velocity": 0.1,
        },
        "finite_residuals": True,
        "fatal_markers": [],
    }
    mass_flow = {"inlet_kg_s": -0.25, "outlet_kg_s": 0.24}

    acceptance = solver_acceptance(
        setup=setup,
        transcript=transcript,
        mass_flow=mass_flow,
        initialized=True,
        requested_iterations=5,
        case_path=paths["case"],
        data_path=paths["data"],
    )

    assert acceptance["ok"] is True
    assert acceptance["ready_for_solver_smoke"] is True
    assert acceptance["convergence_required"] is False
    assert math.isfinite(mass_flow["inlet_kg_s"])


class RecordingAttribute:
    def __init__(self, events: list[tuple[object, ...]], path: str) -> None:
        object.__setattr__(self, "events", events)
        object.__setattr__(self, "path", path)

    def __setattr__(self, name: str, value: object) -> None:
        self.events.append(("set", f"{self.path}.{name}", value))
        object.__setattr__(self, name, value)


class RecordingValue:
    def __init__(self, events: list[tuple[object, ...]], path: str) -> None:
        self.events = events
        self.path = path
        self._value: object = None

    @property
    def value(self) -> object:
        return self._value

    @value.setter
    def value(self, value: object) -> None:
        self.events.append(("set", f"{self.path}.value", value))
        self._value = value


class RecordingMaterialDatabase:
    def __init__(self, events: list[tuple[object, ...]]) -> None:
        self.events = events

    def copy_by_name(self, **kwargs: object) -> None:
        self.events.append(("copy_by_name", kwargs))


class NamedCollection:
    def __init__(self, names: list[str], objects: dict[str, object]) -> None:
        self.names = names
        self.objects = objects

    def get_object_names(self) -> list[str]:
        return list(self.names)

    def __getitem__(self, name: str) -> object:
        return self.objects[name]


class RecordingWall:
    def __call__(self) -> dict[str, object]:
        return {"momentum": {"shear_bc": "No Slip"}}


def make_configuration_session(events: list[tuple[object, ...]]) -> object:
    fluid = RecordingAttribute(events, "cell_zone_conditions.fluid[fluid]")
    inlet = SimpleNamespace(
        momentum=SimpleNamespace(
            velocity=RecordingValue(events, "velocity_inlet[inlet].momentum.velocity")
        )
    )
    outlet = SimpleNamespace(
        momentum=SimpleNamespace(
            gauge_pressure=RecordingValue(
                events, "pressure_outlet[outlet].momentum.gauge_pressure"
            )
        )
    )
    return SimpleNamespace(
        setup=SimpleNamespace(
            general=SimpleNamespace(solver=RecordingAttribute(events, "general.solver")),
            models=SimpleNamespace(
                viscous=RecordingAttribute(events, "models.viscous"),
                energy=RecordingAttribute(events, "models.energy"),
            ),
            materials=SimpleNamespace(database=RecordingMaterialDatabase(events)),
            cell_zone_conditions=SimpleNamespace(
                child_names=["fluid"],
                fluid=NamedCollection(["fluid"], {"fluid": fluid}),
            ),
            boundary_conditions=SimpleNamespace(
                child_names=["velocity_inlet", "pressure_outlet", "wall"],
                velocity_inlet=NamedCollection(["inlet"], {"inlet": inlet}),
                pressure_outlet=NamedCollection(["outlet"], {"outlet": outlet}),
                wall=NamedCollection(["wall"], {"wall": RecordingWall()}),
            ),
        )
    )


def test_configure_isothermal_case_sets_and_audits_exact_baseline() -> None:
    events: list[tuple[object, ...]] = []
    session = make_configuration_session(events)

    audit = configure_isothermal_case(session)

    assert events == [
        ("set", "general.solver.type", "pressure-based"),
        ("set", "general.solver.time", "steady"),
        ("set", "models.viscous.model", "laminar"),
        ("set", "models.energy.enabled", False),
        ("copy_by_name", {"type": "fluid", "name": "water-liquid"}),
        ("set", "cell_zone_conditions.fluid[fluid].material", "water-liquid"),
        ("set", "velocity_inlet[inlet].momentum.velocity.value", 0.05),
        ("set", "pressure_outlet[outlet].momentum.gauge_pressure.value", 0.0),
    ]
    assert audit == {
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


class RecordingFileTui:
    def __init__(self, events: list[tuple[object, ...]]) -> None:
        self.events = events

    def write_case_data(self, base: str) -> None:
        self.events.append(("write_case_data", base))
        Path(f"{base}.cas.h5").write_bytes(b"case")
        Path(f"{base}.dat.h5").write_bytes(b"data")


class RecordingSettingsFile:
    def __init__(self, events: list[tuple[object, ...]]) -> None:
        self.events = events

    def read_mesh(self, *, file_name: str) -> None:
        self.events.append(("read_mesh", file_name))


class RecordingFluxDefinitions(dict[str, object]):
    def __init__(self, events: list[tuple[object, ...]]) -> None:
        super().__init__()
        self.events = events

    def __setitem__(self, key: str, value: object) -> None:
        self.events.append(("flux_definition", key, value))
        super().__setitem__(key, value)


class RecordingReportDefinitions:
    def __init__(self, events: list[tuple[object, ...]]) -> None:
        self.events = events
        self.flux = RecordingFluxDefinitions(events)

    def compute(self, *, report_defs: list[str]) -> None:
        self.events.append(("compute", report_defs))


def test_run_solver_orders_mesh_setup_initialization_iteration_and_write(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    mesh = tmp_path / "tube.msh.h5"
    mesh.write_bytes(b"mesh")
    run_root = tmp_path / "run"
    events: list[tuple[object, ...]] = []
    file_tui = RecordingFileTui(events)
    report_definitions = RecordingReportDefinitions(events)
    session = SimpleNamespace(
        file=RecordingSettingsFile(events),
        tui=SimpleNamespace(
            file=file_tui,
            mesh=SimpleNamespace(check=lambda: events.append(("mesh_check",))),
            solve=SimpleNamespace(
                initialize=SimpleNamespace(
                    hyb_initialization=lambda: events.append(("hybrid_initialize",))
                )
            ),
        ),
        solution=SimpleNamespace(
            report_definitions=report_definitions,
            run_calculation=SimpleNamespace(
                iterate=lambda *, iter_count: events.append(("iterate", iter_count))
            ),
        ),
    )

    def fake_launch(**kwargs: object) -> tuple[object, object]:
        events.append(("launch", kwargs))
        run_root.mkdir(parents=True, exist_ok=True)
        (run_root / "fluent-123.trn").write_text(
            """
 iter  continuity  x-velocity  y-velocity  z-velocity
 1 1e-2 2e-3 3e-3 4e-3
 2 9e-3 2e-3 3e-3 4e-3
 3 8e-3 2e-3 3e-3 4e-3
 4 7e-3 2e-3 3e-3 4e-3
 5 6e-3 2e-3 3e-3 4e-3

 inlet-mass-flow
 inlet -0.25

 outlet-mass-flow
 outlet 0.24
""",
            encoding="utf-8",
        )
        return session, object()

    monkeypatch.setattr(solver_module, "launch_fluent_session", fake_launch)
    monkeypatch.setattr(
        solver_module,
        "close_fluent_session",
        lambda *args, **kwargs: events.append(("close",)),
    )
    monkeypatch.setattr(
        solver_module,
        "configure_isothermal_case",
        lambda active_session: events.append(("configure",))
        or {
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
        },
    )

    result = run_batterie_isothermal_solver(mesh, run_root, 5)

    event_names = [event[0] for event in events]
    assert event_names.index("read_mesh") < event_names.index("mesh_check")
    assert event_names.index("mesh_check") < event_names.index("configure")
    assert event_names.index("configure") < event_names.index("hybrid_initialize")
    assert event_names.index("hybrid_initialize") < event_names.index("iterate")
    assert event_names.index("iterate") < event_names.index("write_case_data")
    assert event_names.index("write_case_data") < event_names.index("close")
    assert report_definitions.flux["inlet-mass-flow"] == {
        "report_type": "flux-massflow",
        "boundaries": ["inlet"],
    }
    assert report_definitions.flux["outlet-mass-flow"] == {
        "report_type": "flux-massflow",
        "boundaries": ["outlet"],
    }
    assert result["ok"] is True
    assert result["acceptance"]["iteration_count_ok"] is True
