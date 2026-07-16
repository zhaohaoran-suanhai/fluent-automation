from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from fluent_automation.local_ansys.approval import validate_geometry_approval


def _write_manifest(path: Path, source: Path, **updates: object) -> Path:
    payload: dict[str, object] = {
        "schema_version": 1,
        "case_id": "batterie_heat_exchanger",
        "approval_status": "approved",
        "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "workflow_contract_version": 1,
        "approved_route": "centerline-sweep-d20-v1",
        "approved_evidence": {"true_terminal_count": 2},
    }
    payload.update(updates)
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_validate_geometry_approval_accepts_exact_source_and_contract(
    tmp_path: Path,
) -> None:
    source = tmp_path / "geometry.step"
    source.write_bytes(b"approved geometry")
    manifest = _write_manifest(tmp_path / "approval.json", source)

    approval = validate_geometry_approval(
        manifest,
        source,
        case_id="batterie_heat_exchanger",
        contract_version=1,
        approved_route="centerline-sweep-d20-v1",
    )

    assert approval.approval_status == "approved"
    assert approval.source_sha256 == hashlib.sha256(source.read_bytes()).hexdigest()
    assert approval.approved_evidence == {"true_terminal_count": 2}


@pytest.mark.parametrize(
    ("updates", "message"),
    [
        ({"approval_status": "pending_review"}, "approval_status"),
        ({"case_id": "other_case"}, "case_id"),
        ({"workflow_contract_version": 2}, "workflow_contract_version"),
        ({"approved_route": "volume-extract"}, "approved_route"),
        ({"approved_evidence": None}, "approved_evidence"),
    ],
)
def test_validate_geometry_approval_rejects_wrong_gate(
    tmp_path: Path, updates: dict[str, object], message: str
) -> None:
    source = tmp_path / "geometry.step"
    source.write_bytes(b"approved geometry")
    manifest = _write_manifest(tmp_path / "approval.json", source, **updates)

    with pytest.raises(ValueError, match=message):
        validate_geometry_approval(
            manifest,
            source,
            case_id="batterie_heat_exchanger",
            contract_version=1,
            approved_route="centerline-sweep-d20-v1",
        )


def test_validate_geometry_approval_rejects_changed_source(tmp_path: Path) -> None:
    source = tmp_path / "geometry.step"
    source.write_bytes(b"approved geometry")
    manifest = _write_manifest(tmp_path / "approval.json", source)
    source.write_bytes(b"changed geometry")

    with pytest.raises(ValueError, match="source_sha256"):
        validate_geometry_approval(
            manifest,
            source,
            case_id="batterie_heat_exchanger",
            contract_version=1,
            approved_route="centerline-sweep-d20-v1",
        )


def test_validate_geometry_approval_rejects_unknown_fields(tmp_path: Path) -> None:
    source = tmp_path / "geometry.step"
    source.write_bytes(b"approved geometry")
    manifest = _write_manifest(tmp_path / "approval.json", source, extra=True)

    with pytest.raises(ValueError, match="unknown approval fields"):
        validate_geometry_approval(
            manifest,
            source,
            case_id="batterie_heat_exchanger",
            contract_version=1,
            approved_route="centerline-sweep-d20-v1",
        )
