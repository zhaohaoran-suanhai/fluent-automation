from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path


def write_checkpoint(path: Path, *, stage: str, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "stage": stage,
        "updated_at": datetime.now().isoformat(timespec="seconds"),
        "payload": payload,
    }
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(data, indent=2, ensure_ascii=False, default=str), encoding="utf-8"
    )
    temporary.replace(path)
