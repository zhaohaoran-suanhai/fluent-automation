# SpaceClaim Batterie Manual Review Package Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `executing-plans` to implement this plan inline in the current working tree. Do not create a worktree, dispatch subagents, or commit without explicit user authorization.

**Goal:** Extend `batterie_heat_exchanger.geometry_measure` so one trusted SpaceClaim run produces a non-mutating, named, reviewable SCDOC and evidence package for the two measured inner-wall components.

**Architecture:** Keep the existing registered workflow and V241 script. The script derives review selections from the same measured topology, creates six fixed named selections, exports group views, writes a manifest, and saves a second SCDOC after naming. The host handler strictly validates every new artifact without changing the extraction gate.

**Tech Stack:** Python 3.11, pytest, Ruff, SpaceClaim 2024 R1 V241/IronPython 2.7, trusted PowerShell Runner.

## Global Constraints

- Real SpaceClaim execution uses only `scripts/windows/run-ansys-job.ps1 -Job <json>`.
- Source STEP and prior result directories remain unchanged.
- Do not call Stitch, Combine, Fill, Volume Extract, delete, move, or repair commands.
- Keep case semantics under `fluent_automation.cases.batterie_heat_exchanger`.
- `review_package_complete` must not override `ready_for_extraction`.
- Do not commit or push without a new explicit user instruction.

---

### Task 1: Define the review artifact contract with failing tests

**Files:**
- Modify: `tests/cases/batterie_heat_exchanger/test_measurement.py`
- Modify: `src/fluent_automation/cases/batterie_heat_exchanger/geometry/measurement.py`

**Interfaces:**
- Consumes: existing `run_geometry_measurement(context, launch_function=...)`.
- Produces: request keys `review_scdoc_path`, `review_manifest_path`, and four `view_review_*_path` keys; acceptance field `review_package_complete`.

- [ ] Add a fake-launcher test requiring the new request keys and writing nonempty fake review artifacts.
- [ ] Add a failure test where one review artifact is absent and require `result.ok is False` and `review_package_complete is False`.
- [ ] Run `python -m pytest tests/cases/batterie_heat_exchanger/test_measurement.py -q` and confirm RED because the handler does not request or validate these files.
- [ ] Extend the handler minimally: create the paths, pass them in the fixed request, include them in required paths/artifacts, and expose `review_package_complete`.
- [ ] Re-run the focused tests and require GREEN.

---

### Task 2: Generate fixed review groups and manifest in V241

**Files:**
- Modify: `tests/cases/batterie_heat_exchanger/test_measurement.py`
- Modify: `src/fluent_automation/cases/batterie_heat_exchanger/geometry/spaceclaim_scripts/measure_coil.py`

**Interfaces:**
- Produces named selections `review_terminal_1`, `review_terminal_2`, `review_inner_component_1`, `review_inner_component_2`, `review_planar_candidates`, and `review_first_blocking_caps`.
- Produces JSON manifest with exact `group_member_counts`, `source_sha256`, `measurement_path`, `review_order`, and `forbidden_actions`.

- [ ] Add a static contract test requiring all six names, `NamedSelection.Create`, manifest writing, group-view exports, and final `SaveAsSnapshot`.
- [ ] Add forbidden-string checks for repair/extraction commands and arbitrary script execution.
- [ ] Run the new static test and confirm RED.
- [ ] During face enumeration, retain single-circle planar faces and their directly measured circle diameters.
- [ ] After measurement, filter planar candidates by the measured inner diameter; derive suspected breaks only when their circular edge touches a face in either known inner-wall component.
- [ ] Require exactly two terminals, two nonempty inner-wall components, nonempty planar candidates, and nonempty suspected breaks before creating groups.
- [ ] Create six named selections, write manifest counts, export four selection-active PNGs, then save `manual-review.scdoc`.
- [ ] Re-run focused tests and Ruff; require GREEN.

---

### Task 3: Run the real review package and verify the manual gate

**Files:**
- Create ignored job: `examples/results/jobs/<UNIQUE_ID>_batterie_geometry_measure.json`
- Create ignored result: `examples/results/batterie_heat_exchanger/geometry_measure/<UNIQUE_ID>/`

**Interfaces:**
- Consumes: the same source STEP and registered `batterie_heat_exchanger.geometry_measure` workflow.
- Produces: measured report, manual review manifest/SCDOC, group views, acceptance, launch report, and process audit.

- [ ] Create a new unique job; never reuse `20260715_104057`.
- [ ] Execute only through the trusted Runner.
- [ ] Require `evidence_ok=true`, `review_package_complete=true`, `ready_for_extraction=false`, source hash unchanged, launch return code 0, and no remaining owned PID.
- [ ] Open the manifest and verify every group is present and has a positive member count.
- [ ] Independently verify that `manual-review.scdoc` and every group view are nonempty.
- [ ] Stop before repair or extraction.

---

### Task 4: Document exact GUI review steps and run repository verification

**Files:**
- Modify: `docs/guides/spaceclaim-geometry-audit.md`
- Modify: `src/fluent_automation/cases/batterie_heat_exchanger/README.md`

- [ ] Record the exact generated SCDOC path pattern, six group names, Chinese SpaceClaim menu sequence, expected measurements, screenshot checklist, and prohibited actions.
- [ ] Run `python -m pytest -q` and require all tests pass.
- [ ] Run `python -m ruff check .` and require no errors.
- [ ] Run `git diff --check` and require no whitespace errors.
- [ ] Confirm no task-owned Ansys process remains and report uncommitted files without committing.
