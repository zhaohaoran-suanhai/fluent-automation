from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from fluent_automation.cases.car_external_aero.contracts import (
    load_car_geometry_approval,
    mass_imbalance_percent,
    relative_range,
    sha256_file,
    validate_car_geometry_approval,
)


def _approval_payload(source: Path, audit: Path) -> dict[str, object]:
    return {
        "schema_version": 1,
        "case_id": "car_external_aero",
        "approval_status": "approved",
        "workflow_contract_version": 1,
        "source_path": str(source.resolve()),
        "source_sha256": sha256_file(source),
        "source_unit": "mm",
        "audit_manifest_sha256": sha256_file(audit),
        "approved_route": "fluent_fault_tolerant_wrap_v1",
        "vehicle_mode": "full",
        "streamwise_axis": "x",
        "streamwise_sign": 1,
        "vertical_axis": "z",
        "ground_coordinate_mm": 0.0,
        "vehicle_length_mm": 4500.0,
        "frontal_area_m2": 2.2,
        "body_signatures": ["body-main"],
        "wheel_signatures": ["wheel-fl", "wheel-fr", "wheel-rl", "wheel-rr"],
        "retained_component_signatures": ["vehicle"],
        "removed_component_signatures": ["cabin-detail"],
        "allowed_repairs": ["stitch:body-main"],
    }


def _valid_files(tmp_path: Path) -> tuple[Path, Path, Path]:
    source = tmp_path / "car.scdoc"
    source.write_bytes(b"native-cad")
    audit = tmp_path / "geometry_manifest.json"
    audit.write_text('{"ok": true}', encoding="utf-8")
    approval = tmp_path / "approved_geometry.json"
    approval.write_text(
        json.dumps(_approval_payload(source, audit), indent=2),
        encoding="utf-8",
    )
    return source, audit, approval


def test_validate_approval_binds_source_audit_and_route(tmp_path: Path) -> None:
    source, audit, approval = _valid_files(tmp_path)

    loaded = validate_car_geometry_approval(approval, source, audit)

    assert loaded.case_id == "car_external_aero"
    assert loaded.approved_route == "fluent_fault_tolerant_wrap_v1"
    assert loaded.vehicle_mode == "full"
    assert loaded.streamwise_axis == "x"
    assert loaded.vertical_axis == "z"
    assert loaded.frontal_area_m2 == 2.2
    assert loaded.wheel_signatures == (
        "wheel-fl",
        "wheel-fr",
        "wheel-rl",
        "wheel-rr",
    )


def test_validate_approval_rejects_changed_source(tmp_path: Path) -> None:
    source, audit, approval = _valid_files(tmp_path)
    source.write_bytes(b"changed")

    with pytest.raises(ValueError, match="source_sha256"):
        validate_car_geometry_approval(approval, source, audit)


def test_validate_approval_rejects_changed_audit(tmp_path: Path) -> None:
    source, audit, approval = _valid_files(tmp_path)
    audit.write_text('{"ok": false}', encoding="utf-8")

    with pytest.raises(ValueError, match="audit_manifest_sha256"):
        validate_car_geometry_approval(approval, source, audit)


def test_load_approval_rejects_unknown_fields_and_parallel_axes(
    tmp_path: Path,
) -> None:
    source, audit, approval = _valid_files(tmp_path)
    payload = _approval_payload(source, audit)
    payload["vertical_axis"] = "x"
    payload["unexpected"] = True
    approval.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="unknown approval fields"):
        load_car_geometry_approval(approval)

    payload.pop("unexpected")
    approval.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="axes must be different"):
        load_car_geometry_approval(approval)


def test_load_approval_rejects_abandoned_car_watertight_route(
    tmp_path: Path,
) -> None:
    source, audit, approval = _valid_files(tmp_path)
    payload = _approval_payload(source, audit)
    payload["approved_route"] = "spaceclaim_enclosure_subtract_v1"
    approval.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="approved_route"):
        load_car_geometry_approval(approval)


def test_numeric_acceptance_helpers() -> None:
    assert mass_imbalance_percent(-10.0, 9.95) == pytest.approx(0.5)
    assert math.isinf(mass_imbalance_percent(0.0, 0.0))
    assert relative_range([0.30, 0.31, 0.29]) == pytest.approx(0.02 / 0.30)
    assert math.isinf(relative_range([]))
    assert math.isinf(relative_range([math.nan]))
