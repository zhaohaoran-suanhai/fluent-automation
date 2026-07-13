from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class WorkflowArtifacts:
    run_root: Path
    launch_report: Path
    checkpoint: Path
    acceptance: Path
    reload_audit: Path
    initialized_case: Path
    initialized_data: Path
    short_case: Path
    short_data: Path
    final_case: Path
    final_data: Path

    @classmethod
    def from_run_root(cls, run_root: Path) -> WorkflowArtifacts:
        evidence = run_root / "evidence"
        solver = run_root / "solver"
        return cls(
            run_root=run_root,
            launch_report=evidence / "launch_report.json",
            checkpoint=evidence / "checkpoint.json",
            acceptance=evidence / "acceptance.json",
            reload_audit=evidence / "reload_audit.json",
            initialized_case=solver / "initialized.cas.h5",
            initialized_data=solver / "initialized.dat.h5",
            short_case=solver / "short-run.cas.h5",
            short_data=solver / "short-run.dat.h5",
            final_case=solver / "final.cas.h5",
            final_data=solver / "final.dat.h5",
        )
