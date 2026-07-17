# SpaceClaim Batterie Centerline Path Audit Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan inline. Do not create a worktree, dispatch subagents, commit, or modify Ansys licensing.

**Goal:** Add a read-only SpaceClaim V241 audit that inventories the 22 mm pipe outer surfaces and proves whether they form one ordered, branch-free path between the two measured terminals.

**Architecture:** Extend the existing `batterie_heat_exchanger.geometry_measure` workflow instead of creating a second launcher or import route. First validate a structured raw surface inventory; run a real checkpoint to learn the imported topology; then derive and validate the path graph only when the inventory supplies two endpoints per primitive.

**Tech Stack:** Python 3.11, pytest, Ruff, SpaceClaim V241/IronPython 2.7, trusted PowerShell Runner.

## Global Constraints

- Execute real Ansys work only through `scripts/windows/run-ansys-job.ps1 -Job <json>`.
- Preserve the source STEP and every previous append-only result directory.
- Keep all geometry operations read-only; do not call repair, deletion, Sweep, extraction, license, or arbitrary execution APIs.
- Keep `ready_for_extraction=false` throughout this plan.
- Do not commit.

---

### Task 1: Define the surface-inventory host contract

**Files:**
- Modify: `tests/cases/batterie_heat_exchanger/test_measurement.py`
- Modify: `src/fluent_automation/cases/batterie_heat_exchanger/geometry/measurement.py`

**Interfaces:**
- Consumes: existing measurement `outer_diameter_mm`, source hash, measurement path.
- Produces: `_centerline_surface_inventory_is_complete(...)`, artifact `centerline_surface_inventory`, view `review_centerline_surfaces`, acceptance `centerline_surface_inventory_complete`.

- [x] Write failing tests that require `centerline_surface_inventory_path` and `view_review_centerline_surfaces_path` in the fixed request.
- [x] Require a SpaceClaim provenance string, matching source hash and measurement path, pipe radius equal to half the measured outer diameter, a nonempty list of `Cylinder` or `Torus` records, finite frames, positive radii and serialized boundary-circle centers.
- [x] Reject missing, malformed, non-finite, wrong-radius or unsupported records while preserving `ready_for_extraction=false`.
- [x] Run the focused test and confirm it fails because the request and validator are absent.
- [x] Implement the minimal host validator, artifact wiring and acceptance field.
- [x] Run the focused tests and Ruff; require green.

### Task 2: Emit the read-only V241 surface inventory

**Files:**
- Modify: `tests/cases/batterie_heat_exchanger/test_measurement.py`
- Modify: `src/fluent_automation/cases/batterie_heat_exchanger/geometry/spaceclaim_scripts/measure_coil.py`

**Interfaces:**
- Consumes: measured outer diameter and the imported source body.
- Produces: `centerline_surface_inventory.json` with raw geometry/frame/radius/boundary records.

- [x] Write a failing static contract test requiring `Cylinder`, `Torus`, `geometry.Frame`, transformed frame vectors, boundary `Circle` centers, `MajorRadius`, `MinorRadius` and `review_centerline_surfaces` export.
- [x] Add a forbidden-token assertion for mutating APIs, including Sweep/Pull creation commands.
- [x] Select only faces whose cylinder radius or torus minor radius equals the measured 11 mm outer radius within 0.01 mm.
- [x] Serialize unique face keys, repeatable carrier signatures, type, area, face centers, transformed frames, radii and circular boundaries.
- [x] Export the selected-face view and write an explicit `ok=false` artifact if any required V241 property cannot be read.
- [x] Run focused tests and Ruff; require green.

### Task 3: Run the real inventory checkpoint

**Files:**
- Create: `examples/results/jobs/<timestamp>_batterie_geometry_measure.json`
- Append only: `examples/results/batterie_heat_exchanger/geometry_measure/<timestamp>/`

**Interfaces:**
- Consumes: the approved source STEP through the existing workflow.
- Produces: real surface inventory evidence used to decide whether direct graph construction is valid.

- [x] Execute the new job only through the trusted Runner.
- [x] Require source hash unchanged, inventory complete, nonempty view, return code 0 and no remaining PID.
- [x] Inspect geometry-type counts, radius distributions and boundary-circle counts.
- [x] Stop because the six 200 mm Torus carriers expose three boundary centers; write the cap-anchor and angular-coverage revision from retained evidence.

### Task 4: Define and implement the path-graph contract

**Files:**
- Modify: `tests/cases/batterie_heat_exchanger/test_measurement.py`
- Modify: `src/fluent_automation/cases/batterie_heat_exchanger/geometry/measurement.py`
- Modify: `src/fluent_automation/cases/batterie_heat_exchanger/geometry/spaceclaim_scripts/measure_coil.py`

**Interfaces:**
- Consumes: complete surface inventory and the two measured terminal centers.
- Produces: `centerline_path.json`, `centerline_path_complete`, `ready_for_centerline_sweep`.

- [x] Write failing tests for endpoint clustering at 0.01 mm, one component, degree distribution `[1, 1, 2, ...]`, no branch, no duplicate edge, terminal matching and ordered traversal.
- [x] Confirm failures because the path artifact and graph validator are absent.
- [x] Convert Cylinder/R25 boundaries and R200 carrier-adjacent anchors into graph edges; merge endpoints by Euclidean distance, never by rounded absolute-coordinate lookup alone.
- [x] Serialize nodes, primitive edges, ordered edge signatures, component count, endpoint count, branch count, duplicate count and terminal-match distances.
- [x] Set `ready_for_centerline_sweep=true` only when all graph and terminal gates pass; leave `ready_for_extraction=false` unconditionally.
- [x] Run focused tests and Ruff; require green.

### Task 5: Run the real path audit and document the decision

**Files:**
- Modify: `docs/guides/spaceclaim-geometry-audit.md`
- Modify: `src/fluent_automation/cases/batterie_heat_exchanger/README.md`
- Modify: `docs/designs/2026-07-16-spaceclaim-batterie-centerline-path-audit-design.md`

**Interfaces:**
- Consumes: the real path audit result.
- Produces: a durable go/no-go decision for the later Sweep design.

- [x] Run a new append-only real job through the trusted Runner.
- [x] Require source hash unchanged, path artifact complete, one component, exactly two degree-1 endpoints, zero branches/duplicates, both terminal matches, return code 0 and no remaining PID.
- [x] Document measured primitive counts, ordered path length, terminal distances and the retained duplicate-signature failure.
- [x] Run all pytest tests, Ruff, `git diff --check`, PowerShell parser checks and final process audit.
- [x] Report all changes as uncommitted and stop before Sweep implementation.
