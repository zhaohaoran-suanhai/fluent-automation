from __future__ import annotations

import argparse
import subprocess
from dataclasses import replace
from pathlib import Path

from fluent_automation.config import FluentConfig


def run_journal(journal: Path, config: FluentConfig, dry_run: bool = False) -> int:
    config.ensure_fluent_exists()
    if not journal.exists():
        raise FileNotFoundError(f"Journal file was not found: {journal}")

    cmd = config.journal_command(journal)
    print("Command:")
    print(" ".join(f'"{part}"' if " " in part else part for part in cmd))

    if dry_run:
        return 0
    return subprocess.run(cmd, check=False).returncode


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Ansys Fluent with a journal file.")
    parser.add_argument("--journal", type=Path, required=True)
    parser.add_argument("--dimension", choices=["2d", "2ddp", "3d", "3ddp"])
    parser.add_argument("--processors", type=int)
    parser.add_argument("--gui", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    config = FluentConfig.from_env()
    overrides = {}
    if args.dimension:
        overrides["dimension"] = args.dimension
    if args.processors:
        overrides["processors"] = args.processors
    if args.gui:
        overrides["gui"] = True
    if overrides:
        config = replace(config, **overrides)

    raise SystemExit(run_journal(args.journal, config, dry_run=args.dry_run))


if __name__ == "__main__":
    main()
