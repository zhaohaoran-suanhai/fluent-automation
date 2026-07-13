from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path


@dataclass
class SpaceClaimLaunchReport:
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    route: str = "spaceclaim-command-line"
    mode: str = "batch"
    executable: str = ""
    script_api: str = ""
    script_path: str = ""
    working_directory: str = ""
    timeout_seconds: int = 0
    process_started: bool = False
    process_id: int | None = None
    return_code: int | None = None
    stdout_tail: str = ""
    stderr_tail: str = ""
    script_output: str = ""
    elapsed_seconds: float = 0.0
    error_type: str | None = None
    error_message: str | None = None
    exit_confirmed: bool = False

    def to_dict(self) -> dict[str, object]:
        return asdict(self)

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(self.to_dict(), indent=2, ensure_ascii=False, default=str),
            encoding="utf-8",
        )
