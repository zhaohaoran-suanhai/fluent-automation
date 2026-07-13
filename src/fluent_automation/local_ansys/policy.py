from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


class PolicyError(ValueError):
    """Raised when the local Runner policy is invalid or rejects a path."""


def _path_tuple(value: object, *, field: str) -> tuple[Path, ...]:
    if not isinstance(value, list) or not value:
        raise PolicyError(f"{field} must be a non-empty list")
    if not all(isinstance(item, str) and item for item in value):
        raise PolicyError(f"{field} entries must be non-empty strings")
    roots = tuple(Path(item).resolve() for item in value)
    if not all(root.is_dir() for root in roots):
        raise PolicyError(f"{field} entries must be existing directories")
    return roots


def _is_within(path: Path, roots: tuple[Path, ...]) -> bool:
    return any(path.is_relative_to(root) for root in roots)


@dataclass(frozen=True)
class RunnerPolicy:
    ansys_install_roots: tuple[Path, ...]
    input_roots: tuple[Path, ...]
    output_root: Path
    max_concurrent_jobs: int
    process_exit_grace_seconds: int
    allow_owned_process_cleanup: bool

    @classmethod
    def load(cls, path: Path) -> RunnerPolicy:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, Mapping):
            raise PolicyError("policy must be a JSON object")
        required = {
            "schema_version",
            "ansys_install_roots",
            "input_roots",
            "output_root",
            "max_concurrent_jobs",
            "process_exit_grace_seconds",
            "allow_owned_process_cleanup",
        }
        unknown = set(payload) - required
        missing = required - set(payload)
        if unknown:
            raise PolicyError(f"unknown fields: {sorted(unknown)}")
        if missing:
            raise PolicyError(f"missing fields: {sorted(missing)}")
        if type(payload["schema_version"]) is not int or payload["schema_version"] != 1:
            raise PolicyError("schema_version must be 1")
        if payload["max_concurrent_jobs"] != 1:
            raise PolicyError("max_concurrent_jobs must be 1")
        grace = payload["process_exit_grace_seconds"]
        if type(grace) is not int or grace <= 0:
            raise PolicyError("process_exit_grace_seconds must be a positive integer")
        cleanup = payload["allow_owned_process_cleanup"]
        if not isinstance(cleanup, bool):
            raise PolicyError("allow_owned_process_cleanup must be a boolean")
        output_value = payload["output_root"]
        if not isinstance(output_value, str) or not output_value:
            raise PolicyError("output_root must be a non-empty string")
        output_root = Path(output_value).resolve()
        if not output_root.is_dir():
            raise PolicyError("output_root must be an existing directory")
        return cls(
            ansys_install_roots=_path_tuple(
                payload["ansys_install_roots"], field="ansys_install_roots"
            ),
            input_roots=_path_tuple(payload["input_roots"], field="input_roots"),
            output_root=output_root,
            max_concurrent_jobs=1,
            process_exit_grace_seconds=grace,
            allow_owned_process_cleanup=cleanup,
        )

    def validate_input(self, path: Path) -> Path:
        resolved = path.resolve()
        if not resolved.is_file():
            raise PolicyError(f"input does not exist: {resolved}")
        if not _is_within(resolved, self.input_roots):
            raise PolicyError(f"input is outside input roots: {resolved}")
        return resolved

    def validate_new_output(self, path: Path) -> Path:
        resolved = path.resolve()
        if not resolved.is_relative_to(self.output_root) or resolved == self.output_root:
            raise PolicyError(f"output is outside output root: {resolved}")
        if resolved.exists():
            raise PolicyError(f"output already exists: {resolved}")
        return resolved
