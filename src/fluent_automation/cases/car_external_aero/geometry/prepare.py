from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import asdict
from pathlib import Path

from fluent_automation.cases.car_external_aero.contracts import (
    CarGeometryApproval,
    sha256_file,
    validate_car_geometry_approval,
)
from fluent_automation.local_ansys.errors import JobStage, job_stage_errors
from fluent_automation.local_ansys.registry import WorkflowContext, WorkflowResult
from fluent_automation.local_ansys.spaceclaim.config import SpaceClaimConfig
from fluent_automation.local_ansys.spaceclaim.launcher import launch_spaceclaim_script
from fluent_automation.local_ansys.spaceclaim.reports import SpaceClaimLaunchReport

PREPARE_SCRIPT = (
    Path(__file__).resolve().parent
    / "spaceclaim_scripts"
    / "prepare_geometry.py"
)


def _normalized_role_stl(path: Path, role: str) -> str:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    active_name: str | None = None
    solid_count = 0
    for index, line in enumerate(lines):
        stripped = line.lstrip()
        if stripped == "solid" or stripped.startswith("solid "):
            if active_name is not None:
                raise ValueError(f"{role} STL contains nested ASCII solids")
            solid_count += 1
            active_name = f"{role}_{solid_count:03d}"
            lines[index] = f"solid {active_name}"
        elif stripped.startswith("endsolid"):
            if active_name is None:
                raise ValueError(f"{role} STL contains an unmatched endsolid")
            lines[index] = f"endsolid {active_name}"
            active_name = None
        elif active_name is None and stripped:
            raise ValueError(f"{role} STL contains data outside an ASCII solid")
    if solid_count == 0 or active_name is not None:
        raise ValueError(f"{role} STL is not a balanced ASCII STL")
    return "\n".join(lines) + "\n"


def combine_role_stls(role_paths: Mapping[str, Path], output: Path) -> None:
    expected = {"car_body", "wheels"}
    if set(role_paths) != expected:
        raise ValueError(f"role STL set must be exactly {sorted(expected)}")
    combined = "".join(
        _normalized_role_stl(role_paths[role], role)
        for role in ("car_body", "wheels")
    )
    output.write_text(combined, encoding="utf-8")


def inspect_ascii_stl_bounds(path: Path) -> dict[str, list[float]]:
    minimum = [float("inf")] * 3
    maximum = [float("-inf")] * 3
    vertex_count = 0
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            stripped = line.strip()
            if not stripped.startswith("vertex "):
                continue
            fields = stripped.split()
            if len(fields) != 4:
                raise ValueError(f"invalid ASCII STL vertex line: {stripped}")
            coordinates = [float(value) for value in fields[1:]]
            for axis, coordinate in enumerate(coordinates):
                minimum[axis] = min(minimum[axis], coordinate)
                maximum[axis] = max(maximum[axis], coordinate)
            vertex_count += 1
    if vertex_count == 0:
        raise ValueError(f"ASCII STL has no vertices: {path}")
    return {"min": minimum, "max": maximum}


def _read_json(path: Path) -> dict[str, object]:
    if not path.is_file() or path.stat().st_size <= 0:
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def evaluate_preparation_report(
    report: Mapping[str, object],
    approval: CarGeometryApproval,
    *,
    output_nonempty: bool,
    stl_bounds_mm: Mapping[str, object] | None = None,
) -> dict[str, object]:
    raw_repairs = report.get("applied_repairs", [])
    applied = (
        tuple(str(value) for value in raw_repairs)
        if isinstance(raw_repairs, list)
        else ()
    )
    repairs_within_approval = set(applied) <= set(approval.allowed_repairs)
    expected_roles = {"car_body", "wheels"}
    raw_role_counts = report.get("boundary_role_counts", {})
    role_counts = raw_role_counts if isinstance(raw_role_counts, Mapping) else {}
    exact_roles = set(role_counts) == expected_roles and all(
        type(count) is int and count > 0 for count in role_counts.values()
    )
    single_region_target = (
        report.get("external_fluid_region_target_count") == 1
    )
    retained_bodies_exact = report.get("retained_body_count") == len(
        approval.body_signatures
    )
    raw_vehicle_bounds = report.get("vehicle_bounds_mm", {})
    vehicle_bounds = (
        raw_vehicle_bounds
        if isinstance(raw_vehicle_bounds, Mapping)
        else {}
    )
    measured_stl_bounds = stl_bounds_mm or vehicle_bounds

    def bounds_match() -> bool:
        try:
            return all(
                abs(
                    float(vehicle_bounds[key][axis])
                    - float(measured_stl_bounds[key][axis])
                )
                <= 0.5
                for key in ("min", "max")
                for axis in range(3)
            )
        except (KeyError, IndexError, TypeError, ValueError):
            return False

    axis_index = {"x": 0, "y": 1, "z": 2}
    try:
        streamwise = axis_index[approval.streamwise_axis]
        vertical = axis_index[approval.vertical_axis]
        vehicle_length_mm = abs(
            float(vehicle_bounds["max"][streamwise])
            - float(vehicle_bounds["min"][streamwise])
        )
        ground_coordinate_mm = float(vehicle_bounds["min"][vertical])
        approved_dimensions_match = all(
            (
                abs(vehicle_length_mm - approval.vehicle_length_mm) <= 0.5,
                abs(ground_coordinate_mm - approval.ground_coordinate_mm) <= 0.5,
            )
        )
    except (KeyError, IndexError, TypeError, ValueError):
        approved_dimensions_match = False
    stl_matches_spaceclaim_bounds = bounds_match()
    ok = all(
        (
            report.get("ok") is True,
            report.get("api_version") == "V241",
            report.get("route") == approval.approved_route,
            report.get("source_sha256") == approval.source_sha256,
            repairs_within_approval,
            exact_roles,
            single_region_target,
            retained_bodies_exact,
            report.get("role_stls_exported") is True,
            output_nonempty,
            report.get("round_trip_consistent") is True,
            stl_matches_spaceclaim_bounds,
            approved_dimensions_match,
        )
    )
    return {
        "ok": ok,
        "ready_for_meshing": ok,
        "repairs_within_approval": repairs_within_approval,
        "exact_boundary_roles": exact_roles,
        "single_external_fluid_region_target": single_region_target,
        "retained_bodies_exact": retained_bodies_exact,
        "role_stls_exported": report.get("role_stls_exported") is True,
        "round_trip_consistent": report.get("round_trip_consistent") is True,
        "stl_matches_spaceclaim_bounds": stl_matches_spaceclaim_bounds,
        "approved_dimensions_match": approved_dimensions_match,
        "spaceclaim_vehicle_bounds_mm": vehicle_bounds,
        "stl_bounds_mm": measured_stl_bounds,
    }


def run_geometry_prepare(
    context: WorkflowContext,
    *,
    launch_function: Callable[..., SpaceClaimLaunchReport] = launch_spaceclaim_script,
) -> WorkflowResult:
    source = Path(str(context.job.inputs["source_geometry"])).resolve()
    audit_manifest = Path(str(context.job.inputs["audit_manifest"])).resolve()
    approval_path = Path(str(context.job.inputs["geometry_approval"])).resolve()
    approval = validate_car_geometry_approval(
        approval_path, source, audit_manifest
    )
    source_hash_before = sha256_file(source)

    artifacts_root = context.run_root / "artifacts"
    artifacts_root.mkdir(parents=True, exist_ok=True)
    prepared_geometry = artifacts_root / "car-fault-tolerant-surfaces.scdoc"
    role_surface_snapshot = artifacts_root / "role-surface-assembly.scdoc"
    role_export_snapshots = {
        "car_body": artifacts_root / "car-body-export.scdoc",
        "wheels": artifacts_root / "wheels-export.scdoc",
    }
    prepared_stl = artifacts_root / "car-fault-tolerant-surfaces.stl"
    role_stls = {
        "car_body": artifacts_root / "car-body.stl",
        "wheels": artifacts_root / "wheels.stl",
    }
    preparation_report = artifacts_root / "preparation-report.json"
    boundary_manifest = artifacts_root / "boundary-manifest.json"
    reload_report = artifacts_root / "reload-report.json"
    script_output = context.run_root / "logs" / "spaceclaim-script.log"
    launch_report = context.run_root / "evidence" / "spaceclaim-launch-report.json"
    request = {
        "schema_version": 1,
        "operation": "car_geometry_prepare",
        "source_path": str(source),
        "audit_manifest_path": str(audit_manifest),
        "approval_path": str(approval_path),
        "approval": asdict(approval),
        "prepared_geometry_path": str(prepared_geometry.resolve()),
        "role_surface_snapshot_path": str(role_surface_snapshot.resolve()),
        "role_export_snapshot_paths": {
            role: str(path.resolve())
            for role, path in role_export_snapshots.items()
        },
        "role_stl_paths": {
            role: str(path.resolve()) for role, path in role_stls.items()
        },
        "preparation_report_path": str(preparation_report.resolve()),
        "boundary_manifest_path": str(boundary_manifest.resolve()),
        "reload_report_path": str(reload_report.resolve()),
    }
    (context.run_root / "spaceclaim_request.json").write_text(
        json.dumps(request, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    launch_function(
        config=SpaceClaimConfig.from_env(),
        script_path=PREPARE_SCRIPT,
        run_root=context.run_root,
        script_output=script_output,
        report_path=launch_report,
        install_roots=context.policy.ansys_install_roots,
    )

    with job_stage_errors(JobStage.ARTIFACT_VALIDATION):
        combine_role_stls(role_stls, prepared_stl)
        stl_bounds_mm = inspect_ascii_stl_bounds(prepared_stl)

    report = _read_json(preparation_report)
    source_hash_after = sha256_file(source)
    source_unchanged = source_hash_before == source_hash_after
    required_paths = (
        prepared_geometry,
        role_surface_snapshot,
        *role_export_snapshots.values(),
        prepared_stl,
        *role_stls.values(),
        preparation_report,
        boundary_manifest,
        reload_report,
        launch_report,
        script_output,
    )
    required_artifacts_complete = all(
        path.is_file() and path.stat().st_size > 0 for path in required_paths
    )
    acceptance = evaluate_preparation_report(
        report,
        approval,
        output_nonempty=(
            prepared_geometry.is_file() and prepared_geometry.stat().st_size > 0
        ),
        stl_bounds_mm=stl_bounds_mm,
    )
    acceptance.update(
        {
            "ok": bool(acceptance["ok"] and source_unchanged and required_artifacts_complete),
            "ready_for_meshing": bool(
                acceptance["ready_for_meshing"]
                and source_unchanged
                and required_artifacts_complete
            ),
            "source_unchanged": source_unchanged,
            "source_sha256": source_hash_before,
            "geometry_approval_valid": True,
            "approved_route": approval.approved_route,
            "required_artifacts_complete": required_artifacts_complete,
        }
    )
    return WorkflowResult(
        ok=bool(acceptance["ok"]),
        acceptance=acceptance,
        artifacts={
            "prepared_geometry": str(prepared_geometry),
            "role_surface_snapshot": str(role_surface_snapshot),
            "car_body_export_snapshot": str(
                role_export_snapshots["car_body"]
            ),
            "wheels_export_snapshot": str(role_export_snapshots["wheels"]),
            "prepared_stl": str(prepared_stl),
            "car_body_stl": str(role_stls["car_body"]),
            "wheels_stl": str(role_stls["wheels"]),
            "preparation_report": str(preparation_report),
            "boundary_manifest": str(boundary_manifest),
            "reload_report": str(reload_report),
            "launch_report": str(launch_report),
            "script_output": str(script_output),
        },
    )


__all__ = [
    "PREPARE_SCRIPT",
    "combine_role_stls",
    "evaluate_preparation_report",
    "inspect_ascii_stl_bounds",
    "run_geometry_prepare",
]
