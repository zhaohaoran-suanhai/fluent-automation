from __future__ import annotations

import argparse
import json
import os
from collections.abc import Callable, MutableMapping
from contextlib import suppress
from pathlib import Path
from typing import Any

from fluent_automation.local_ansys.config import FluentConfig
from fluent_automation.local_ansys.diagnostics.preflight import run_preflight
from fluent_automation.local_ansys.launcher import (
    SUPPORTED_MODES,
    close_fluent_session,
    launch_fluent_session,
)


def run_doctor(
    *,
    config: FluentConfig,
    mode: str,
    level: int,
    cwd: Path,
    environ: MutableMapping[str, str] | None = None,
    launch_function: Callable[..., Any] | None = None,
    report_path: Path | None = None,
) -> dict[str, object]:
    if level not in {0, 1, 2}:
        raise ValueError(f"Unsupported doctor level: {level}")
    preflight = run_preflight(
        config,
        mode=mode,
        cwd=cwd,
        environ=os.environ if environ is None else environ,
        level=min(level, 1),
    )
    result: dict[str, object] = {
        "ok": preflight.ok,
        "level": level,
        "preflight": preflight.to_dict(),
        "launch": None,
    }
    if level < 2 or not preflight.ok:
        return result

    session = None
    report = None
    try:
        session, report = launch_fluent_session(
            config=config,
            mode=mode,
            cwd=cwd,
            environ=environ,
            launch_function=launch_function,
            report_path=report_path,
        )
        close_fluent_session(session, report, report_path=report_path)
        result["ok"] = True
    except Exception:
        result["ok"] = False
        raise
    finally:
        if report is not None:
            if session is not None and not report.exit_requested:
                with suppress(Exception):
                    close_fluent_session(session, report, report_path=report_path)
            if report_path is not None:
                report.write(report_path)
            result["launch"] = report.to_dict()
    return result


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run static Fluent diagnostics. Real launches use ansys-job-runner."
    )
    parser.add_argument("--mode", choices=sorted(SUPPORTED_MODES), default="solver")
    parser.add_argument("--level", type=int, choices=(0, 1), default=1)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--launch-report", type=Path)
    args = parser.parse_args()
    try:
        result = run_doctor(
            config=FluentConfig.from_env(),
            mode=args.mode,
            level=args.level,
            cwd=Path.cwd(),
            report_path=args.launch_report,
        )
    except Exception as exc:
        result = {
            "ok": False,
            "level": args.level,
            "error_type": type(exc).__name__,
            "error_message": str(exc),
        }
    text = json.dumps(result, indent=2, ensure_ascii=False, default=str)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
    print(text)
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
