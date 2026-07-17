from __future__ import annotations

import json
import math
import re
import shutil
import sys
from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path

from fluent_automation.cases.car_external_aero.contracts import (
    load_car_geometry_approval,
)
from fluent_automation.local_ansys.config import FluentConfig
from fluent_automation.local_ansys.errors import (
    JobExecutionError,
    JobStage,
    job_stage_errors,
)
from fluent_automation.local_ansys.launcher import (
    close_fluent_session,
    launch_fluent_session,
)

FATAL_TRANSCRIPT_MARKERS = (
    "divergence detected",
    "floating point exception",
    "solver error",
    "fatal error",
)
WALL_ROLES = ("car_body", "wheels", "ground")


def _axis_vector(axis: str, sign: int = 1) -> list[float]:
    axes = {"x": 0, "y": 1, "z": 2}
    if axis not in axes or sign not in {-1, 1}:
        raise ValueError(f"invalid signed axis: {axis} {sign}")
    result = [0.0, 0.0, 0.0]
    result[axes[axis]] = float(sign)
    return result


def solver_setup_contract(approval) -> dict[str, object]:
    drag_vector = _axis_vector(
        str(approval.streamwise_axis), int(approval.streamwise_sign)
    )
    lift_vector = _axis_vector(str(approval.vertical_axis))
    return {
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
        "inlet_velocity_m_s": [30.0 * value for value in drag_vector],
        "inlet_turbulence_intensity": 0.01,
        "inlet_turbulent_viscosity_ratio": 10.0,
        "outlet_gauge_pressure_pa": 0.0,
        "stationary_no_slip_walls": ["car_body", "wheels", "ground"],
        "reference_area_m2": float(approval.frontal_area_m2),
        "reference_density_kg_m3": 1.225,
        "reference_velocity_m_s": 30.0,
        "drag_vector": drag_vector,
        "lift_vector": lift_vector,
    }


def validate_car_solver_inputs(
    case_path: Path,
    approval_path: Path,
    first_order_iterations: int,
    second_order_iterations: int,
) -> None:
    if not case_path.name.lower().endswith(".cas.h5"):
        raise ValueError(f"expected a .cas.h5 file: {case_path}")
    if not case_path.is_file() or case_path.stat().st_size <= 0:
        raise FileNotFoundError(case_path)
    if approval_path.suffix.lower() != ".json":
        raise ValueError(f"geometry approval must be JSON: {approval_path}")
    if not approval_path.is_file() or approval_path.stat().st_size <= 0:
        raise FileNotFoundError(approval_path)
    if (
        type(first_order_iterations) is not int
        or first_order_iterations != 50
        or type(second_order_iterations) is not int
        or second_order_iterations != 150
    ):
        raise ValueError(
            "iterations must be exactly 50 first-order and 150 second-order"
        )


def report_definition_contract(
    setup_contract: Mapping[str, object],
) -> dict[str, dict[str, object]]:
    return {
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
            "force_vector": list(setup_contract["drag_vector"]),
            "zones": ["car_body", "wheels"],
        },
        "lift": {
            "kind": "force",
            "force_vector": list(setup_contract["lift_vector"]),
            "zones": ["car_body", "wheels"],
        },
        "cd": {
            "kind": "drag",
            "force_vector": list(setup_contract["drag_vector"]),
            "zones": ["car_body", "wheels"],
        },
        "cl": {
            "kind": "lift",
            "force_vector": list(setup_contract["lift_vector"]),
            "zones": ["car_body", "wheels"],
        },
    }


def parse_report_file(text: str) -> dict[str, list[float] | list[int]]:
    header_match = re.search(
        r'^\s*\((?:[ \t]*"[^"]+")+[ \t]*\)[ \t]*$',
        text,
        re.MULTILINE,
    )
    if header_match is None:
        return {}
    names = re.findall(r'\"([^\"]+)\"', header_match.group(0))
    normalized = [
        "iteration" if name.lower() in {"iteration", "iter"} else name.lower()
        for name in names
    ]
    number = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
    result: dict[str, list[float] | list[int]] = {name: [] for name in normalized}
    for match in re.finditer(
        rf"^[ \t]*\(?({number}(?:[ \t]+{number})+)\)?[ \t]*$",
        text,
        re.MULTILINE,
    ):
        values = re.findall(number, match.group(1))
        if len(values) != len(normalized):
            continue
        for name, value in zip(normalized, values, strict=True):
            if name == "iteration":
                result[name].append(int(float(value)))
            else:
                result[name].append(float(value))
    return result if result.get("iteration") else {}


def parse_residual_history(text: str) -> dict[str, list[float] | list[int]]:
    header_match = re.search(
        r"^[ \t]*iter[ \t]+continuity[ \t]+([^\r\n]+)$",
        text,
        re.IGNORECASE | re.MULTILINE,
    )
    if header_match is None:
        return {}
    residual_names = ["continuity"]
    allowed = {"x-velocity", "y-velocity", "z-velocity", "k", "omega"}
    for name in header_match.group(1).split():
        if name.lower() not in allowed:
            break
        residual_names.append(name.lower())
    names = ["iteration", *residual_names]
    result: dict[str, list[float] | list[int]] = {name: [] for name in names}
    number = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
    row = re.compile(
        rf"^[ \t]*(\d+)((?:[ \t]+{number}){{{len(names) - 1}}})"
        rf"(?:[ \t]+.*)?$",
        re.MULTILINE,
    )
    for match in row.finditer(text, header_match.end()):
        values = re.findall(number, match.group(2))
        result["iteration"].append(int(match.group(1)))
        for name, value in zip(names[1:], values, strict=True):
            result[name].append(float(value))
    return result if result["iteration"] else {}


def parse_mass_flow_reports(text: str) -> dict[str, float]:
    number = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
    result: dict[str, float] = {}
    for report_name, boundary_name, key in (
        ("inlet-mass-flow", "inlet", "inlet_kg_s"),
        ("outlet-mass-flow", "outlet", "outlet_kg_s"),
    ):
        match = re.search(
            rf"^\s*{re.escape(report_name)}\s*$[\s\S]*?"
            rf"^\s*{re.escape(boundary_name)}\s+({number})\s*$",
            text,
            re.IGNORECASE | re.MULTILINE,
        )
        if match:
            result[key] = float(match.group(1))
    return result


def _finite_sequence(values: Sequence[object], *, minimum: int = 1) -> bool:
    return len(values) >= minimum and all(
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
        for value in values
    )


def _nonempty(path: Path) -> bool:
    return path.is_file() and path.stat().st_size > 0


def _wall_y_plus_reported(wall_y_plus: Mapping[str, object]) -> bool:
    if set(wall_y_plus) != {"car_body", "wheels", "ground"}:
        return False
    for stats in wall_y_plus.values():
        if not isinstance(stats, Mapping) or type(stats.get("count")) is not int:
            return False
        if int(stats["count"]) <= 0:
            return False
        for field in ("minimum", "maximum"):
            value = stats.get(field)
            if (
                not isinstance(value, (int, float))
                or isinstance(value, bool)
                or not math.isfinite(float(value))
            ):
                return False
    return True


def solver_acceptance(
    *,
    setup: Mapping[str, object],
    initialized: bool,
    first_order_iterations: int,
    second_order_iterations: int,
    completed_iterations: int,
    inlet_mass_flow: float,
    outlet_mass_flow: float,
    cd_history: Sequence[float],
    cl_history: Sequence[float],
    residual_history: Mapping[str, Sequence[float]],
    fatal_markers: Sequence[str],
    wall_y_plus: Mapping[str, object],
    case_path: Path,
    data_path: Path,
) -> dict[str, object]:
    mass_scale = max(abs(float(inlet_mass_flow)), abs(float(outlet_mass_flow)))
    mass_imbalance_percent = (
        abs(float(inlet_mass_flow) + float(outlet_mass_flow)) / mass_scale * 100.0
        if mass_scale > 0.0
        else math.inf
    )
    cd_last_20 = [float(value) for value in cd_history[-20:]]
    cd_scale = (
        abs(sum(cd_last_20) / len(cd_last_20)) if cd_last_20 else 0.0
    )
    cd_relative_range = (
        (max(cd_last_20) - min(cd_last_20)) / cd_scale
        if cd_scale > 0.0
        else math.inf
    )
    histories_finite = (
        _finite_sequence(cd_history, minimum=20)
        and _finite_sequence(cl_history, minimum=20)
        and bool(residual_history)
        and all(_finite_sequence(values) for values in residual_history.values())
    )
    iterations_exact = (
        type(first_order_iterations) is int
        and first_order_iterations == 50
        and type(second_order_iterations) is int
        and second_order_iterations == 150
        and type(completed_iterations) is int
        and completed_iterations == 200
    )
    setup_exact = setup.get("contract_exact") is True
    mass_balanced = math.isfinite(mass_imbalance_percent) and (
        mass_imbalance_percent < 1.0
    )
    cd_stable = (
        histories_finite
        and len(cd_last_20) == 20
        and math.isfinite(cd_relative_range)
        and cd_relative_range <= 0.10
    )
    wall_y_plus_reported = _wall_y_plus_reported(wall_y_plus)
    files_nonempty = _nonempty(case_path) and _nonempty(data_path)
    ok = all(
        (
            setup_exact,
            initialized,
            iterations_exact,
            histories_finite,
            not fatal_markers,
            mass_balanced,
            cd_stable,
            wall_y_plus_reported,
            files_nonempty,
        )
    )
    return {
        "ok": ok,
        "setup_exact": setup_exact,
        "initialized": initialized,
        "iterations_exact": iterations_exact,
        "histories_finite": histories_finite,
        "no_fatal_markers": not fatal_markers,
        "mass_imbalance_percent": mass_imbalance_percent,
        "mass_balanced": mass_balanced,
        "cd_relative_range": cd_relative_range,
        "cd_stable": cd_stable,
        "wall_y_plus_reported": wall_y_plus_reported,
        "files_nonempty": files_nonempty,
    }


def _write_json(path: Path, payload: object) -> None:
    with job_stage_errors(JobStage.ARTIFACT_VALIDATION):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False, default=str),
            encoding="utf-8",
        )


def solver_artifact_paths(run_root: Path) -> dict[str, Path]:
    stem = "car-external-aero-000200"
    evidence = run_root / "evidence"
    solver = run_root / "solver"
    return {
        "base": solver / stem,
        "case": solver / f"{stem}.cas.h5",
        "data": solver / f"{stem}.dat.h5",
        "checkpoint": evidence / "solver-checkpoint.json",
        "acceptance": evidence / "acceptance.json",
        "setup_audit": evidence / "setup-audit.json",
        "report_history": evidence / "aero-history.out",
        "residual_history": evidence / "residual-history.json",
        "mass_flow": evidence / "mass-flow.json",
        "wall_y_plus": evidence / "wall-y-plus.json",
        "transcript": evidence / "solver-transcript.trn",
        "launch_report": evidence / "launch_report.json",
    }


def _zone_names_by_type(group) -> tuple[list[str], dict[str, str]]:
    names: list[str] = []
    zone_types: dict[str, str] = {}
    for zone_type in group.child_names:
        collection = getattr(group, zone_type)
        try:
            object_names = list(collection.get_object_names())
        except Exception:
            continue
        for name in object_names:
            if name not in zone_types:
                names.append(name)
                zone_types[name] = zone_type.replace("_", "-")
    return names, zone_types


def _setting_value(value):
    return value() if callable(value) else value


def _close_number(left: object, right: object) -> bool:
    try:
        return math.isclose(float(left), float(right), rel_tol=1e-9, abs_tol=1e-12)
    except (TypeError, ValueError):
        return False


def audit_car_solver_setup(session, approval) -> dict[str, object]:
    expected = solver_setup_contract(approval)
    cell_zone_names, _ = _zone_names_by_type(session.setup.cell_zone_conditions)
    _, boundary_zone_types = _zone_names_by_type(session.setup.boundary_conditions)
    fluid = session.setup.cell_zone_conditions.fluid["external-fluid"]
    air = session.setup.materials.fluid["air"]
    inlet = session.setup.boundary_conditions.velocity_inlet["inlet"]
    outlet = session.setup.boundary_conditions.pressure_outlet["outlet"]
    stationary_walls: list[str] = []
    for role in WALL_ROLES:
        state = session.setup.boundary_conditions.wall[role]()
        momentum = state.get("momentum", {}) if isinstance(state, dict) else {}
        if not bool(momentum.get("moving", False)):
            stationary_walls.append(role)
    reference = session.setup.reference_values
    actual: dict[str, object] = {
        "solver_type": _setting_value(session.setup.general.solver.type),
        "time": _setting_value(session.setup.general.solver.time),
        "material": _setting_value(fluid.material),
        "density_kg_m3": _setting_value(air.density.value),
        "viscosity_pa_s": _setting_value(air.viscosity.value),
        "viscous_model": _setting_value(session.setup.models.viscous.model),
        "k_omega_model": _setting_value(
            session.setup.models.viscous.k_omega_model
        ),
        "energy": _setting_value(session.setup.models.energy.enabled),
        "cell_zone": cell_zone_names[0] if len(cell_zone_names) == 1 else cell_zone_names,
        "boundary_types": {
            role: boundary_zone_types.get(role)
            for role in expected["boundary_types"]
        },
        "inlet_velocity_m_s": [
            float(_setting_value(inlet.momentum.velocity.value)) * value
            for value in expected["drag_vector"]
        ],
        "inlet_turbulence_intensity": _setting_value(
            inlet.turbulence.turbulent_intensity
        ),
        "inlet_turbulent_viscosity_ratio": _setting_value(
            inlet.turbulence.turbulent_viscosity_ratio_real
        ),
        "outlet_gauge_pressure_pa": _setting_value(
            outlet.momentum.gauge_pressure.value
        ),
        "stationary_no_slip_walls": stationary_walls,
        "reference_area_m2": _setting_value(reference.area),
        "reference_density_kg_m3": _setting_value(reference.density),
        "reference_velocity_m_s": _setting_value(reference.velocity),
        "drag_vector": list(expected["drag_vector"]),
        "lift_vector": list(expected["lift_vector"]),
    }
    numeric_fields = {
        "density_kg_m3",
        "viscosity_pa_s",
        "inlet_turbulence_intensity",
        "inlet_turbulent_viscosity_ratio",
        "outlet_gauge_pressure_pa",
        "reference_area_m2",
        "reference_density_kg_m3",
        "reference_velocity_m_s",
    }
    exact = True
    for name, expected_value in expected.items():
        actual_value = actual.get(name)
        if name in numeric_fields:
            exact = exact and _close_number(actual_value, expected_value)
        elif name == "inlet_velocity_m_s":
            exact = exact and all(
                _close_number(left, right)
                for left, right in zip(actual_value, expected_value, strict=True)
            )
        else:
            exact = exact and actual_value == expected_value
    actual["contract_exact"] = exact
    return actual


def _set_inlet_turbulence(
    inlet, *, intensity: float, viscosity_ratio: float
) -> None:
    inlet.turbulence.turbulent_specification = (
        "Intensity and Viscosity Ratio"
    )
    inlet.turbulence.turbulent_intensity = intensity
    inlet.turbulence.turbulent_viscosity_ratio_real = viscosity_ratio


def configure_car_solver_case(session, approval) -> dict[str, object]:
    contract = solver_setup_contract(approval)
    session.setup.general.solver.type = contract["solver_type"]
    session.setup.general.solver.time = contract["time"]
    session.setup.models.energy.enabled = contract["energy"]
    session.setup.models.viscous.model = contract["viscous_model"]
    session.setup.models.viscous.k_omega_model = contract["k_omega_model"]
    air = session.setup.materials.fluid["air"]
    air.density.value = contract["density_kg_m3"]
    air.viscosity.value = contract["viscosity_pa_s"]
    session.setup.cell_zone_conditions.fluid["external-fluid"].material = "air"
    boundaries = session.setup.boundary_conditions
    for role, zone_type in contract["boundary_types"].items():
        boundaries.set_zone_type(zone_list=[role], new_type=zone_type)
    inlet = boundaries.velocity_inlet["inlet"]
    inlet.momentum.velocity.value = contract["reference_velocity_m_s"]
    _set_inlet_turbulence(
        inlet,
        intensity=float(contract["inlet_turbulence_intensity"]),
        viscosity_ratio=float(contract["inlet_turbulent_viscosity_ratio"]),
    )
    boundaries.pressure_outlet["outlet"].momentum.gauge_pressure.value = contract[
        "outlet_gauge_pressure_pa"
    ]
    reference = session.setup.reference_values
    reference.area = contract["reference_area_m2"]
    reference.density = contract["reference_density_kg_m3"]
    reference.velocity = contract["reference_velocity_m_s"]
    return audit_car_solver_setup(session, approval)


def _set_discretization(session, *, order: str) -> dict[str, str]:
    if order not in {"first", "second"}:
        raise ValueError(order)
    methods = session.solution.methods
    methods.p_v_coupling.flow_scheme = "SIMPLE"
    schemes = methods.discretization_scheme
    upwind = (
        "first-order-upwind" if order == "first" else "second-order-upwind"
    )
    applied = {
        "pressure": "standard" if order == "first" else "second-order",
        "mom": upwind,
        "k": upwind,
        "omega": upwind,
    }
    for name, value in applied.items():
        schemes[name] = value
    return applied


def _configure_reports(session, setup: Mapping[str, object], history_path: Path):
    definitions = session.solution.report_definitions
    contract = report_definition_contract(setup)
    for name, fields in contract.items():
        payload = {key: value for key, value in fields.items() if key != "kind"}
        getattr(definitions, fields["kind"])[name] = payload
    session.solution.monitor.report_files["aero-history"] = {
        "file_name": history_path.as_posix(),
        "frequency": 1,
        "frequency_of": "iteration",
        "report_defs": ["drag", "lift", "cd", "cl"],
        "print": True,
        "active": True,
    }
    return definitions


def _report_scalar(values: object, name: str) -> float:
    if not isinstance(values, dict):
        raise TypeError("report computation did not return a mapping")
    value = values[name]
    if isinstance(value, (list, tuple)):
        if not value:
            raise ValueError(f"report {name} returned no values")
        value = value[0]
    return float(value)


def _numbers(value: object) -> list[float]:
    if isinstance(value, Mapping):
        result: list[float] = []
        for child in value.values():
            result.extend(_numbers(child))
        return result
    if hasattr(value, "data"):
        return _numbers(value.data)
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        result = []
        for child in value:
            result.extend(_numbers(child))
        return result
    try:
        number = float(value)
    except (TypeError, ValueError):
        return []
    return [number] if math.isfinite(number) else []


def collect_wall_y_plus(session) -> dict[str, dict[str, float | int]]:
    field_data = getattr(session, "field_data", None)
    if field_data is None:
        field_data = session.fields.field_data
    result: dict[str, dict[str, float | int]] = {}
    for role in WALL_ROLES:
        values = field_data.get_scalar_field_data(
            field_name="y-plus", surfaces=[role], node_value=False
        )
        numbers = _numbers(values)
        if not numbers:
            raise ValueError(f"Wall Yplus returned no values for {role}")
        result[role] = {
            "count": len(numbers),
            "minimum": min(numbers),
            "maximum": max(numbers),
        }
    return result


def _latest_transcript(run_root: Path) -> Path | None:
    candidates = sorted(
        run_root.glob("fluent-*.trn"), key=lambda path: path.stat().st_mtime
    )
    return candidates[-1] if candidates else None


def _copy_report_history(source: Path, destination: Path) -> None:
    if source.is_file() and source.resolve() != destination.resolve():
        shutil.copy2(source, destination)
        return
    if source.is_file():
        return
    candidates = sorted(source.parent.glob(f"{source.name}*"))
    if candidates:
        shutil.copy2(candidates[-1], destination)


def run_car_solver(
    case_path: Path,
    approval_path: Path,
    run_root: Path,
    *,
    first_order_iterations: int,
    second_order_iterations: int,
) -> dict[str, object]:
    case_path = case_path.resolve()
    approval_path = approval_path.resolve()
    run_root = run_root.resolve()
    validate_car_solver_inputs(
        case_path,
        approval_path,
        first_order_iterations,
        second_order_iterations,
    )
    approval = load_car_geometry_approval(approval_path)
    paths = solver_artifact_paths(run_root)
    paths["case"].parent.mkdir(parents=True, exist_ok=True)
    paths["checkpoint"].parent.mkdir(parents=True, exist_ok=True)
    result: dict[str, object] = {
        "ok": False,
        "stage": "launch",
        "case_input": str(case_path),
        "geometry_approval": str(approval_path),
        "first_order_iterations": first_order_iterations,
        "second_order_iterations": second_order_iterations,
        "started_at": datetime.now().isoformat(timespec="seconds"),
    }
    _write_json(paths["checkpoint"], result)

    session = None
    launch_report = None
    setup: dict[str, object] = {}
    initialized = False
    first_order_schemes: dict[str, str] = {}
    second_order_schemes: dict[str, str] = {}
    mass_flow: dict[str, float] = {}
    wall_y_plus: dict[str, object] = {}
    try:
        session, launch_report = launch_fluent_session(
            config=FluentConfig.from_env(),
            mode="solver",
            cwd=run_root,
            ui_mode="no_gui_or_graphics",
            start_timeout=60,
            report_path=paths["launch_report"],
            extra_launch_kwargs={"start_transcript": True},
        )
        result["stage"] = "read-and-check-case"
        _write_json(paths["checkpoint"], result)
        try:
            session.file.read_case(file_name=case_path.as_posix())
            session.tui.mesh.check()
        except Exception as exc:
            raise JobExecutionError(JobStage.FILE_READ, str(exc)) from exc

        result["stage"] = "configure"
        _write_json(paths["checkpoint"], result)
        try:
            setup = configure_car_solver_case(session, approval)
            _write_json(paths["setup_audit"], setup)
            definitions = _configure_reports(session, setup, paths["report_history"])
            first_order_schemes = _set_discretization(session, order="first")
        except Exception as exc:
            raise JobExecutionError(JobStage.PHYSICS_SETUP, str(exc)) from exc

        result["stage"] = "initialize"
        _write_json(paths["checkpoint"], result)
        try:
            session.solution.initialization.hybrid_initialize()
            initialized = True
            result["stage"] = "first-order-iterations"
            _write_json(paths["checkpoint"], result)
            session.solution.run_calculation.iterate(
                iter_count=first_order_iterations
            )
            second_order_schemes = _set_discretization(session, order="second")
            result["stage"] = "second-order-iterations"
            _write_json(paths["checkpoint"], result)
            session.solution.run_calculation.iterate(
                iter_count=second_order_iterations
            )
            report_values = definitions.compute(
                report_defs=["inlet-mass-flow", "outlet-mass-flow"]
            )
            if isinstance(report_values, dict):
                mass_flow = {
                    "inlet_kg_s": _report_scalar(
                        report_values, "inlet-mass-flow"
                    ),
                    "outlet_kg_s": _report_scalar(
                        report_values, "outlet-mass-flow"
                    ),
                }
            wall_y_plus = collect_wall_y_plus(session)
            _write_json(paths["wall_y_plus"], wall_y_plus)
        except Exception as exc:
            raise JobExecutionError(JobStage.SOLVER_EXECUTION, str(exc)) from exc

        result["stage"] = "write-case-data"
        _write_json(paths["checkpoint"], result)
        try:
            session.tui.file.write_case_data(paths["base"].as_posix())
        except Exception as exc:
            raise JobExecutionError(JobStage.ARTIFACT_VALIDATION, str(exc)) from exc
    finally:
        if session is not None and launch_report is not None:
            primary_error = sys.exc_info()[1]
            try:
                close_fluent_session(
                    session, launch_report, report_path=paths["launch_report"]
                )
            except Exception:
                if primary_error is None:
                    raise

    with job_stage_errors(JobStage.ARTIFACT_VALIDATION):
        native_transcript = _latest_transcript(run_root)
        transcript_text = ""
        if native_transcript is not None:
            shutil.copy2(native_transcript, paths["transcript"])
            transcript_text = paths["transcript"].read_text(
                encoding="utf-8", errors="replace"
            )
        if not mass_flow:
            mass_flow = parse_mass_flow_reports(transcript_text)
        _write_json(paths["mass_flow"], mass_flow)
        _copy_report_history(paths["report_history"], paths["report_history"])
        report_history = parse_report_file(
            paths["report_history"].read_text(encoding="utf-8", errors="replace")
            if paths["report_history"].is_file()
            else ""
        )
        residual_history = parse_residual_history(transcript_text)
        _write_json(paths["residual_history"], residual_history)
        lowered = transcript_text.lower()
        fatal_markers = [
            marker for marker in FATAL_TRANSCRIPT_MARKERS if marker in lowered
        ]
        completed_iterations = int(
            (residual_history.get("iteration") or [-1])[-1]
        )
        acceptance = solver_acceptance(
            setup=setup,
            initialized=initialized,
            first_order_iterations=first_order_iterations,
            second_order_iterations=second_order_iterations,
            completed_iterations=completed_iterations,
            inlet_mass_flow=mass_flow.get("inlet_kg_s", math.nan),
            outlet_mass_flow=mass_flow.get("outlet_kg_s", math.nan),
            cd_history=report_history.get("cd", []),
            cl_history=report_history.get("cl", []),
            residual_history={
                name: values
                for name, values in residual_history.items()
                if name != "iteration"
            },
            fatal_markers=fatal_markers,
            wall_y_plus=wall_y_plus,
            case_path=paths["case"],
            data_path=paths["data"],
        )
        _write_json(paths["acceptance"], acceptance)
        result.update(
            ok=acceptance["ok"],
            stage="complete" if acceptance["ok"] else "acceptance-failed",
            setup=setup,
            first_order_schemes=first_order_schemes,
            second_order_schemes=second_order_schemes,
            acceptance=acceptance,
            artifacts={
                name: str(path)
                for name, path in paths.items()
                if name != "base"
            },
            finished_at=datetime.now().isoformat(timespec="seconds"),
        )
        _write_json(paths["checkpoint"], result)
        return result


__all__ = [
    "audit_car_solver_setup",
    "collect_wall_y_plus",
    "configure_car_solver_case",
    "parse_report_file",
    "parse_mass_flow_reports",
    "parse_residual_history",
    "report_definition_contract",
    "run_car_solver",
    "solver_acceptance",
    "solver_artifact_paths",
    "solver_setup_contract",
    "validate_car_solver_inputs",
]
