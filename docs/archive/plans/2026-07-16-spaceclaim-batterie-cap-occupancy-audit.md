# SpaceClaim Batterie Cap Occupancy Audit Implementation Plan

> **For agentic workers:** Execute inline in the current working tree. Do not create a worktree, dispatch subagents, commit, or modify Ansys licensing.

**Goal:** Determine with direct SpaceClaim V241 point-containment queries whether the 12 measured pipe-section disks separate void from solid or void from void.

**Architecture:** Add a generic point-containment check to the existing preprocess Doctor, then extend the existing Batterie geometry measurement workflow with one structured cap-occupancy artifact. Keep the source STEP read-only and stop before repair or extraction.

**Tech Stack:** Python 3.11, pytest, Ruff, SpaceClaim V241/IronPython 2.7, trusted PowerShell Runner.

## Global Constraints

- Run real Ansys work only through `scripts/windows/run-ansys-job.ps1`.
- Preserve source STEP and all prior append-only result directories.
- Do not call repair, deletion, extraction, license, or arbitrary execution APIs.
- Keep `ready_for_extraction=false` in this phase.
- Do not commit.

---

### Task 1: Prove point containment on the generic fixture

**Files:**
- Modify: `tests/local_ansys/spaceclaim/test_diagnostics.py`
- Modify: `src/fluent_automation/local_ansys/spaceclaim/diagnostics.py`
- Modify: `src/fluent_automation/local_ansys/spaceclaim/scripts/preprocess_doctor.py`

- [x] Add failing tests requiring an exact ninth `point_containment` check and three recorded fixture probes.
- [x] Run the focused tests and confirm failure because the check is absent.
- [x] Query `master_or_self(body).Shape.ContainsPoint(Point.Create(...))` for a wall point, bore point, and exterior point without changing geometry.
- [x] Run focused tests and Ruff; require 9/9 in fake acceptance.
- [x] Run the real preprocess Doctor in a new result directory and require 9/9, return code 0, and no remaining PID.

### Task 2: Define the cap-occupancy artifact contract

**Files:**
- Modify: `tests/cases/batterie_heat_exchanger/test_measurement.py`
- Modify: `src/fluent_automation/cases/batterie_heat_exchanger/geometry/measurement.py`

- [x] Add failing tests requiring `cap_occupancy_path`, `review_all_caps` view, and `cap_occupancy_complete` acceptance.
- [x] Require exactly 12 records, matching source hash, measured diameter provenance, complete positive/negative probes, allowed classifications, and no ambiguity.
- [x] Make a missing, malformed, or ambiguous record fail the workflow while leaving extraction readiness false.
- [x] Implement the minimal host request, artifact validation, and acceptance fields.
- [x] Run focused tests and Ruff.

### Task 3: Add V241 cap probes

**Files:**
- Modify: `tests/cases/batterie_heat_exchanger/test_measurement.py`
- Modify: `src/fluent_automation/cases/batterie_heat_exchanger/geometry/spaceclaim_scripts/measure_coil.py`

- [x] Add a failing static contract test for `ContainsPoint`, multiple wall-thickness-derived offsets, all 12 candidate records, and forbidden mutating APIs.
- [x] For each directly measured inner-diameter planar candidate, probe the owning solid at center plus and minus the face normal using at least two offsets below the measured wall thickness.
- [x] Serialize raw booleans before deriving `void_to_solid`, `void_to_void`, `solid_to_solid`, or `ambiguous`.
- [x] Record candidate centers, normals, adjacent geometry types, diameter, area, source hash, and two-column/six-level distribution evidence.
- [x] Export `review_all_caps.png`; do not rename candidates as inlet or outlet.
- [x] Run focused tests and Ruff.

### Task 4: Run the real audit and stop at the decision gate

- [x] Create a new append-only `geometry_measure` job and execute it only through the trusted Runner.
- [x] Require source hash unchanged, `cap_occupancy_complete=true`, 12 classified records, nonempty artifact/view, return code 0, and no remaining PID.
- [x] Inspect classification counts and representative probes from both columns and all six layers.
- [x] Do not repair or extract; choose the next geometry strategy only from the measured classifications.

### Task 5: Update durable documentation and verify the repository

**Files:**
- Modify: `docs/guides/spaceclaim-geometry-audit.md`
- Modify: `src/fluent_automation/cases/batterie_heat_exchanger/README.md`
- Modify: `src/fluent_automation/local_ansys/spaceclaim/README.md`

- [x] Replace the provisional `suspected_breaks` interpretation with the measured cap-occupancy conclusion.
- [x] Document the 9/9 Doctor, artifact fields, decision gate, and retained failed attempts.
- [x] Run all pytest tests, Ruff, `git diff --check`, PowerShell parser checks, and final process audit.
- [x] Report all changes as uncommitted.
