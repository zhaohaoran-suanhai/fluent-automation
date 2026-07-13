from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


class JobValidationError(ValueError):
    """Raised when an Ansys job does not match the trusted schema."""


APPLICATION_MODES = {
    "fluent": frozenset({"solver", "meshing"}),
    "spaceclaim": frozenset({"batch"}),
}


@dataclass(frozen=True)
class AnsysJob:
    schema_version: int
    application: str
    mode: str
    workflow: str
    inputs: dict[str, object]
    output_root: Path
    parameters: dict[str, object]

    @classmethod
    def from_mapping(cls, payload: Mapping[str, object]) -> AnsysJob:
        required = {
            "schema_version",
            "application",
            "mode",
            "workflow",
            "inputs",
            "output_root",
            "parameters",
        }
        unknown = set(payload) - required
        missing = required - set(payload)
        if unknown:
            raise JobValidationError(f"unknown fields: {sorted(unknown)}")
        if missing:
            raise JobValidationError(f"missing fields: {sorted(missing)}")
        if type(payload["schema_version"]) is not int or payload["schema_version"] != 1:
            raise JobValidationError("schema_version must be 1")
        application = payload["application"]
        mode = payload["mode"]
        if not isinstance(application, str) or not isinstance(mode, str):
            raise JobValidationError("application and mode must be strings")
        if mode not in APPLICATION_MODES.get(application, frozenset()):
            raise JobValidationError(
                f"unsupported application/mode pair: {application}/{mode}"
            )
        workflow = payload["workflow"]
        if not isinstance(workflow, str) or not workflow:
            raise JobValidationError("workflow must be a non-empty string")
        inputs = payload["inputs"]
        if not isinstance(inputs, dict):
            raise JobValidationError("inputs must be an object")
        parameters = payload["parameters"]
        if not isinstance(parameters, dict):
            raise JobValidationError("parameters must be an object")
        output_root = payload["output_root"]
        if not isinstance(output_root, str) or not output_root:
            raise JobValidationError("output_root must be a non-empty string")
        return cls(
            schema_version=1,
            application=application,
            mode=mode,
            workflow=workflow,
            inputs=dict(inputs),
            output_root=Path(output_root),
            parameters=dict(parameters),
        )
