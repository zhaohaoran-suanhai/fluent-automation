# SpaceClaim Batterie Coil Extraction Validation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `executing-plans` to implement this plan task-by-task in the current user-approved working tree. Do not create a worktree, dispatch subagents, or create commits.

**Goal:** Prove with SpaceClaim 2024 R1 that the complete connected Batterie coil can be measured from source geometry, minimally repaired when evidence requires it, converted into one internal-fluid volume, named, saved, and independently reloaded.

**Architecture:** Keep `scripts/windows/run-ansys-job.ps1` as the only real Ansys entry. Add one generic geometry-operations Doctor under `local_ansys.spaceclaim`, and keep all coil measurements, topology rules, extraction, and reload gates under `cases.batterie_heat_exchanger`. Use separate append-only jobs for measurement, extraction, and reload so a successful process exit can never substitute for geometry acceptance.

**Tech Stack:** Python 3.11, pytest, ruff, PowerShell, SpaceClaim 2024 R1 Script API V241/IronPython, SpaceClaim `MeasureHelper`, `StitchFaces`, `VolumeExtract`, `NamedSelection`, and SCDOC snapshots.

## Global Constraints

- Real Ansys execution is allowed only through `scripts/windows/run-ansys-job.ps1 -Job <job-json>`.
- Do not alter license files, services, environment selection, Licensing Settings, or user Ansys processes.
- Do not create a second launcher, arbitrary script input, arbitrary executable input, or per-case PowerShell wrapper.
- Keep the STEP source read-only; copy it into each new run root and verify SHA-256 before and after SpaceClaim.
- Put real job JSON under `examples/results/jobs/` and real outputs under `examples/results/`.
- Treat the result directory as append-only; never overwrite a failed or successful run.
- Do not hard-code screenshot-derived diameter, radius, wall thickness, area, perimeter, or a `0.01 mm` tolerance.
- All dimensional truth must come from V241 `MeasureHelper` or direct V241 geometry properties and include raw measurement evidence.
- Treat the physical object as one connected serpentine coil; do not split it by axial layer.
- Do not run Stitch/Combine unless the measurement report identifies exact coil interfaces that are not topologically joined.
- Do not enter Fluent Meshing or solver work in this plan.
- Do not commit, push, reset, clean prior evidence, or modify unrelated working-tree changes.

---

## File Map

### Generic SpaceClaim platform

- Modify `src/fluent_automation/local_ansys/spaceclaim/diagnostics.py`: register and host `doctor.spaceclaim.geometry_ops`.
- Create `src/fluent_automation/local_ansys/spaceclaim/scripts/geometry_ops_doctor.py`: disposable V241 geometry-operation proof.
- Modify `src/fluent_automation/local_ansys/spaceclaim/scripts/README.md` and module README.
- Modify `tests/local_ansys/spaceclaim/test_diagnostics.py`.

### Batterie case

- Create `src/fluent_automation/cases/batterie_heat_exchanger/geometry/contracts.py`: pure report validation and gates.
- Create `src/fluent_automation/cases/batterie_heat_exchanger/geometry/measurement.py`: source protection and measurement host workflow.
- Create `src/fluent_automation/cases/batterie_heat_exchanger/geometry/extraction.py`: extraction host workflow.
- Create `src/fluent_automation/cases/batterie_heat_exchanger/geometry/reload.py`: independent reload host workflow.
- Create `src/fluent_automation/cases/batterie_heat_exchanger/geometry/spaceclaim_scripts/measure_coil.py`.
- Create `src/fluent_automation/cases/batterie_heat_exchanger/geometry/spaceclaim_scripts/extract_internal_volume.py`.
- Create `src/fluent_automation/cases/batterie_heat_exchanger/geometry/spaceclaim_scripts/reload_internal_volume.py`.
- Modify `src/fluent_automation/cases/batterie_heat_exchanger/registration.py` and module README files.
- Create `tests/cases/batterie_heat_exchanger/test_contracts.py`, `test_measurement.py`, `test_extraction.py`, and `test_reload.py`.
- Modify `tests/cases/batterie_heat_exchanger/test_registration.py`.

### Catalog, architecture, and documentation

- Modify `tests/test_workflow_catalog.py` for four new workflow names.
- Modify architecture tests only if a new fixed script token needs an explicit assertion; do not relax launcher boundaries.
- Modify `docs/guides/spaceclaim-geometry-audit.md`, `docs/guides/ansys-trusted-job-runner.md`, and relevant README files.

---

### Task 1: Add measurement and extraction contracts as pure Python gates

**Files:**
- Create: `src/fluent_automation/cases/batterie_heat_exchanger/geometry/contracts.py`
- Create: `tests/cases/batterie_heat_exchanger/test_contracts.py`

**Interfaces:**
- Produces: `evaluate_measurement_report(report: Mapping[str, object]) -> dict[str, object]`
- Produces: `evaluate_extraction_report(report: Mapping[str, object]) -> dict[str, object]`
- Produces: `evaluate_reload_report(report: Mapping[str, object], extraction: Mapping[str, object]) -> dict[str, object]`

- [ ] **Step 1: Write failing tests for measurement provenance**

Use arbitrary dimensions so the tests prove the implementation is not tied to screenshot values:

```python
def valid_measurement() -> dict[str, object]:
    return {
        "ok": True,
        "measurement_source": "spaceclaim-v241",
        "source_unit": "mm",
        "raw_measurements_complete": True,
        "connected_coil_count": 1,
        "connected_inner_wall_count": 1,
        "true_terminal_count": 2,
        "unclassified_interface_count": 0,
        "inner_diameter_mm": 13.5,
        "outer_diameter_mm": 16.25,
        "wall_thickness_mm": 1.375,
        "dimension_consistency_ok": True,
        "terminal_faces": [{"signature": "a"}, {"signature": "b"}],
    }


def test_measurement_gate_accepts_spaceclaim_measured_arbitrary_dimensions() -> None:
    gate = evaluate_measurement_report(valid_measurement())
    assert gate["evidence_ok"] is True
    assert gate["ready_for_extraction"] is True
    assert gate["measurement_source"] == "spaceclaim-v241"


def test_measurement_gate_rejects_screenshot_or_derived_only_measurements() -> None:
    report = valid_measurement()
    report["measurement_source"] = "screenshot-calculation"
    gate = evaluate_measurement_report(report)
    assert gate["evidence_ok"] is False
    assert gate["ready_for_extraction"] is False
```

- [ ] **Step 2: Run the focused tests and require import failure**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests\cases\batterie_heat_exchanger\test_contracts.py -q
```

Expected: collection fails because `contracts.py` does not exist.

- [ ] **Step 3: Implement strict pure gates**

The measurement gate must require finite positive measured dimensions, two terminal signatures, one connected coil, one connected inner-wall component, zero unclassified interfaces, and `measurement_source == "spaceclaim-v241"`. It must not compare dimensions to any case constant.

The extraction gate must require:

```python
required = {
    "ok": True,
    "geometry_source": "spaceclaim-v241-volume-extract",
    "fluid_body_count": 1,
    "fluid_connected_component_count": 1,
    "fluid_volume_positive": True,
    "terminal_face_count": 2,
    "wall_face_count_positive": True,
    "named_selections_complete": True,
    "non_fluid_body_count": 0,
    "source_unchanged": True,
}
```

The reload gate must compare extraction and reload values using the exact values serialized by SpaceClaim: source hash, body count, connected-component count, face count, named-selection membership counts, bounding box, and volume. Floating comparison tolerances must come from the extraction report's dimensionally correct `measured_repeatability.length_mm` and `measured_repeatability.volume_mm3` fields; absence of either field is a failure, not a default tolerance.

- [ ] **Step 4: Run focused tests and require success**

- [ ] **Step 5: Run Ruff and `git diff --check`**

Do not commit.

---

### Task 2: Add a generic V241 geometry-operations Doctor

**Files:**
- Modify: `src/fluent_automation/local_ansys/spaceclaim/diagnostics.py`
- Create: `src/fluent_automation/local_ansys/spaceclaim/scripts/geometry_ops_doctor.py`
- Modify: `tests/local_ansys/spaceclaim/test_diagnostics.py`
- Modify: `src/fluent_automation/local_ansys/spaceclaim/scripts/README.md`

**Interfaces:**
- Registers: `doctor.spaceclaim.geometry_ops`, application `spaceclaim`, mode `batch`, no inputs or parameters
- Produces: `artifacts/spaceclaim-geometry-ops-doctor.json`
- Produces: `artifacts/spaceclaim-geometry-ops-doctor.scdoc`

- [ ] **Step 1: Write failing registration and handler tests**

Add a registry test with an exact empty input/parameter contract. The fake launcher must write checks for `create_body`, `measure_circle`, `measure_cylinder`, `measure_distance`, `selection`, `named_selection`, `save_snapshot`, and `reload_snapshot`; acceptance is true only when every check is true and the API is `V241`.

```python
assert result.acceptance == {
    "ok": True,
    "api_version": "V241",
    "checks_passed": 8,
    "checks_total": 8,
}
```

- [ ] **Step 2: Run the focused tests and require failure**

- [ ] **Step 3: Add a fixed IronPython Doctor script**

Use only V241 documented commands and a disposable new document. The script must use these locally documented APIs:

```python
CylinderBody.Create(center, start, end, ExtrudeType.Add)
Selection.Create(doc_object)
MeasureHelper.CircleDiameter(selection)
MeasureHelper.CylinderDiameter(selection)
MeasureHelper.MinDistanceBetweenObjects(obj_a, obj_b)
NamedSelection.Create(primary, secondary)
NamedSelection.Rename(old_name, new_name)
document.SaveAsSnapshot(output_path)
Document.Open(output_path, None)
```

Create an outer and inner coaxial cylinder using measured geometry operations. Every result must be read back from SpaceClaim and serialized; do not accept a command merely because it did not raise. The Doctor must not contain case names, STEP paths, license access, `exec`, `eval`, subprocesses, or arbitrary request fields.

- [ ] **Step 4: Implement the host handler and register it**

The request contains only fixed result and SCDOC paths. The host counts checks and returns false for a missing check, non-boolean result, missing SCDOC, wrong API, or script error.

- [ ] **Step 5: Run SpaceClaim unit and architecture tests**

Do not run the real Doctor yet. Do not commit.

---

### Task 3: Add the read-only coil measurement workflow

**Files:**
- Create: `src/fluent_automation/cases/batterie_heat_exchanger/geometry/measurement.py`
- Create: `src/fluent_automation/cases/batterie_heat_exchanger/geometry/spaceclaim_scripts/measure_coil.py`
- Create: `tests/cases/batterie_heat_exchanger/test_measurement.py`
- Modify: `src/fluent_automation/cases/batterie_heat_exchanger/registration.py`
- Modify: `tests/cases/batterie_heat_exchanger/test_registration.py`

**Interfaces:**
- Registers: `batterie_heat_exchanger.geometry_measure`
- Input: `source_geometry`
- Produces: `artifacts/coil_measurement.json`, `artifacts/measured-source.scdoc`, annotated views, and acceptance

- [ ] **Step 1: Write failing host workflow tests**

Require source copy/hash protection, fixed request keys, no parameters, and two separate statuses:

```python
assert result.ok is True  # complete measurement evidence
assert result.acceptance["evidence_ok"] is True
assert result.acceptance["ready_for_extraction"] is False  # fake report has unresolved interfaces
```

Add a second fake report with one connected coil, one connected inner wall, two terminals, zero unresolved interfaces, and arbitrary measured dimensions; only that report may set `ready_for_extraction=true`.

- [ ] **Step 2: Run focused tests and require import/registration failures**

- [ ] **Step 3: Implement the host workflow**

Follow the audit source-copy and SHA-256 pattern, but write a new request and artifacts. Call `evaluate_measurement_report` and keep the evidence-complete status separate from extraction readiness.

- [ ] **Step 4: Write static contract tests for the V241 script**

Require these tokens:

```text
MeasureHelper.CircleDiameter
MeasureHelper.CylinderDiameter
MeasureHelper.MinDistanceBetweenObjects
Selection.Create
ConvertToAdjacent
GetDescendants
SaveAsSnapshot
```

Reject literal source dimensions (`20.0`, `22.0`, `1.0` used as geometry expectations), screenshot-derived fields, license access, process launches, and writes to the original source path.

- [ ] **Step 5: Implement SpaceClaim measurement and topology traversal**

The script must:

1. open only the run-root source copy;
2. enumerate planar faces with two circular boundary edges as annular candidates;
3. call `MeasureHelper.CircleDiameter(Selection.Create(edge))` for both circles;
4. call `MeasureHelper.CylinderDiameter(Selection.Create(face))` for adjacent cylindrical faces;
5. call `MeasureHelper.MinDistanceBetweenObjects(inner_face, outer_face)` for wall-thickness evidence when an inner/outer surface pair is geometrically supported;
6. traverse shared-edge face adjacency to build connected inner-wall components;
7. identify coincident opposing annular faces as segment interfaces and unpaired exposed annular faces as terminal candidates;
8. call the V241 stitch problem-area detector without fixing anything and serialize reported problem areas;
9. derive repeatability/tolerance evidence from repeated SpaceClaim measurements rather than a case constant;
10. export annotated and standard views and save a measurement SCDOC snapshot.

Every face record must include a stable geometric signature: measured circle diameters, center, normal, parent/body path, adjacency types, and bounding box. Temporary face indexes are diagnostic only.

- [ ] **Step 6: Run focused tests, Ruff, and architecture tests**

Do not run extraction. Do not commit.

---

### Task 4: Prove the generic Doctor and real coil measurement

**Files:**
- Create ignored jobs and append-only result roots under `examples/results/`

- [ ] **Step 1: Run `doctor.spaceclaim.geometry_ops` through the unique Runner**

Require return code 0, all eight checks true, non-empty SCDOC, independent reload success, source-free operation, and no remaining owned PID.

- [ ] **Step 2: Run `batterie_heat_exchanger.geometry_measure` through the unique Runner**

Require source hash unchanged, complete raw measurement evidence, non-empty annotated views, and no remaining owned PID.

- [ ] **Step 3: Apply the topology checkpoint**

Proceed to extraction only if the SpaceClaim report proves:

- exactly one physical coil path across axial passes and end bends;
- exactly two exposed annular terminals;
- one connected inner-wall component, or a finite explicit set of coil-only unjoined interfaces;
- no terminal/interface classification ambiguity;
- direct SpaceClaim inner/outer diameter and wall-thickness measurements are internally consistent;
- no fins or support faces are included in the inner-wall selection.

If any item fails, retain evidence and revise only measurement/classification through a new failing test. Do not run Volume Extract.

---

### Task 5: Add guarded internal-volume extraction

**Files:**
- Create: `src/fluent_automation/cases/batterie_heat_exchanger/geometry/extraction.py`
- Create: `src/fluent_automation/cases/batterie_heat_exchanger/geometry/spaceclaim_scripts/extract_internal_volume.py`
- Create: `tests/cases/batterie_heat_exchanger/test_extraction.py`
- Modify: `src/fluent_automation/cases/batterie_heat_exchanger/registration.py`
- Modify: `tests/cases/batterie_heat_exchanger/test_registration.py`

**Interfaces:**
- Registers: `batterie_heat_exchanger.extract_internal_volume`
- Inputs: `source_geometry`, `measurement_report`
- Produces: `artifacts/internal-fluid.scdoc`, `artifacts/extraction_manifest.json`, views, and acceptance

- [ ] **Step 1: Write failing host tests**

Test that extraction refuses to launch when `evaluate_measurement_report(...)["ready_for_extraction"]` is false, source SHA differs, report provenance is not SpaceClaim V241, terminal signatures are not exactly two, or unresolved interfaces remain.

Test successful fake extraction with arbitrary measured dimensions. Require the output gate, source hash, SCDOC, manifest, named-selection membership, views, script log, and launch report.

- [ ] **Step 2: Run focused tests and require import/registration failures**

- [ ] **Step 3: Implement the guarded host workflow**

Copy and hash both inputs into the new run root. Recompute the original STEP hash after launch. Never pass arbitrary script options; the fixed request carries only source-copy path, copied measurement-report path, and fixed output paths.

- [ ] **Step 4: Add static V241 extraction-script tests**

Require:

```text
MeasureHelper
Selection.Create
StitchFaces
VolumeExtractOptions
VolumeExtract.Create
NamedSelection.Create
NamedSelection.Rename
SaveAsSnapshot
```

Reject source-dimension constants, global `SelectAll`, selection by temporary face index alone, unrestricted `StitchFaces.FindAndFix`, arbitrary request code, license access, and process launch tokens.

- [ ] **Step 5: Implement deterministic reselection and optional minimal repair**

Reopen the STEP copy and remeasure terminal/interface signatures. Require them to match the measurement report within its measured repeatability. If the report lists no unjoined interfaces, skip repair. Otherwise run `StitchFaces.FixSpecific(Selection.Create(interface_edges))` only on report-backed coil interface edges, then remeasure connectivity and fail unless it becomes exactly one inner-wall component.

- [ ] **Step 6: Implement guarded Volume Extract**

Use the two reselected terminal faces as the cap selection and the measured inner-wall face as the seed source:

```python
options = VolumeExtractOptions()
options.SeedPoint = inner_wall_face.Shape.ProjectPoint(seed_probe_point)
result = VolumeExtract.Create(
    Selection.Create(terminal_faces),
    Selection.Create(coil_scope),
    options,
)
created = list(result.CreatedVolumes)
```

The seed probe point must be constructed from the measured terminal center, terminal normal, and measured inner radius; no absolute coordinates or screenshot values. Require exactly one created volume. If the documented overload behaves differently on V241, record the exact exception and change only this fixed call after adding a regression test and retaining the failed run root.

- [ ] **Step 7: Name and isolate the result**

Delete or hide all non-fluid objects in the output document only after the created volume is identified. Reselect its two terminal faces using measured signatures. Create and rename named selections with `NamedSelection.Create` and `NamedSelection.Rename` for `inlet`, `outlet`, `wall`, and `fluid`. Validate membership is disjoint and complete before saving.

- [ ] **Step 8: Run focused tests and static verification**

Do not run the real case until Task 4's topology checkpoint passes. Do not commit.

---

### Task 6: Add independent SCDOC reload verification

**Files:**
- Create: `src/fluent_automation/cases/batterie_heat_exchanger/geometry/reload.py`
- Create: `src/fluent_automation/cases/batterie_heat_exchanger/geometry/spaceclaim_scripts/reload_internal_volume.py`
- Create: `tests/cases/batterie_heat_exchanger/test_reload.py`
- Modify: `src/fluent_automation/cases/batterie_heat_exchanger/registration.py`

**Interfaces:**
- Registers: `batterie_heat_exchanger.reload_internal_volume`
- Inputs: `extracted_geometry`, `extraction_manifest`
- Produces: `artifacts/reload_report.json`, views, and acceptance

- [ ] **Step 1: Write failing host and registration tests**

Require `.scdoc`, a JSON manifest, no parameters, copied inputs, and `evaluate_reload_report` acceptance.

- [ ] **Step 2: Implement fixed reload script**

Open only the copied SCDOC. Independently measure body count, connected components, volume, bounding box, face count, terminal dimensions, and named-selection members. Do not trust or recreate missing names from the manifest.

- [ ] **Step 3: Implement host comparison and failure reporting**

Use the extraction report's dimensionally correct length and volume repeatability values for float comparisons. Any missing group, membership drift, extra body, changed volume, changed bounds, or third terminal fails acceptance.

- [ ] **Step 4: Run focused tests, Ruff, and registration/catalog tests**

Do not commit.

---

### Task 7: Update documentation and architecture guards

**Files:**
- Modify: `src/fluent_automation/local_ansys/spaceclaim/README.md`
- Modify: `src/fluent_automation/local_ansys/spaceclaim/scripts/README.md`
- Modify: `src/fluent_automation/cases/batterie_heat_exchanger/README.md`
- Modify: `src/fluent_automation/cases/batterie_heat_exchanger/geometry/README.md`
- Modify: `src/fluent_automation/cases/batterie_heat_exchanger/geometry/spaceclaim_scripts/README.md`
- Modify: `docs/guides/spaceclaim-geometry-audit.md`
- Modify: `docs/guides/ansys-trusted-job-runner.md`
- Modify: `tests/architecture/test_local_ansys_boundaries.py`
- Modify: `tests/architecture/test_single_launch_entry.py`

- [ ] **Step 1: Add architecture assertions before production relaxations**

Require case scripts to have no subprocesses, executable paths, license tokens, arbitrary script evaluation, or source-file writes. Keep `local_ansys.spaceclaim.launcher` as the only `SpaceClaim.exe` process caller.

- [ ] **Step 2: Document the exact four-workflow sequence**

Document Doctor → measure → extract → reload, the input/output contract, the measurement provenance requirement, topology checkpoint, append-only reruns, and hard stop rules. Do not document screenshot-derived dimensions as configuration.

- [ ] **Step 3: Update the catalog tuple and documented-entry tests**

The exact new names are:

```text
doctor.spaceclaim.geometry_ops
batterie_heat_exchanger.geometry_measure
batterie_heat_exchanger.extract_internal_volume
batterie_heat_exchanger.reload_internal_volume
```

- [ ] **Step 4: Run documentation/architecture tests and `git diff --check`**

Do not commit.

---

### Task 8: Run the complete static verification gate

- [ ] **Step 1: Run all tests**

```powershell
.venv\Scripts\python.exe -m pytest -q
```

Expected: zero failures.

- [ ] **Step 2: Run Ruff**

```powershell
.venv\Scripts\python.exe -m ruff check .
```

Expected: `All checks passed!`.

- [ ] **Step 3: Check boundaries and accidental machine paths**

```powershell
git diff --check
rg -n "C:\\Users\\|D:\\" docs src tests .env.example AGENTS.md
rg -n "subprocess|os\.system|Start-Process|Invoke-Expression|shell=True" src scripts
rg -n "20\.0|22\.0|0\.01" src/fluent_automation/cases/batterie_heat_exchanger
```

Review intentional launcher and test assertions; require no source-dimension constants in case production code.

- [ ] **Step 4: Inspect `git status --short`**

Ensure only planned code, tests, and docs are modified. Do not commit.

---

### Task 9: Run the real extraction and independent reload

- [ ] **Step 1: Create a new extraction job only after Task 4 acceptance**

Use the original STEP and the successful measurement report as inputs. Execute through the unique Runner.

- [ ] **Step 2: Inspect extraction evidence before reload**

Require one positive-volume fluid body, one connected component, two measured terminals, complete named selections, no non-fluid bodies, source hash unchanged, non-empty views/SCDOC, and no remaining owned PID.

- [ ] **Step 3: Create a separate reload job**

Use the extracted SCDOC and extraction manifest as inputs. Execute through the unique Runner in a new result root.

- [ ] **Step 4: Require independent reload acceptance**

Require body/connected-component/face counts, volume, bounds, terminal measurements, and named-selection membership to match within SpaceClaim-measured repeatability. Require no remaining owned PID.

- [ ] **Step 5: Visually inspect the extracted fluid views**

Confirm the fluid body follows every axial pass and end bend, terminates only at the two external pipe ends, and contains no fins, support, pipe material, or external air.

- [ ] **Step 6: Write a durable validation conclusion**

Record exact SpaceClaim measurements, topology classification, whether repair was needed, the V241 calls that succeeded, extraction/reload acceptance, source hash, and retained failed attempts. Do not claim Fluent readiness unless reload passes.

---

## Completion Gate

This plan is complete only when:

- the full pytest suite and Ruff pass;
- the generic V241 geometry-operations Doctor passes through the unique Runner;
- SpaceClaim directly measures the real coil dimensions and wall thickness from geometry;
- topology evidence proves one complete coil and exactly two external terminals;
- any repair is limited to report-backed coil interfaces and is remeasured afterward;
- one internal fluid body is created and fully named;
- a separate SpaceClaim job reloads the SCDOC and reproduces geometry/name measurements;
- source STEP SHA-256 is unchanged;
- all task-owned processes exit and pre-existing user processes remain untouched;
- no screenshot-derived dimensions, arbitrary tolerances, second launcher, license mutation, Fluent mesh, or solve path is introduced;
- no commit is created.
