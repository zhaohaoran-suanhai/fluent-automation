from __future__ import annotations

import argparse
import json
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from fluent_automation.cgns import build_cgns_mesh_import_journal
from fluent_automation.config import FluentConfig
from fluent_automation.runtime.journal import (
    run_journal_in_session,
    runtime_execution_descriptor,
)
from fluent_automation.transcript import TranscriptInspection, inspect_validation_transcript

STEADYTEST_CGNS_ENV = "STEADYTEST_001_CGNS"
DEFAULT_CGNS_PATH = Path("examples/steadytest_001/input/ANSYS_steadytest_001.cgns")
DEFAULT_OUTPUT_ROOT = Path("examples/results/steadytest_001")
JOURNAL_NAME = "validate_steadytest_001.jou"
SUMMARY_NAME = "summary.json"
TRANSCRIPT_NAME = "validate_steadytest_001.trn"

JournalRunner = Callable[..., int]


@dataclass(frozen=True)
class ValidationRun:
    cgns_path: Path
    result_dir: Path
    journal_path: Path
    transcript_path: Path
    summary_path: Path
    command: list[str]
    dry_run: bool
    return_code: int
    transcript_inspection: TranscriptInspection | None


def default_result_dir(root: Path | str, timestamp: str) -> Path:
    return Path(root) / timestamp


def default_cgns_path(env: Mapping[str, str] | None = None) -> Path:
    values = os.environ if env is None else env
    return Path(values.get(STEADYTEST_CGNS_ENV, str(DEFAULT_CGNS_PATH)))


def validation_config(
    base_config: FluentConfig,
    dimension: str | None = None,
    processors: int | None = None,
    gui: bool = False,
) -> FluentConfig:
    overrides: dict[str, object] = {"processors": processors if processors is not None else 1}
    if dimension:
        overrides["dimension"] = dimension
    if gui:
        overrides["gui"] = True
    return replace(base_config, **overrides)


def current_timestamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def validation_summary(run: ValidationRun) -> dict[str, object]:
    transcript_check = None
    if run.transcript_inspection is not None:
        transcript_check = {
            "exists": run.transcript_inspection.exists,
            "failure_markers": run.transcript_inspection.failure_markers,
            "mesh_check_seen": run.transcript_inspection.mesh_check_seen,
            "mesh_quality_seen": run.transcript_inspection.mesh_quality_seen,
            "validation_ok": run.transcript_inspection.validation_ok,
        }

    ok = run.return_code == 0 and (run.dry_run or bool(run.transcript_inspection.validation_ok))
    return {
        "ok": ok,
        "cgns": str(run.cgns_path),
        "result_dir": str(run.result_dir),
        "journal": str(run.journal_path),
        "transcript": str(run.transcript_path),
        "summary": str(run.summary_path),
        "transcript_check": transcript_check,
        "command": run.command,
        "dry_run": run.dry_run,
        "return_code": run.return_code,
    }


def create_validation_run(
    cgns_path: Path | str | None = None,
    output_root: Path | str = DEFAULT_OUTPUT_ROOT,
    timestamp: str | None = None,
    config: FluentConfig | None = None,
    dry_run: bool = False,
    runner: JournalRunner = run_journal_in_session,
) -> ValidationRun:
    cgns = Path(cgns_path).resolve() if cgns_path is not None else default_cgns_path().resolve()
    if not dry_run and not cgns.exists():
        raise FileNotFoundError(f"CGNS file was not found: {cgns}")

    if config is None:
        config = FluentConfig.from_env()

    result_dir = default_result_dir(output_root, timestamp or current_timestamp())
    result_dir.mkdir(parents=True, exist_ok=True)

    journal_path = result_dir / JOURNAL_NAME
    transcript_path = result_dir / TRANSCRIPT_NAME
    summary_path = result_dir / SUMMARY_NAME
    launch_report_path = result_dir / "launch_report.json"

    journal_path.write_text(
        build_cgns_mesh_import_journal(cgns, transcript_path),
        encoding="utf-8",
    )

    command = runtime_execution_descriptor(journal_path)
    return_code = (
        0
        if dry_run
        else runner(journal_path, config, report_path=launch_report_path)
    )
    transcript_inspection = None if dry_run else inspect_validation_transcript(transcript_path)

    run = ValidationRun(
        cgns_path=cgns,
        result_dir=result_dir,
        journal_path=journal_path,
        transcript_path=transcript_path,
        summary_path=summary_path,
        command=command,
        dry_run=dry_run,
        return_code=return_code,
        transcript_inspection=transcript_inspection,
    )
    summary_path.write_text(json.dumps(validation_summary(run), indent=2), encoding="utf-8")
    return run


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate the steadytest_001 CGNS mesh.")
    parser.add_argument("--cgns", type=Path)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    parser.add_argument("--dimension", choices=["2d", "2ddp", "3d", "3ddp"])
    parser.add_argument("--processors", type=int)
    parser.add_argument("--gui", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    config = validation_config(
        FluentConfig.from_env(),
        dimension=args.dimension,
        processors=args.processors,
        gui=args.gui,
    )

    run = create_validation_run(
        cgns_path=args.cgns,
        output_root=args.output_root,
        config=config,
        dry_run=args.dry_run,
    )
    print(json.dumps(validation_summary(run), indent=2), flush=True)
    return run.return_code


if __name__ == "__main__":
    raise SystemExit(main())
