from __future__ import annotations

import json
import math
import shutil
from collections.abc import Callable, Mapping
from pathlib import Path

from fluent_automation.cases.batterie_heat_exchanger.geometry.audit import (
    sha256_file,
)
from fluent_automation.cases.batterie_heat_exchanger.geometry.centerline import (
    build_centerline_path,
    centerline_path_is_complete,
)
from fluent_automation.cases.batterie_heat_exchanger.geometry.contracts import (
    evaluate_measurement_report,
)
from fluent_automation.local_ansys.registry import WorkflowContext, WorkflowResult
from fluent_automation.local_ansys.spaceclaim.config import SpaceClaimConfig
from fluent_automation.local_ansys.spaceclaim.launcher import launch_spaceclaim_script
from fluent_automation.local_ansys.spaceclaim.reports import SpaceClaimLaunchReport

MEASUREMENT_SCRIPT = (
    Path(__file__).resolve().parent
    / "spaceclaim_scripts"
    / "measure_coil.py"
)
VIEW_NAMES = (
    "trimetric",
    "front",
    "right",
    "top",
    "annular_candidates",
    "review_terminals",
    "review_inner_component_1",
    "review_inner_component_2",
    "review_first_blocking_caps",
    "review_all_caps",
    "review_centerline_surfaces",
)
REVIEW_GROUP_NAMES = (
    "review_terminal_1",
    "review_terminal_2",
    "review_inner_component_1",
    "review_inner_component_2",
    "review_planar_candidates",
    "review_first_blocking_caps",
)
FORBIDDEN_REVIEW_ACTIONS = {
    "Stitch",
    "Combine",
    "Fill",
    "Volume Extract",
    "Delete",
}
CAP_COUNT = 12
CAP_CLASSIFICATIONS = {"void_to_solid", "void_to_void", "solid_to_solid"}
CENTERLINE_RADIUS_TOLERANCE_MM = 0.01
CENTERLINE_GEOMETRY_TYPES = {"Cylinder", "Torus"}


def _read_json(path: Path) -> dict[str, object]:
    if not path.is_file() or path.stat().st_size == 0:
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _review_manifest_is_complete(
    manifest: Mapping[str, object],
    *,
    source_sha256: str,
    measurement_path: Path,
) -> bool:
    counts = manifest.get("group_member_counts")
    if not isinstance(counts, Mapping) or set(counts) != set(REVIEW_GROUP_NAMES):
        return False
    counts_are_positive = all(
        type(value) is int and value > 0 for value in counts.values()
    )
    forbidden_actions = manifest.get("forbidden_actions")
    return all(
        (
            manifest.get("ok") is True,
            manifest.get("source_sha256") == source_sha256,
            manifest.get("measurement_path")
            == str(measurement_path.resolve()),
            manifest.get("review_order") == list(REVIEW_GROUP_NAMES),
            isinstance(forbidden_actions, list),
            set(forbidden_actions or ()) == FORBIDDEN_REVIEW_ACTIONS,
            counts_are_positive,
        )
    )


def _finite_number(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _cap_record_is_complete(
    record: object,
    *,
    inner_diameter_mm: float,
    offsets: list[float],
) -> bool:
    if not isinstance(record, Mapping):
        return False
    diameter = record.get("diameter_mm")
    area = record.get("area_mm2")
    center = record.get("center_mm")
    normal = record.get("normal")
    adjacent = record.get("adjacent_geometry_types")
    probes = record.get("probes")
    if not all(
        (
            isinstance(record.get("signature"), str),
            bool(record.get("signature")),
            _finite_number(diameter),
            abs(float(diameter) - inner_diameter_mm)
            <= max(1.0e-6, abs(inner_diameter_mm) * 1.0e-9),
            _finite_number(area),
            float(area) > 0.0,
            isinstance(center, list),
            len(center or ()) == 3,
            all(_finite_number(value) for value in center or ()),
            isinstance(normal, list),
            len(normal or ()) == 3,
            all(_finite_number(value) for value in normal or ()),
            isinstance(adjacent, list),
            bool(adjacent),
            all(isinstance(value, str) and value for value in adjacent or ()),
            isinstance(probes, list),
            len(probes or ()) == len(offsets),
        )
    ):
        return False
    pairs: list[tuple[bool, bool]] = []
    for expected_offset, probe in zip(offsets, probes, strict=True):
        if not isinstance(probe, Mapping):
            return False
        offset = probe.get("offset_mm")
        plus = probe.get("plus_inside")
        minus = probe.get("minus_inside")
        if not all(
            (
                _finite_number(offset),
                abs(float(offset) - expected_offset) <= 1.0e-9,
                type(plus) is bool,
                type(minus) is bool,
            )
        ):
            return False
        pairs.append((plus, minus))
    if all(plus is False and minus is False for plus, minus in pairs):
        derived = "void_to_void"
    elif all(plus is True and minus is True for plus, minus in pairs):
        derived = "solid_to_solid"
    elif all(plus is not minus for plus, minus in pairs):
        derived = "void_to_solid"
    else:
        return False
    return record.get("classification") == derived


def _cap_occupancy_is_complete(
    payload: Mapping[str, object],
    *,
    source_sha256: str,
    measurement_path: Path,
    inner_diameter_mm: object,
) -> bool:
    if not _finite_number(inner_diameter_mm) or float(inner_diameter_mm) <= 0:
        return False
    offsets_raw = payload.get("probe_offsets_mm")
    if not isinstance(offsets_raw, list) or len(offsets_raw) < 2:
        return False
    if not all(_finite_number(value) and float(value) > 0 for value in offsets_raw):
        return False
    offsets = [float(value) for value in offsets_raw]
    if offsets != sorted(set(offsets)):
        return False
    distribution = payload.get("distribution")
    records = payload.get("records")
    if not all(
        (
            payload.get("ok") is True,
            payload.get("measurement_source")
            == "spaceclaim-v241-point-containment",
            payload.get("source_sha256") == source_sha256,
            payload.get("measurement_path") == str(measurement_path.resolve()),
            payload.get("candidate_count") == CAP_COUNT,
            isinstance(distribution, Mapping),
            distribution.get("column_count") == 2
            if isinstance(distribution, Mapping)
            else False,
            distribution.get("level_counts") == [6, 6]
            if isinstance(distribution, Mapping)
            else False,
            isinstance(records, list),
            len(records or ()) == CAP_COUNT,
        )
    ):
        return False
    signatures = [record.get("signature") for record in records]
    return len(set(signatures)) == CAP_COUNT and all(
        _cap_record_is_complete(
            record,
            inner_diameter_mm=float(inner_diameter_mm),
            offsets=offsets,
        )
        and record.get("classification") in CAP_CLASSIFICATIONS
        for record in records
    )


def _vector3_is_finite(value: object) -> bool:
    return (
        isinstance(value, list)
        and len(value) == 3
        and all(_finite_number(item) for item in value)
    )


def _centerline_surface_record_is_complete(
    record: object,
    *,
    expected_radius_mm: float,
    expected_diameter_mm: float,
) -> bool:
    if not isinstance(record, Mapping):
        return False
    geometry_type = record.get("geometry_type")
    frame = record.get("frame")
    circles = record.get("boundary_circles")
    path_radius = record.get("path_radius_mm")
    if not all(
        (
            isinstance(record.get("face_key"), str),
            bool(record.get("face_key")),
            isinstance(record.get("carrier_signature"), str),
            bool(record.get("carrier_signature")),
            geometry_type in CENTERLINE_GEOMETRY_TYPES,
            _finite_number(record.get("area_mm2")),
            float(record.get("area_mm2", 0.0)) > 0.0,
            _vector3_is_finite(record.get("face_center_mm")),
            isinstance(frame, Mapping),
            _vector3_is_finite(frame.get("origin_mm")),
            _vector3_is_finite(frame.get("dir_x")),
            _vector3_is_finite(frame.get("dir_y")),
            _vector3_is_finite(frame.get("dir_z")),
            _finite_number(record.get("pipe_radius_mm")),
            abs(float(record.get("pipe_radius_mm", 0.0)) - expected_radius_mm)
            <= CENTERLINE_RADIUS_TOLERANCE_MM,
            isinstance(circles, list),
            path_radius is None
            if geometry_type == "Cylinder"
            else _finite_number(path_radius) and float(path_radius) > 0.0,
        )
    ):
        return False
    for circle in circles:
        if not isinstance(circle, Mapping):
            return False
        if not all(
            (
                _vector3_is_finite(circle.get("center_mm")),
                _finite_number(circle.get("diameter_mm")),
                abs(
                    float(circle.get("diameter_mm", 0.0))
                    - expected_diameter_mm
                )
                <= CENTERLINE_RADIUS_TOLERANCE_MM * 2.0,
            )
        ):
            return False
    return True


def _centerline_surface_inventory_is_complete(
    payload: Mapping[str, object],
    *,
    source_sha256: str,
    measurement_path: Path,
    outer_diameter_mm: object,
) -> bool:
    if not _finite_number(outer_diameter_mm) or float(outer_diameter_mm) <= 0:
        return False
    expected_diameter = float(outer_diameter_mm)
    expected_radius = expected_diameter / 2.0
    records = payload.get("records")
    return all(
        (
            payload.get("ok") is True,
            payload.get("measurement_source")
            == "spaceclaim-v241-centerline-surfaces",
            payload.get("source_sha256") == source_sha256,
            payload.get("measurement_path") == str(measurement_path.resolve()),
            _finite_number(payload.get("pipe_outer_radius_mm")),
            abs(
                float(payload.get("pipe_outer_radius_mm", 0.0))
                - expected_radius
            )
            <= CENTERLINE_RADIUS_TOLERANCE_MM,
            isinstance(records, list),
            bool(records),
            payload.get("record_count") == len(records or ()),
            len(
                {
                    record.get("face_key")
                    for record in records or ()
                    if isinstance(record, Mapping)
                }
            )
            == len(records or ()),
            all(
                _centerline_surface_record_is_complete(
                    record,
                    expected_radius_mm=expected_radius,
                    expected_diameter_mm=expected_diameter,
                )
                for record in records or ()
            ),
        )
    )


def run_geometry_measurement(
    context: WorkflowContext,
    *,
    launch_function: Callable[..., SpaceClaimLaunchReport] = launch_spaceclaim_script,
    centerline_builder: Callable[
        [Mapping[str, object], Mapping[str, object]], dict[str, object]
    ] = build_centerline_path,
) -> WorkflowResult:
    source = Path(str(context.job.inputs["source_geometry"])).resolve()
    source_hash_before = sha256_file(source)
    input_root = context.run_root / "input"
    input_root.mkdir(parents=True, exist_ok=True)
    source_copy = input_root / f"source-copy{source.suffix.lower()}"
    shutil.copy2(source, source_copy)
    source_copy_hash = sha256_file(source_copy)

    artifacts_root = context.run_root / "artifacts"
    views_root = artifacts_root / "views"
    views_root.mkdir(parents=True, exist_ok=True)
    measurement_path = artifacts_root / "coil_measurement.json"
    measurement_scdoc = artifacts_root / "measured-source.scdoc"
    review_manifest_path = artifacts_root / "manual_review_manifest.json"
    review_scdoc = artifacts_root / "manual-review.scdoc"
    cap_occupancy_path = artifacts_root / "cap_occupancy.json"
    centerline_surface_inventory_path = (
        artifacts_root / "centerline_surface_inventory.json"
    )
    centerline_path_path = artifacts_root / "centerline_path.json"
    view_paths = {
        name: views_root / f"{name}.png" for name in VIEW_NAMES
    }
    script_output = context.run_root / "logs" / "spaceclaim-script.log"
    launch_report = (
        context.run_root / "evidence" / "spaceclaim-launch-report.json"
    )
    request_path = context.run_root / "spaceclaim_request.json"
    request = {
        "schema_version": 1,
        "operation": "coil_measurement",
        "source_path": str(source_copy.resolve()),
        "source_sha256": source_hash_before,
        "measurement_path": str(measurement_path.resolve()),
        "measurement_scdoc_path": str(measurement_scdoc.resolve()),
        "review_manifest_path": str(review_manifest_path.resolve()),
        "review_scdoc_path": str(review_scdoc.resolve()),
        "cap_occupancy_path": str(cap_occupancy_path.resolve()),
        "centerline_surface_inventory_path": str(
            centerline_surface_inventory_path.resolve()
        ),
        **{
            f"view_{name}_path": str(path.resolve())
            for name, path in view_paths.items()
        },
    }
    request_path.write_text(
        json.dumps(request, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    launch_function(
        config=SpaceClaimConfig.from_env(),
        script_path=MEASUREMENT_SCRIPT,
        run_root=context.run_root,
        script_output=script_output,
        report_path=launch_report,
        install_roots=context.policy.ansys_install_roots,
    )

    source_hash_after = sha256_file(source)
    source_unchanged = (
        source_hash_before == source_hash_after == source_copy_hash
    )
    measurement = _read_json(measurement_path)
    review_manifest = _read_json(review_manifest_path)
    cap_occupancy = _read_json(cap_occupancy_path)
    centerline_surface_inventory = _read_json(
        centerline_surface_inventory_path
    )
    centerline_path = centerline_builder(
        centerline_surface_inventory, measurement
    )
    centerline_path_path.write_text(
        json.dumps(centerline_path, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    gate = evaluate_measurement_report(measurement)
    required_paths = (
        source_copy,
        measurement_path,
        measurement_scdoc,
        review_manifest_path,
        review_scdoc,
        cap_occupancy_path,
        centerline_surface_inventory_path,
        centerline_path_path,
        script_output,
        launch_report,
        *view_paths.values(),
    )
    required_evidence_complete = all(
        path.is_file() and path.stat().st_size > 0 for path in required_paths
    )
    review_package_complete = all(
        (
            review_manifest_path.is_file(),
            review_manifest_path.stat().st_size > 0
            if review_manifest_path.is_file()
            else False,
            review_scdoc.is_file(),
            review_scdoc.stat().st_size > 0 if review_scdoc.is_file() else False,
            all(
                view_paths[name].is_file()
                and view_paths[name].stat().st_size > 0
                for name in (
                    "review_terminals",
                    "review_inner_component_1",
                    "review_inner_component_2",
                    "review_first_blocking_caps",
                )
            ),
            _review_manifest_is_complete(
                review_manifest,
                source_sha256=source_hash_before,
                measurement_path=measurement_path,
            ),
        )
    )
    cap_occupancy_complete = _cap_occupancy_is_complete(
        cap_occupancy,
        source_sha256=source_hash_before,
        measurement_path=measurement_path,
        inner_diameter_mm=measurement.get("inner_diameter_mm"),
    )
    centerline_surface_inventory_complete = (
        _centerline_surface_inventory_is_complete(
            centerline_surface_inventory,
            source_sha256=source_hash_before,
            measurement_path=measurement_path,
            outer_diameter_mm=measurement.get("outer_diameter_mm"),
        )
    )
    centerline_path_complete = centerline_path_is_complete(
        centerline_path,
        source_sha256=source_hash_before,
        measurement_path=str(measurement_path.resolve()),
    )
    cap_records = cap_occupancy.get("records")
    cap_records = cap_records if isinstance(cap_records, list) else []
    cap_classification_counts: dict[str, int] = {}
    for record in cap_records:
        if not isinstance(record, Mapping):
            continue
        classification = record.get("classification")
        if not isinstance(classification, str):
            continue
        cap_classification_counts[classification] = (
            cap_classification_counts.get(classification, 0) + 1
        )
    cap_distribution_raw = cap_occupancy.get("distribution")
    cap_distribution = (
        {
            "column_count": cap_distribution_raw.get("column_count"),
            "level_counts": cap_distribution_raw.get("level_counts"),
        }
        if isinstance(cap_distribution_raw, Mapping)
        else {}
    )
    ok = all(
        (
            source_unchanged,
            required_evidence_complete,
            review_package_complete,
            cap_occupancy_complete,
            centerline_surface_inventory_complete,
            centerline_path_complete,
            gate["evidence_ok"] is True,
        )
    )
    acceptance = {
        "ok": ok,
        **gate,
        "topology_ready_for_extraction": gate["ready_for_extraction"],
        # This workflow is evidence-only. A complete topology report does not
        # authorize mutation or fluid-volume extraction.
        "ready_for_extraction": False,
        "source_unchanged": source_unchanged,
        "source_sha256": source_hash_before,
        "source_copy_sha256": source_copy_hash,
        "required_evidence_complete": required_evidence_complete,
        "review_package_complete": review_package_complete,
        "cap_occupancy_complete": cap_occupancy_complete,
        "cap_candidate_count": cap_occupancy.get("candidate_count"),
        "cap_classification_counts": cap_classification_counts,
        "cap_distribution": cap_distribution,
        "centerline_surface_inventory_complete": (
            centerline_surface_inventory_complete
        ),
        "centerline_surface_count": centerline_surface_inventory.get(
            "record_count"
        ),
        "centerline_path_complete": centerline_path_complete,
        "ready_for_centerline_sweep": centerline_path_complete,
        "centerline_carrier_count": centerline_path.get("carrier_count"),
        "centerline_edge_count": centerline_path.get("edge_count"),
        "centerline_node_count": centerline_path.get("node_count"),
        "centerline_component_count": centerline_path.get(
            "component_count"
        ),
        "centerline_endpoint_count": centerline_path.get("endpoint_count"),
        "centerline_branch_count": centerline_path.get("branch_count"),
        "centerline_total_path_length_mm": centerline_path.get(
            "total_path_length_mm"
        ),
    }
    artifacts = {
        "source_copy": str(source_copy),
        "measurement": str(measurement_path),
        "measurement_scdoc": str(measurement_scdoc),
        "review_manifest": str(review_manifest_path),
        "review_scdoc": str(review_scdoc),
        "cap_occupancy": str(cap_occupancy_path),
        "centerline_surface_inventory": str(
            centerline_surface_inventory_path
        ),
        "centerline_path": str(centerline_path_path),
        "script_output": str(script_output),
        "launch_report": str(launch_report),
        **{f"view_{name}": str(path) for name, path in view_paths.items()},
    }
    return WorkflowResult(ok=ok, acceptance=acceptance, artifacts=artifacts)


__all__ = ["MEASUREMENT_SCRIPT", "run_geometry_measurement"]
