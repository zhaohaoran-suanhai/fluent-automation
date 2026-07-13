from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from fluent_automation.local_ansys.errors import LaunchStage


@dataclass
class LaunchReport:
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    route: str = "pyfluent"
    mode: str = "solver"
    fluent_exe: str = ""
    product_version_requested: str = ""
    processor_count: int = 1
    awp_root_found: bool = False
    license_environment_present: bool = False
    process_started: bool = False
    connected: bool = False
    fluent_version_reported: str | None = None
    failure_stage: LaunchStage | None = None
    error_type: str | None = None
    error_message: str | None = None
    exit_requested: bool = False
    exit_confirmed: bool = False
    launch_kwargs: dict[str, object] = field(default_factory=dict)

    def to_dict(self) -> dict[str, object]:
        payload = asdict(self)
        if self.failure_stage is not None:
            payload["failure_stage"] = self.failure_stage.value
        return payload

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, ensure_ascii=False, default=str)

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.to_json(), encoding="utf-8")


@dataclass
class JobReport:
    ok: bool = False
    workflow: str = ""
    runtime_directory_writable: bool = False
    execution_environment: str = "unknown"
    failure_stage: str | None = None
    error_type: str | None = None
    error_message: str | None = None

    def to_dict(self) -> dict[str, object]:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, ensure_ascii=False, default=str)

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.to_json(), encoding="utf-8")
