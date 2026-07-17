from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class GeometryApproval:
    schema_version: int
    case_id: str
    approval_status: str
    source_sha256: str
    workflow_contract_version: int
    approved_route: str
    approved_evidence: dict[str, object]


_FIELDS = frozenset(GeometryApproval.__dataclass_fields__)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_geometry_approval(path: Path) -> GeometryApproval:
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
    if type(payload["workflow_contract_version"]) is not int:
        raise ValueError("workflow_contract_version must be an integer")
    for field in ("case_id", "approval_status", "source_sha256", "approved_route"):
        if not isinstance(payload[field], str) or not payload[field]:
            raise ValueError(f"{field} must be a non-empty string")
    evidence = payload["approved_evidence"]
    if not isinstance(evidence, dict) or not evidence:
        raise ValueError("approved_evidence must be a non-empty object")
    return GeometryApproval(
        schema_version=1,
        case_id=payload["case_id"],
        approval_status=payload["approval_status"],
        source_sha256=payload["source_sha256"],
        workflow_contract_version=payload["workflow_contract_version"],
        approved_route=payload["approved_route"],
        approved_evidence=dict(evidence),
    )


def validate_geometry_approval(
    path: Path,
    source: Path,
    *,
    case_id: str,
    contract_version: int,
    approved_route: str,
) -> GeometryApproval:
    approval = load_geometry_approval(path)
    source = source.resolve()
    if not source.is_file():
        raise FileNotFoundError(source)
    if approval.approval_status != "approved":
        raise ValueError("approval_status must be approved")
    if approval.case_id != case_id:
        raise ValueError(f"case_id must be {case_id}")
    if approval.workflow_contract_version != contract_version:
        raise ValueError(
            f"workflow_contract_version must be {contract_version}"
        )
    if approval.approved_route != approved_route:
        raise ValueError(f"approved_route must be {approved_route}")
    if approval.source_sha256 != _sha256_file(source):
        raise ValueError("source_sha256 does not match the actual source geometry")
    return approval


__all__ = [
    "GeometryApproval",
    "load_geometry_approval",
    "validate_geometry_approval",
]
