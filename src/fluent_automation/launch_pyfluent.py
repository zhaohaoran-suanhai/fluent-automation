from __future__ import annotations

import argparse
import json
from pathlib import Path

from fluent_automation.config import FluentConfig
from fluent_automation.runtime.launcher import (
    build_launch_kwargs,
    close_fluent_session,
    launch_fluent_session,
    pyfluent_dimension,
    pyfluent_precision,
)
from fluent_automation.runtime.preflight import run_preflight

__all__ = ["launch_kwargs", "pyfluent_dimension", "pyfluent_precision"]


def launch_kwargs(config: FluentConfig) -> dict[str, object]:
    """Compatibility wrapper for callers that only need launch parameters."""
    return build_launch_kwargs(config, mode="solver", cwd=Path.cwd())


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Compatibility entry point for the shared PyFluent runtime launcher."
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--result-file",
        type=Path,
        default=Path("examples/results/pyfluent_connection.json"),
    )
    args = parser.parse_args()

    config = FluentConfig.from_env()
    if args.dry_run:
        preflight = run_preflight(
            config, mode="solver", cwd=Path.cwd(), level=1
        )
        payload = preflight.to_dict()
        return_code = 0 if preflight.ok else 1
    else:
        session = None
        report = None
        try:
            session, report = launch_fluent_session(
                config=config,
                mode="solver",
                cwd=Path.cwd(),
                report_path=args.result_file,
            )
            payload = report.to_dict()
            return_code = 0
        finally:
            if session is not None:
                close_fluent_session(
                    session,
                    report,
                    report_path=args.result_file,
                )

    args.result_file.parent.mkdir(parents=True, exist_ok=True)
    args.result_file.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    print(json.dumps(payload, indent=2, ensure_ascii=False, default=str))
    return return_code


if __name__ == "__main__":
    raise SystemExit(main())
