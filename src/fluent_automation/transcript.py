from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

FAILURE_MARKERS = (
    "Error:",
    "Fatal error",
    "BAD TERMINATION",
    "Received signal",
    "Warning: An error or interrupt occurred",
    "Unexpected license problem",
    "Cannot initialize ANSYS Licensing context",
)


@dataclass(frozen=True)
class TranscriptInspection:
    path: Path
    exists: bool
    failure_markers: list[str]
    mesh_check_seen: bool
    mesh_quality_seen: bool
    validation_ok: bool


def inspect_validation_transcript(path: Path | str) -> TranscriptInspection:
    transcript_path = Path(path)
    if not transcript_path.exists():
        return TranscriptInspection(
            path=transcript_path,
            exists=False,
            failure_markers=["transcript file was not created"],
            mesh_check_seen=False,
            mesh_quality_seen=False,
            validation_ok=False,
        )

    text = transcript_path.read_text(encoding="utf-8", errors="replace")
    failure_markers = [marker for marker in FAILURE_MARKERS if marker in text]
    mesh_check_seen = "/mesh/check" in text and "Checking mesh" in text
    mesh_quality_seen = "/mesh/quality" in text and "Mesh Quality:" in text
    validation_ok = not failure_markers and mesh_check_seen and mesh_quality_seen

    if not mesh_check_seen:
        failure_markers.append("/mesh/check did not complete")
    if not mesh_quality_seen:
        failure_markers.append("/mesh/quality did not complete")

    return TranscriptInspection(
        path=transcript_path,
        exists=True,
        failure_markers=failure_markers,
        mesh_check_seen=mesh_check_seen,
        mesh_quality_seen=mesh_quality_seen,
        validation_ok=validation_ok,
    )
