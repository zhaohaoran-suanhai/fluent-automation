# SpaceClaim Advanced Preprocess Foundation Implementation Plan

> **Status (2026-07-13):** Implemented and verified once on the host through the trusted Runner.
> The checklist below records the original execution sequence; current usage and extension rules live in
> `src/fluent_automation/local_ansys/spaceclaim/README.md` and
> `docs/guides/spaceclaim-geometry-audit.md`.

> **For agentic workers:** REQUIRED SUB-SKILL: Use `executing-plans` to implement this plan task-by-task. This repository must use inline execution in the current working tree; do not create a worktree or dispatch subagents.

**Goal:** Add and prove a case-independent `doctor.spaceclaim.preprocess` workflow for hollow-tube construction, native repair probing, capping, internal-volume extraction, naming, save, and independent reload in SpaceClaim 2024 R1.

**Architecture:** Extend only `fluent_automation.local_ansys.spaceclaim`. A fixed IronPython 2.7/V241 script creates an isolated hollow-tube fixture and records every high-level capability independently. The existing trusted Runner owns invocation, acceptance, artifacts, and process audit; no case module may launch or configure SpaceClaim.

**Tech Stack:** Python 3.11 host runner, pytest, Ruff, PowerShell trusted entry, SpaceClaim 2024 R1 V241 IronPython 2.7 API.

## Global Constraints

- Do not modify Ansys licensing configuration, services, environment, or license source.
- Real Ansys execution must use only `scripts/windows/run-ansys-job.ps1 -Job <json>`.
- Run in the current branch and working tree; do not create a worktree or use subagents.
- Do not commit unless the user explicitly authorizes a commit.
- Do not modify or run `fluent_automation.cases.batterie_heat_exchanger` in this phase.
- The workflow accepts no inputs and no parameters.
- Results are append-only under `examples/results`; every real retry gets a unique run root.
- The fixed SpaceClaim script must remain compatible with IronPython 2.7.

---

### Task 1: Capture the V241 recorder contract

**Files:**
- Create ignored evidence: `examples/results/spaceclaim_preprocess_recorder/<UNIQUE_ID>/recorded-commands.py`
- Create ignored evidence: `examples/results/spaceclaim_preprocess_recorder/<UNIQUE_ID>/recorder-notes.md`
- Read: installed `API_Scripting_Class_Library.chm`

**Interfaces:**
- Consumes: SpaceClaim 2024 R1 Script Editor/Recorder and the installed V241 API help.
- Produces: exact V241 command shapes for `CylinderBody.Create`, `Fill.Execute`, `StitchFaces.FindProblemAreas`, `VolumeExtract.Create`, result accessors, and named selections.

- [ ] **Step 1: Open an isolated blank SpaceClaim document and start the Script Recorder**

Use the installed SpaceClaim 2024 R1 GUI only for command discovery. Do not open an engineering STEP. Confirm the recorder header is:

```python
# Python Script, API Version = V241
```

- [ ] **Step 2: Record the hollow-tube operation**

Create one 50 mm long coaxial tube with outer diameter 22 mm and inner diameter 20 mm. Record the generated `CylinderBody.Create` calls and the `ExtrudeType.Add`/`ExtrudeType.Cut` arguments.

- [ ] **Step 3: Record high-level operations on disposable copies**

Record these operations without trying to combine them into production code:

```text
StitchFaces.FindProblemAreas
Fill.Execute for both open circular boundaries
Volume Extract for the internal cylindrical cavity
Named selection creation/rename
Save As SCDOC
```

If Fill changes the object needed by Volume Extract, undo or recreate the tube before recording Volume Extract. The recording must preserve each command's correct selection semantics.

- [ ] **Step 4: Save recorder evidence and compare it to installed API help**

The notes must list:

```text
primary selection type
secondary selection type
options type and assigned properties
result object type
created-object property names
whether Fill and Volume Extract share one fixture state
```

Reject any recorder command that uses engineering-object indices or a case file.

- [ ] **Step 5: Review checkpoint**

Do not modify production code until the recorder output and official V241 signatures agree.

---

### Task 2: Define the workflow and strict acceptance contract

**Files:**
- Modify: `tests/local_ansys/spaceclaim/test_diagnostics.py`
- Modify: `src/fluent_automation/local_ansys/spaceclaim/diagnostics.py`
- Modify: `tests/local_ansys/test_registry.py`
- Modify: `tests/test_workflow_catalog.py`

**Interfaces:**
- Consumes: existing `WorkflowContext`, `WorkflowResult`, `WorkflowSpec`, `SpaceClaimLaunchReport`.
- Produces: `PREPROCESS_DOCTOR_SCRIPT`, `PREPROCESS_CHECKS`, `run_spaceclaim_preprocess_doctor(context, launch_function=...)`, and registered workflow `doctor.spaceclaim.preprocess`.

- [ ] **Step 1: Write failing registration and acceptance tests**

Add an exact check set:

```python
expected_checks = {
    "create_hollow_tube": True,
    "measure_hollow_tube": True,
    "stitch_problem_probe": True,
    "fill_caps": True,
    "volume_extract": True,
    "name_boundaries": True,
    "save_snapshot": True,
    "reload_snapshot": True,
}
```

Assert the workflow has `application="spaceclaim"`, `mode="batch"`, no inputs, and no parameters. Assert acceptance requires exactly all eight checks, API `V241`, a nonempty SCDOC, and `result["ok"] is True`.

- [ ] **Step 2: Run tests and verify RED**

Run:

```powershell
& .\.venv\Scripts\python.exe -m pytest `
  tests\local_ansys\spaceclaim\test_diagnostics.py `
  tests\local_ansys\test_registry.py `
  tests\test_workflow_catalog.py -q
```

Expected: failures because `doctor.spaceclaim.preprocess` and its handler do not exist.

- [ ] **Step 3: Implement the host-side workflow handler**

Add:

```python
PREPROCESS_DOCTOR_SCRIPT = (
    Path(__file__).resolve().parent / "scripts" / "preprocess_doctor.py"
)
PREPROCESS_CHECKS = frozenset(
    {
        "create_hollow_tube",
        "measure_hollow_tube",
        "stitch_problem_probe",
        "fill_caps",
        "volume_extract",
        "name_boundaries",
        "save_snapshot",
        "reload_snapshot",
    }
)
```

`run_spaceclaim_preprocess_doctor` writes only this fixed request:

```json
{
  "schema_version": 1,
  "operation": "preprocess_doctor",
  "result_path": "<RUN_ROOT>/artifacts/spaceclaim-preprocess-doctor.json",
  "scdoc_path": "<RUN_ROOT>/artifacts/spaceclaim-preprocess-doctor.scdoc"
}
```

Acceptance must reject missing/extra checks, any false value, wrong API version, false report `ok`, or an empty SCDOC.

- [ ] **Step 4: Register the workflow and update catalog tuples**

Register:

```python
WorkflowSpec(
    name="doctor.spaceclaim.preprocess",
    application="spaceclaim",
    mode="batch",
    input_fields=frozenset(),
    parameter_fields=frozenset(),
    handler=run_spaceclaim_preprocess_doctor,
)
```

- [ ] **Step 5: Run focused tests and verify GREEN**

Run the command from Step 2. Expected: all selected tests pass.

- [ ] **Step 6: Review checkpoint**

Inspect `git diff`; do not commit.

---

### Task 3: Implement the fixed V241 preprocess Doctor with TDD guards

**Files:**
- Create: `src/fluent_automation/local_ansys/spaceclaim/scripts/preprocess_doctor.py`
- Modify: `tests/local_ansys/spaceclaim/test_diagnostics.py`

**Interfaces:**
- Consumes: the exact recorder output from Task 1 and request JSON from Task 2.
- Produces: ASCII-safe `spaceclaim-preprocess-doctor.json` and `spaceclaim-preprocess-doctor.scdoc`.

- [ ] **Step 1: Write the failing static contract test**

Assert the fixed script:

```python
assert source.startswith("# Python Script, API Version = V241")
for required in (
    "CylinderBody.Create",
    "ExtrudeType.Add",
    "ExtrudeType.Cut",
    "MeasureHelper.CircleDiameter",
    "MeasureHelper.CylinderDiameter",
    "StitchFaces",
    "FindProblemAreas",
    "Fill.Execute",
    "VolumeExtract.Create",
    "CreatedVolumes",
    "NamedSelection.Create",
    "SaveAsSnapshot",
    "Document.Open",
):
    assert required in source
```

Forbid `Batterie`, `.stp`, `subprocess`, `os.system`, `exec(`, `eval(`, license variables, f-strings, Python 3 collection unpacking, and top-level `raise` after report generation.

- [ ] **Step 2: Run the static test and verify RED**

Run:

```powershell
& .\.venv\Scripts\python.exe -m pytest `
  tests\local_ansys\spaceclaim\test_diagnostics.py `
  -k preprocess -q
```

Expected: failure because `preprocess_doctor.py` does not exist.

- [ ] **Step 3: Implement independent check recording**

Use this report skeleton:

```python
report = {
    "ok": False,
    "operation": "preprocess_doctor",
    "api_version": "V241",
    "checks": {},
    "errors": {},
    "measurements": {},
    "topology": {},
    "command_results": {},
}

def run_check(name, operation):
    try:
        passed = operation() is True
        report["checks"][name] = passed
        if not passed:
            report["errors"][name] = {
                "type": "AcceptanceError",
                "message": "capability returned evidence outside its gate",
            }
    except Exception as error:
        report["checks"][name] = False
        report["errors"][name] = {
            "type": type(error).__name__,
            "message": repr(error),
        }
```

Every named check must be called exactly once. Dependency failures return false with evidence instead of aborting the script.

- [ ] **Step 4: Implement and verify the hollow-tube fixture**

Use the recorder-confirmed point order. Store and gate:

```text
body_count=1
cylindrical_face_count=2
planar_annular_face_count=2
circular_edge_count=4
outer_diameter_mm=22
inner_diameter_mm=20
length_mm=50
```

Compare `MeasureHelper` results with topology geometry radii. Use absolute tolerance `1e-7 mm`.

- [ ] **Step 5: Implement native high-level operations exactly as recorded**

Keep Fill and Volume Extract in separate fixture states if required by Task 1 evidence. Record:

```text
stitch_problem_count
fill_created_body_count
fill_created_face_count
volume_extract_created_volume_count
extracted_volume_internal
```

The volume gate requires exactly one created volume and positive volume. Do not infer success from command return code alone.

- [ ] **Step 6: Implement naming, snapshot, and reload checks**

Create ASCII names:

```text
doctor_fluid
doctor_inlet
doctor_outlet
doctor_wall
```

After `Document.Open`, verify all four names, body counts, and extracted volume repeatability.

- [ ] **Step 7: Run focused tests and Ruff**

Run:

```powershell
& .\.venv\Scripts\python.exe -m pytest `
  tests\local_ansys\spaceclaim\test_diagnostics.py -q
& .\.venv\Scripts\python.exe -m ruff check `
  src\fluent_automation\local_ansys\spaceclaim `
  tests\local_ansys\spaceclaim
```

Expected: all focused tests and Ruff pass.

- [ ] **Step 8: Review checkpoint**

Confirm the script contains no engineering-case term and no second launch path. Do not commit.

---

### Task 4: Run the real preprocess Doctor and debug by evidence

**Files:**
- Create ignored job: `examples/results/jobs/<UNIQUE_ID>_doctor_spaceclaim_preprocess.json`
- Create ignored result: `examples/results/trusted_jobs/<UNIQUE_ID>_doctor_spaceclaim_preprocess/`

**Interfaces:**
- Consumes: registered `doctor.spaceclaim.preprocess` and trusted Runner.
- Produces: real SpaceClaim report, SCDOC, acceptance, launch report, and process audit.

- [ ] **Step 1: Create a unique job**

```json
{
  "schema_version": 1,
  "application": "spaceclaim",
  "mode": "batch",
  "workflow": "doctor.spaceclaim.preprocess",
  "inputs": {},
  "output_root": "<REPO_ROOT>/examples/results/trusted_jobs/<UNIQUE_ID>_doctor_spaceclaim_preprocess",
  "parameters": {}
}
```

Replace the two path placeholders with the actual repository root and timestamp when creating the ignored runtime job; do not place an absolute user path in tracked files.

- [ ] **Step 2: Execute only through the trusted Runner**

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File `
  .\scripts\windows\run-ansys-job.ps1 `
  -Job .\examples\results\jobs\<UNIQUE_ID>_doctor_spaceclaim_preprocess.json
```

- [ ] **Step 3: Read evidence before changing code**

Require:

```text
acceptance.ok=true
checks_passed=8
checks_total=8
report.errors={}
SCDOC length > 0
launch return_code=0
process_audit.ownership.remaining_pids=[]
```

If a capability fails, retain the run root, add a failing regression test for the exact API misuse, then make the smallest fix. Every retry uses a new timestamp.

- [ ] **Step 4: Independently reload the report and compare numerical gates**

Confirm 22 mm outer diameter, 20 mm inner diameter, 50 mm length, one positive extracted volume, and four names after reload.

- [ ] **Step 5: Review checkpoint**

Do not move to a case workflow even when this Doctor passes. First complete Task 5 documentation and repository verification.

---

### Task 5: Document the stable foundation and run full verification

**Files:**
- Modify: `src/fluent_automation/local_ansys/spaceclaim/README.md`
- Modify: `docs/guides/spaceclaim-geometry-audit.md`
- Modify: `README.md`
- Modify: `examples/results/README.md`

**Interfaces:**
- Consumes: verified behavior and artifacts from Task 4.
- Produces: durable usage instructions for future users and agents.

- [ ] **Step 1: Document the three-level gate**

Document this order:

```text
doctor.spaceclaim
doctor.spaceclaim.geometry_ops
doctor.spaceclaim.preprocess
case workflow
```

State explicitly that process launch success is not geometry capability success, and geometry-ops success is not preprocess success.

- [ ] **Step 2: Document the job and evidence contract**

Include a placeholder-based job example, the unique Runner command, eight checks, artifact names, and process-audit gate. Do not include machine-specific absolute paths.

- [ ] **Step 3: Update the workflow table and results retention guidance**

Mark successful preprocess Doctor output as valuable foundation evidence. Failed diagnostic runs remain ignored runtime evidence and are not promoted as canonical examples.

- [ ] **Step 4: Run full verification**

```powershell
& .\.venv\Scripts\python.exe -m pytest -q
& .\.venv\Scripts\python.exe -m ruff check .
git diff --check
git status --short
```

Expected: all tests pass, Ruff reports no errors, `git diff --check` reports no whitespace errors, and status contains only intentional uncommitted work plus ignored runtime evidence.

- [ ] **Step 5: Final requirements audit**

Verify line by line:

```text
no case import in local_ansys SpaceClaim module
no case file used by preprocess Doctor
no license changes
no new launcher
no external script path in job
eight strict checks
independent reload
zero remaining owned processes
no commit created
```
