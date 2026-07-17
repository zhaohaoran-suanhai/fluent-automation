from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any


def _is_int(value: object) -> bool:
    return type(value) is int


def _is_non_negative_int(value: object) -> bool:
    return _is_int(value) and value >= 0


def _is_positive_number(value: object) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(float(value))
        and float(value) > 0.0
    )


def _terminal_signatures(value: object) -> tuple[str, ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        return ()
    signatures: list[str] = []
    for item in value:
        if not isinstance(item, Mapping):
            return ()
        signature = item.get("signature")
        if not isinstance(signature, str) or not signature:
            return ()
        signatures.append(signature)
    return tuple(signatures)


def evaluate_measurement_report(
    report: Mapping[str, object],
) -> dict[str, object]:
    terminal_signatures = _terminal_signatures(report.get("terminal_faces"))
    topology_values_are_valid = all(
        _is_non_negative_int(report.get(name))
        for name in (
            "connected_coil_count",
            "connected_inner_wall_count",
            "true_terminal_count",
            "unclassified_interface_count",
        )
    )
    dimensions_are_valid = all(
        _is_positive_number(report.get(name))
        for name in (
            "inner_diameter_mm",
            "outer_diameter_mm",
            "wall_thickness_mm",
        )
    )
    terminals_are_valid = (
        len(terminal_signatures) == report.get("true_terminal_count")
        and len(terminal_signatures) == len(set(terminal_signatures))
    )
    evidence_ok = all(
        (
            report.get("ok") is True,
            report.get("measurement_source") == "spaceclaim-v241",
            report.get("source_unit") == "mm",
            report.get("raw_measurements_complete") is True,
            topology_values_are_valid,
            dimensions_are_valid,
            terminals_are_valid,
            report.get("dimension_consistency_ok") is True,
        )
    )
    ready_for_extraction = all(
        (
            evidence_ok,
            report.get("connected_coil_count") == 1,
            report.get("connected_inner_wall_count") == 1,
            report.get("true_terminal_count") == 2,
            report.get("unclassified_interface_count") == 0,
        )
    )
    return {
        "evidence_ok": evidence_ok,
        "ready_for_extraction": ready_for_extraction,
        "measurement_source": report.get("measurement_source"),
        "source_unit": report.get("source_unit"),
        "connected_coil_count": report.get("connected_coil_count"),
        "connected_inner_wall_count": report.get("connected_inner_wall_count"),
        "true_terminal_count": report.get("true_terminal_count"),
        "unclassified_interface_count": report.get(
            "unclassified_interface_count"
        ),
    }


def _valid_named_selection_counts(value: object) -> bool:
    if not isinstance(value, Mapping):
        return False
    required = {"inlet", "outlet", "wall", "fluid"}
    if set(value) != required:
        return False
    return (
        value.get("inlet") == 1
        and value.get("outlet") == 1
        and value.get("fluid") == 1
        and _is_int(value.get("wall"))
        and value["wall"] > 0
    )


def _valid_bounding_box(value: object) -> bool:
    if not isinstance(value, Mapping) or set(value) != {"min", "max"}:
        return False
    for key in ("min", "max"):
        coordinates = value[key]
        if not isinstance(coordinates, Sequence) or isinstance(
            coordinates, (str, bytes)
        ):
            return False
        if len(coordinates) != 3 or not all(
            isinstance(item, (int, float))
            and not isinstance(item, bool)
            and math.isfinite(float(item))
            for item in coordinates
        ):
            return False
    return True


def _valid_repeatability(value: object) -> bool:
    return (
        isinstance(value, Mapping)
        and _is_positive_number(value.get("length_mm"))
        and _is_positive_number(value.get("volume_mm3"))
    )


def evaluate_extraction_report(
    report: Mapping[str, object],
) -> dict[str, object]:
    terminal_signatures = _terminal_signatures(
        report.get("terminal_measurements")
    )
    discrete_gate = all(
        (
            report.get("fluid_body_count") == 1,
            report.get("fluid_connected_component_count") == 1,
            report.get("terminal_face_count") == 2,
            report.get("non_fluid_body_count") == 0,
            _is_int(report.get("fluid_face_count")),
            report.get("fluid_face_count", 0) > 0,
            len(terminal_signatures) == 2,
            len(set(terminal_signatures)) == 2,
        )
    )
    ok = all(
        (
            report.get("ok") is True,
            report.get("geometry_source")
            == "spaceclaim-v241-volume-extract",
            discrete_gate,
            report.get("fluid_volume_positive") is True,
            _is_positive_number(report.get("fluid_volume_mm3")),
            _valid_bounding_box(report.get("fluid_bounding_box_mm")),
            report.get("wall_face_count_positive") is True,
            report.get("named_selections_complete") is True,
            _valid_named_selection_counts(
                report.get("named_selection_counts")
            ),
            report.get("source_unchanged") is True,
            _valid_repeatability(report.get("measured_repeatability")),
        )
    )
    return {
        "ok": ok,
        "ready_for_reload": ok,
        "geometry_source": report.get("geometry_source"),
        "fluid_body_count": report.get("fluid_body_count"),
        "terminal_face_count": report.get("terminal_face_count"),
        "named_selections_complete": report.get(
            "named_selections_complete"
        ),
    }


def _close(left: object, right: object, tolerance: float) -> bool:
    return (
        isinstance(left, (int, float))
        and not isinstance(left, bool)
        and isinstance(right, (int, float))
        and not isinstance(right, bool)
        and math.isclose(
            float(left), float(right), rel_tol=0.0, abs_tol=tolerance
        )
    )


def _bounding_boxes_match(
    left: object, right: object, tolerance: float
) -> bool:
    if not _valid_bounding_box(left) or not _valid_bounding_box(right):
        return False
    left_box = left if isinstance(left, Mapping) else {}
    right_box = right if isinstance(right, Mapping) else {}
    return all(
        _close(left_value, right_value, tolerance)
        for key in ("min", "max")
        for left_value, right_value in zip(
            left_box[key], right_box[key], strict=True
        )
    )


def _terminal_measurements_match(
    left: object, right: object, tolerance: float
) -> bool:
    if not isinstance(left, Sequence) or isinstance(left, (str, bytes)):
        return False
    if not isinstance(right, Sequence) or isinstance(right, (str, bytes)):
        return False
    left_by_signature: dict[str, Mapping[str, Any]] = {}
    right_by_signature: dict[str, Mapping[str, Any]] = {}
    for collection, destination in (
        (left, left_by_signature),
        (right, right_by_signature),
    ):
        for item in collection:
            if not isinstance(item, Mapping):
                return False
            signature = item.get("signature")
            if not isinstance(signature, str) or not signature:
                return False
            destination[signature] = item
    if set(left_by_signature) != set(right_by_signature):
        return False
    return all(
        _close(
            left_by_signature[signature].get("diameter_mm"),
            right_by_signature[signature].get("diameter_mm"),
            tolerance,
        )
        for signature in left_by_signature
    )


def evaluate_reload_report(
    report: Mapping[str, object], extraction: Mapping[str, object]
) -> dict[str, object]:
    extraction_gate = evaluate_extraction_report(extraction)
    repeatability = extraction.get("measured_repeatability")
    if not _valid_repeatability(repeatability):
        return {
            "ok": False,
            "round_trip_consistent": False,
            "geometry_source": report.get("geometry_source"),
        }
    repeatability_mapping = (
        repeatability if isinstance(repeatability, Mapping) else {}
    )
    length_tolerance = float(repeatability_mapping["length_mm"])
    volume_tolerance = float(repeatability_mapping["volume_mm3"])
    exact_keys = (
        "source_sha256",
        "fluid_body_count",
        "fluid_connected_component_count",
        "fluid_face_count",
        "terminal_face_count",
        "named_selection_counts",
    )
    round_trip_consistent = all(
        (
            extraction_gate["ready_for_reload"] is True,
            report.get("ok") is True,
            report.get("geometry_source") == "spaceclaim-v241-reload",
            all(report.get(key) == extraction.get(key) for key in exact_keys),
            _close(
                report.get("fluid_volume_mm3"),
                extraction.get("fluid_volume_mm3"),
                volume_tolerance,
            ),
            _bounding_boxes_match(
                report.get("fluid_bounding_box_mm"),
                extraction.get("fluid_bounding_box_mm"),
                length_tolerance,
            ),
            _terminal_measurements_match(
                report.get("terminal_measurements"),
                extraction.get("terminal_measurements"),
                length_tolerance,
            ),
        )
    )
    return {
        "ok": round_trip_consistent,
        "round_trip_consistent": round_trip_consistent,
        "geometry_source": report.get("geometry_source"),
    }


__all__ = [
    "evaluate_extraction_report",
    "evaluate_measurement_report",
    "evaluate_reload_report",
]
