from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from fluent_automation.local_ansys.runner import run_job
from fluent_automation.workflow_catalog import build_workflow_registry

REPO_ROOT = Path(__file__).resolve().parents[3]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run one trusted local Ansys job.")
    parser.add_argument("--job", type=Path, required=True)
    args = parser.parse_args(argv)
    return run_job(
        args.job,
        REPO_ROOT / "config" / "ansys-runner.local.json",
        build_workflow_registry(),
    )


if __name__ == "__main__":
    raise SystemExit(main())
