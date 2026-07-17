from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

APPROVED_ROUTES = frozenset(
    {
        "fluent_fault_tolerant_wrap_v1",
    }
)
AXES = frozenset({"x", "y", "z"})
SOURCE_UNITS = frozenset({"mm", "m"})
VEHICLE_MODES = frozenset({"full", "half"})


@dataclass(frozen=True)
class CarGeometryApproval:
    schema_version: int
    case_id: str
    approval_status: str
    workflow_contract_version: int
    source_path: str
    source_sha256: str
    source_unit: str
    audit_manifest_sha256: str
    approved_route: str
    vehicle_mode: str
    streamwise_axis: str
    streamwise_sign: int
    vertical_axis: str
    ground_coordinate_mm: float
    vehicle_length_mm: float
    frontal_area_m2: float
    body_signatures: tuple[str, ...]
    wheel_signatures: tuple[str, ...]
    retained_component_signatures: tuple[str, ...]
    removed_component_signatures: tuple[str, ...]
    allowed_repairs: tuple[str, ...]


_FIELDS = frozenset(CarGeometryApproval.__dataclass_fields__)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def _string_tuple(payload: dict[str, object], field: str) -> tuple[str, ...]:
    value = payload[field]
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        raise ValueError(f"{field} must be an array of strings")
    result = tuple(value)
    if not all(isinstance(item, str) and item for item in result):
        raise ValueError(f"{field} must contain non-empty strings")
    if len(result) != len(set(result)):
        raise ValueError(f"{field} must not contain duplicates")
    return result


def _finite_number(payload: dict[str, object], field: str) -> float:
    value = payload[field]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a finite number")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{field} must be a finite number")
    return result


def _non_empty_string(payload: dict[str, object], field: str) -> str:
    value = payload[field]
    if not isinstance(value, str) or not value:
        raise ValueError(f"{field} must be a non-empty string")
    return value


def load_car_geometry_approval(path: Path) -> CarGeometryApproval:
    path = path.resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("geometry approval must be a JSON object")
    unknown = set(payload) - _FIELDS
    missing = _FIELDS - set(payload)
    if unknown:
        raise ValueError(f"unknown approval fields: {sorted(unknown)}")
    if missing:
        raise ValueError(f"missing approval fields: {sorted(missing)}")
    if type(payload["schema_version"]) is not int or payload["schema_version"] != 1:
        raise ValueError("schema_version must be 1")
    if (
        type(payload["workflow_contract_version"]) is not int
        or payload["workflow_contract_version"] != 1
    ):
        raise ValueError("workflow_contract_version must be 1")

    case_id = _non_empty_string(payload, "case_id")
    approval_status = _non_empty_string(payload, "approval_status")
    source_path = _non_empty_string(payload, "source_path")
    source_sha256 = _non_empty_string(payload, "source_sha256").upper()
    source_unit = _non_empty_string(payload, "source_unit")
    audit_manifest_sha256 = _non_empty_string(
        payload, "audit_manifest_sha256"
    ).upper()
    approved_route = _non_empty_string(payload, "approved_route")
    vehicle_mode = _non_empty_string(payload, "vehicle_mode")
    streamwise_axis = _non_empty_string(payload, "streamwise_axis")
    vertical_axis = _non_empty_string(payload, "vertical_axis")

    if case_id != "car_external_aero":
        raise ValueError("case_id must be car_external_aero")
    if approval_status != "approved":
        raise ValueError("approval_status must be approved")
    if len(source_sha256) != 64 or len(audit_manifest_sha256) != 64:
        raise ValueError("SHA-256 values must contain 64 hexadecimal characters")
    try:
        int(source_sha256, 16)
        int(audit_manifest_sha256, 16)
    except ValueError as exc:
        raise ValueError("SHA-256 values must be hexadecimal") from exc
    if source_unit not in SOURCE_UNITS:
        raise ValueError(f"source_unit must be one of {sorted(SOURCE_UNITS)}")
    if approved_route not in APPROVED_ROUTES:
        raise ValueError(f"approved_route must be one of {sorted(APPROVED_ROUTES)}")
    if vehicle_mode not in VEHICLE_MODES:
        raise ValueError(f"vehicle_mode must be one of {sorted(VEHICLE_MODES)}")
    if streamwise_axis not in AXES or vertical_axis not in AXES:
        raise ValueError(f"axes must be one of {sorted(AXES)}")
    if streamwise_axis == vertical_axis:
        raise ValueError("streamwise and vertical axes must be different")
    if type(payload["streamwise_sign"]) is not int or payload["streamwise_sign"] not in {
        -1,
        1,
    }:
        raise ValueError("streamwise_sign must be -1 or 1")

    ground_coordinate_mm = _finite_number(payload, "ground_coordinate_mm")
    vehicle_length_mm = _finite_number(payload, "vehicle_length_mm")
    frontal_area_m2 = _finite_number(payload, "frontal_area_m2")
    if vehicle_length_mm <= 0.0:
        raise ValueError("vehicle_length_mm must be positive")
    if frontal_area_m2 <= 0.0:
        raise ValueError("frontal_area_m2 must be positive")

    body_signatures = _string_tuple(payload, "body_signatures")
    wheel_signatures = _string_tuple(payload, "wheel_signatures")
    retained = _string_tuple(payload, "retained_component_signatures")
    removed = _string_tuple(payload, "removed_component_signatures")
    allowed_repairs = _string_tuple(payload, "allowed_repairs")
    if not body_signatures:
        raise ValueError("body_signatures must not be empty")
    required_wheels = 4 if vehicle_mode == "full" else 2
    if len(wheel_signatures) < required_wheels:
        raise ValueError(f"{vehicle_mode} vehicle requires at least {required_wheels} wheels")
    if not retained:
        raise ValueError("retained_component_signatures must not be empty")

    return CarGeometryApproval(
        schema_version=1,
        case_id=case_id,
        approval_status=approval_status,
        workflow_contract_version=1,
        source_path=source_path,
        source_sha256=source_sha256,
        source_unit=source_unit,
        audit_manifest_sha256=audit_manifest_sha256,
        approved_route=approved_route,
        vehicle_mode=vehicle_mode,
        streamwise_axis=streamwise_axis,
        streamwise_sign=payload["streamwise_sign"],
        vertical_axis=vertical_axis,
        ground_coordinate_mm=ground_coordinate_mm,
        vehicle_length_mm=vehicle_length_mm,
        frontal_area_m2=frontal_area_m2,
        body_signatures=body_signatures,
        wheel_signatures=wheel_signatures,
        retained_component_signatures=retained,
        removed_component_signatures=removed,
        allowed_repairs=allowed_repairs,
    )


def validate_car_geometry_approval(
    path: Path, source: Path, audit_manifest: Path
) -> CarGeometryApproval:
    approval = load_car_geometry_approval(path)
    source = source.resolve()
    audit_manifest = audit_manifest.resolve()
    if not source.is_file():
        raise FileNotFoundError(source)
    if not audit_manifest.is_file():
        raise FileNotFoundError(audit_manifest)
    if Path(approval.source_path).resolve() != source:
        raise ValueError("source_path does not match the actual source geometry")
    if approval.source_sha256 != sha256_file(source):
        raise ValueError("source_sha256 does not match the actual source geometry")
    if approval.audit_manifest_sha256 != sha256_file(audit_manifest):
        raise ValueError("audit_manifest_sha256 does not match the audit manifest")
    return approval


def mass_imbalance_percent(inlet: float, outlet: float) -> float:
    denominator = abs(float(inlet))
    if denominator == 0.0:
        return math.inf
    return abs(float(inlet) + float(outlet)) / denominator * 100.0


def relative_range(values: Sequence[float]) -> float:
    numbers = [float(value) for value in values]
    if not numbers or not all(math.isfinite(value) for value in numbers):
        return math.inf
    scale = abs(sum(numbers) / len(numbers))
    if scale == 0.0:
        return math.inf
    return (max(numbers) - min(numbers)) / scale


__all__ = [
    "APPROVED_ROUTES",
    "CarGeometryApproval",
    "load_car_geometry_approval",
    "mass_imbalance_percent",
    "relative_range",
    "sha256_file",
    "validate_car_geometry_approval",
]
