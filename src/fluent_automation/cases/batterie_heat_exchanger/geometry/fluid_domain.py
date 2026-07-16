from __future__ import annotations

import json
import math
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from fluent_automation.cases.batterie_heat_exchanger.geometry.audit import (
    sha256_file,
)
from fluent_automation.cases.batterie_heat_exchanger.geometry.centerline import (
    build_centerline_path,
    centerline_path_is_complete,
)
from fluent_automation.local_ansys.approval import validate_geometry_approval
from fluent_automation.local_ansys.registry import WorkflowContext, WorkflowResult
from fluent_automation.local_ansys.spaceclaim.config import SpaceClaimConfig
from fluent_automation.local_ansys.spaceclaim.launcher import launch_spaceclaim_script
from fluent_automation.local_ansys.spaceclaim.reports import SpaceClaimLaunchReport

BUILD_FLUID_SCRIPT = (
    Path(__file__).resolve().parent
    / "spaceclaim_scripts"
    / "build_fluid.py"
)
BUILD_FLUID_CHECKS = frozenset(
    {
        "create_profile",
        "create_trajectory",
        "sweep_fluid_body",
        "remove_helpers",
        "measure_fluid_body",
        "name_boundaries",
        "save_snapshot",
        "reload_snapshot",
        "point_containment",
        "export_view",
    }
)
POINT_TOLERANCE_MM = 0.01
EXPECTED_SEGMENT_COUNT = 15
APPROVAL_CONTRACT_VERSION = 1
APPROVED_ROUTE = "centerline-sweep-d20-v1"
TRUSTED_GEOMETRY_APPROVAL = Path(__file__).resolve().parents[1] / "approved_geometry.json"


def _read_json(path: Path) -> dict[str, object]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected a JSON object: {path}")
    return payload


def _vector(value: object) -> list[float]:
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError("expected a three-component vector")
    if not all(
        isinstance(item, (int, float))
        and not isinstance(item, bool)
        and math.isfinite(float(item))
        for item in value
    ):
        raise ValueError("vector contains a non-finite component")
    return [float(item) for item in value]


def _distance(left: Sequence[float], right: Sequence[float]) -> float:
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(left, right, strict=True)))


def _normalize(value: Sequence[float]) -> list[float]:
    length = math.sqrt(sum(item * item for item in value))
    if length <= 0.0:
        raise ValueError("cannot normalize a zero vector")
    return [item / length for item in value]


def _subtract(left: Sequence[float], right: Sequence[float]) -> list[float]:
    return [a - b for a, b in zip(left, right, strict=True)]


def _add(left: Sequence[float], right: Sequence[float]) -> list[float]:
    return [a + b for a, b in zip(left, right, strict=True)]


def _scale(value: Sequence[float], factor: float) -> list[float]:
    return [item * factor for item in value]


def _perpendicular(direction: Sequence[float]) -> list[float]:
    candidate = [0.0, 0.0, 1.0]
    if abs(sum(a * b for a, b in zip(direction, candidate, strict=True))) > 0.9:
        candidate = [0.0, 1.0, 0.0]
    projection = sum(
        a * b for a, b in zip(candidate, direction, strict=True)
    )
    return _normalize(
        [
            value - projection * axis
            for value, axis in zip(candidate, direction, strict=True)
        ]
    )


def _same_point(left: Sequence[float], right: Sequence[float]) -> bool:
    return _distance(left, right) <= POINT_TOLERANCE_MM


def build_sweep_spec(
    centerline_path: Mapping[str, object], *, inner_diameter_mm: float
) -> dict[str, object]:
    if centerline_path.get("ok") is not True or centerline_path.get(
        "ready_for_centerline_sweep"
    ) is not True:
        raise ValueError("centerline path is not approved for sweep")
    if not math.isfinite(inner_diameter_mm) or inner_diameter_mm <= 0.0:
        raise ValueError("inner diameter must be a positive finite number")
    ordered_signatures = centerline_path.get("ordered_edge_signatures")
    ordered_node_ids = centerline_path.get("ordered_node_ids")
    edges_raw = centerline_path.get("edges")
    nodes_raw = centerline_path.get("nodes")
    if not all(
        (
            isinstance(ordered_signatures, list),
            isinstance(ordered_node_ids, list),
            isinstance(edges_raw, list),
            isinstance(nodes_raw, list),
        )
    ):
        raise ValueError("centerline ordering evidence is incomplete")
    if len(ordered_node_ids) != len(ordered_signatures) + 1:
        raise ValueError("ordered nodes and edges do not form a path")
    edges = {
        edge["signature"]: edge
        for edge in edges_raw
        if isinstance(edge, Mapping) and isinstance(edge.get("signature"), str)
    }
    nodes = {
        node["node_id"]: _vector(node.get("point_mm"))
        for node in nodes_raw
        if isinstance(node, Mapping) and isinstance(node.get("node_id"), int)
    }
    segments: list[dict[str, object]] = []
    for index, signature in enumerate(ordered_signatures):
        if not isinstance(signature, str) or signature not in edges:
            raise ValueError("ordered edge signature is missing from evidence")
        start_id = ordered_node_ids[index]
        end_id = ordered_node_ids[index + 1]
        if start_id not in nodes or end_id not in nodes:
            raise ValueError("ordered node is missing from evidence")
        start = nodes[start_id]
        end = nodes[end_id]
        edge = edges[signature]
        geometry_type = edge.get("geometry_type")
        expected_length = float(edge.get("length_mm", 0.0))
        if geometry_type == "Cylinder":
            segment = {
                "signature": signature,
                "kind": "line",
                "start_mm": start,
                "end_mm": end,
                "expected_length_mm": expected_length,
            }
        elif geometry_type == "Torus":
            endpoints = edge.get("endpoints_mm")
            frame = edge.get("frame")
            direction = edge.get("direction_from_endpoint_a")
            if not isinstance(endpoints, list) or len(endpoints) != 2:
                raise ValueError("arc endpoints are incomplete")
            if not isinstance(frame, Mapping):
                raise ValueError("arc frame is incomplete")
            endpoint_a = _vector(endpoints[0])
            if _same_point(start, endpoint_a):
                traverse_direction = direction
            elif _same_point(end, endpoint_a):
                traverse_direction = (
                    "cw" if direction == "ccw" else "ccw"
                )
            else:
                raise ValueError("ordered arc does not match carrier endpoints")
            if traverse_direction not in {"ccw", "cw"}:
                raise ValueError("arc direction is not resolved")
            axis = _vector(frame.get("dir_z"))
            if traverse_direction == "cw":
                axis = [-value for value in axis]
            segment = {
                "signature": signature,
                "kind": "arc",
                "start_mm": start,
                "end_mm": end,
                "center_mm": _vector(frame.get("origin_mm")),
                "axis": axis,
                "expected_length_mm": expected_length,
            }
        else:
            raise ValueError("unsupported centerline geometry type")
        segments.append(segment)
    if not segments:
        raise ValueError("centerline path has no segments")
    start = _vector(segments[0]["start_mm"])
    first_end = _vector(segments[0]["end_mm"])
    start_tangent = _normalize(_subtract(first_end, start))
    profile_radius = inner_diameter_mm / 2.0
    inside_probe = _add(start, _scale(start_tangent, profile_radius))
    outside_probe = _add(
        inside_probe,
        _scale(_perpendicular(start_tangent), profile_radius + 2.0),
    )
    total_length = sum(float(segment["expected_length_mm"]) for segment in segments)
    expected_from_path = float(centerline_path.get("total_path_length_mm", 0.0))
    if not math.isclose(total_length, expected_from_path, abs_tol=1.0e-6):
        raise ValueError("ordered segment lengths do not match total path length")
    return {
        "ok": True,
        "profile_radius_mm": profile_radius,
        "segment_count": len(segments),
        "segments": segments,
        "start_tangent": start_tangent,
        "inside_probe_mm": inside_probe,
        "outside_probe_mm": outside_probe,
        "total_path_length_mm": total_length,
        "expected_volume_mm3": math.pi * profile_radius**2 * total_length,
    }


def run_fluid_domain_build(
    context: WorkflowContext,
    *,
    launch_function: Callable[..., SpaceClaimLaunchReport] = launch_spaceclaim_script,
    centerline_builder: Callable[
        [Mapping[str, object], Mapping[str, object]], dict[str, object]
    ] = build_centerline_path,
    centerline_validator: Callable[..., bool] = centerline_path_is_complete,
    trusted_approval_path: Path = TRUSTED_GEOMETRY_APPROVAL,
) -> WorkflowResult:
    source = Path(str(context.job.inputs["source_geometry"])).resolve()
    measurement_path = Path(str(context.job.inputs["measurement"])).resolve()
    inventory_path = Path(
        str(context.job.inputs["centerline_surface_inventory"])
    ).resolve()
    approval_path = Path(str(context.job.inputs["geometry_approval"])).resolve()
    if approval_path != trusted_approval_path.resolve():
        raise ValueError(
            "geometry_approval must reference the case-packaged trusted approval"
        )
    source_hash_before = sha256_file(source)
    approval = validate_geometry_approval(
        approval_path,
        source,
        case_id="batterie_heat_exchanger",
        contract_version=APPROVAL_CONTRACT_VERSION,
        approved_route=APPROVED_ROUTE,
    )
    measurement = _read_json(measurement_path)
    inventory = _read_json(inventory_path)
    centerline_path = centerline_builder(inventory, measurement)
    centerline_path_ok = centerline_validator(
        centerline_path,
        source_sha256=source_hash_before,
        measurement_path=str(measurement_path),
    )
    source_evidence_matches = all(
        (
            measurement.get("source_sha256") == source_hash_before,
            inventory.get("source_sha256") == source_hash_before,
        )
    )
    inner_diameter = measurement.get("inner_diameter_mm")
    if not isinstance(inner_diameter, (int, float)) or isinstance(
        inner_diameter, bool
    ):
        raise ValueError("measurement does not contain a numeric inner diameter")
    sweep_spec = build_sweep_spec(
        centerline_path, inner_diameter_mm=float(inner_diameter)
    )

    artifacts_root = context.run_root / "artifacts"
    centerline_path_file = artifacts_root / "centerline-path-used.json"
    result_path = artifacts_root / "fluid-domain-build.json"
    scdoc_path = artifacts_root / "fluid-domain.scdoc"
    view_path = artifacts_root / "fluid-domain.png"
    centerline_path_file.write_text(
        json.dumps(centerline_path, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    script_output = context.run_root / "logs" / "spaceclaim-script.log"
    launch_report = context.run_root / "evidence" / "spaceclaim-launch-report.json"
    request = {
        "schema_version": 1,
        "operation": "batterie_build_fluid",
        "source_sha256": source_hash_before,
        "approval_source_sha256": approval.source_sha256,
        "approval_contract_version": approval.workflow_contract_version,
        "approved_route": approval.approved_route,
        "result_path": str(result_path.resolve()),
        "scdoc_path": str(scdoc_path.resolve()),
        "view_path": str(view_path.resolve()),
        "sweep_spec": sweep_spec,
    }
    (context.run_root / "spaceclaim_request.json").write_text(
        json.dumps(request, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    launch_function(
        config=SpaceClaimConfig.from_env(),
        script_path=BUILD_FLUID_SCRIPT,
        run_root=context.run_root,
        script_output=script_output,
        report_path=launch_report,
        install_roots=context.policy.ansys_install_roots,
    )
    build_report = _read_json(result_path)
    source_hash_after = sha256_file(source)
    source_unchanged = source_hash_before == source_hash_after
    checks = build_report.get("checks")
    checks = checks if isinstance(checks, Mapping) else {}
    exact_checks = set(checks) == BUILD_FLUID_CHECKS
    checks_passed = sum(value is True for value in checks.values())
    required_files = (result_path, scdoc_path, view_path, launch_report, script_output)
    required_artifacts_complete = all(
        path.is_file() and path.stat().st_size > 0 for path in required_files
    )
    ready_for_meshing = all(
        (
            build_report.get("ok") is True,
            build_report.get("ready_for_meshing") is True,
            build_report.get("api_version") == "V241",
            exact_checks,
            checks_passed == len(BUILD_FLUID_CHECKS),
            source_unchanged,
            source_evidence_matches,
            approval.source_sha256 == source_hash_before,
            centerline_path_ok,
            sweep_spec["segment_count"] == EXPECTED_SEGMENT_COUNT,
            required_artifacts_complete,
        )
    )
    acceptance = {
        "ok": ready_for_meshing,
        "ready_for_meshing": ready_for_meshing,
        "api_version": build_report.get("api_version"),
        "checks_passed": checks_passed,
        "checks_total": len(BUILD_FLUID_CHECKS),
        "source_unchanged": source_unchanged,
        "source_evidence_matches": source_evidence_matches,
        "geometry_approval_valid": True,
        "approval_source_sha256": approval.source_sha256,
        "approval_contract_version": approval.workflow_contract_version,
        "approved_route": approval.approved_route,
        "source_sha256": source_hash_before,
        "centerline_path_complete": centerline_path_ok,
        "segment_count": sweep_spec["segment_count"],
        "total_path_length_mm": sweep_spec["total_path_length_mm"],
        "expected_volume_mm3": sweep_spec["expected_volume_mm3"],
        "measured_volume_mm3": (
            build_report.get("measurements", {}).get("measured_volume_mm3")
            if isinstance(build_report.get("measurements"), Mapping)
            else None
        ),
        "required_artifacts_complete": required_artifacts_complete,
    }
    return WorkflowResult(
        ok=ready_for_meshing,
        acceptance=acceptance,
        artifacts={
            "centerline_path": str(centerline_path_file),
            "build_report": str(result_path),
            "scdoc": str(scdoc_path),
            "view": str(view_path),
            "launch_report": str(launch_report),
            "script_output": str(script_output),
        },
    )


__all__ = [
    "BUILD_FLUID_CHECKS",
    "BUILD_FLUID_SCRIPT",
    "build_sweep_spec",
    "run_fluid_domain_build",
]
