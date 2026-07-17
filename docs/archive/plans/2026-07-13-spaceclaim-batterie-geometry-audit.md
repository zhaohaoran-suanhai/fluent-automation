# SpaceClaim Batterie Geometry Audit Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `executing-plans` to implement this plan task-by-task in the current user-approved working tree. Do not create a worktree, dispatch subagents, or create commits.

**Goal:** Extend the trusted local Ansys platform with a controlled SpaceClaim 2024 R1 batch adapter, prove it with a Doctor workflow, and produce a reviewable geometry-audit package for the Batterie heat-exchanger STEP source.

**Architecture:** Keep `scripts/windows/run-ansys-job.ps1` as the only host entry. Add application-neutral SpaceClaim configuration and process launch code under `fluent_automation.local_ansys.spaceclaim`, while all tube/opening audit semantics live under `fluent_automation.cases.batterie_heat_exchanger`. Stop after audit evidence and human truth review; internal-volume extraction receives a separate plan after the geometry contract can be written from evidence.

**Tech Stack:** Python 3.11, SpaceClaim 2024 R1 Script API V241/IronPython, PowerShell, pytest, ruff, psutil.

## Global Constraints

- Execute real Ansys work only through `scripts/windows/run-ansys-job.ps1 -Job <job-json>`.
- Do not alter license files, license services, Licensing Settings, or the current license-source selection.
- Do not add a second PowerShell/CMD launcher or allow a job to select an arbitrary executable or Python script.
- Keep the source STEP read-only; copy it into a new append-only run root before SpaceClaim opens it.
- Put all real outputs under `examples/results/`; put job JSON under `examples/results/jobs/`.
- Preserve all user Ansys processes that existed before the job.
- Keep the dependency direction `local_ansys <- cases <- workflow_catalog <- cli`.
- Do not commit, push, reset, delete prior result evidence, or modify unrelated working-tree changes.
- A successful audit means evidence is complete; it does not mean the fluid domain has already been identified.

---

## File Map

### Platform files

- Modify `src/fluent_automation/local_ansys/job_schema.py`: permit the explicit `spaceclaim/batch` application-mode pair while retaining the seven-field schema.
- Create `src/fluent_automation/local_ansys/spaceclaim/config.py`: read and validate `SPACECLAIM_EXE` and `SPACECLAIM_SCRIPT_API`.
- Create `src/fluent_automation/local_ansys/spaceclaim/reports.py`: serialize a redacted SpaceClaim launch report.
- Create `src/fluent_automation/local_ansys/spaceclaim/launcher.py`: build and run the one fixed SpaceClaim command form.
- Create `src/fluent_automation/local_ansys/spaceclaim/diagnostics.py`: implement and register `doctor.spaceclaim`.
- Create `src/fluent_automation/local_ansys/spaceclaim/scripts/doctor.py`: V241 IronPython smoke script.
- Create package `__init__.py` and README files for the new platform module and its script directory.

### Case files

- Create `src/fluent_automation/cases/batterie_heat_exchanger/geometry/audit.py`: source-copy, hash, request, result parsing, and audit acceptance.
- Create `src/fluent_automation/cases/batterie_heat_exchanger/geometry/spaceclaim_scripts/audit_geometry.py`: V241 geometry inventory and image export.
- Create `src/fluent_automation/cases/batterie_heat_exchanger/registration.py`: validate and register the audit workflow.
- Create package `__init__.py` and README files for the case, geometry module, and SpaceClaim script directory.
- Modify `src/fluent_automation/workflow_catalog.py`: compose platform and case registrations.

### Tests and documentation

- Modify `tests/local_ansys/test_job_schema.py`.
- Create `tests/local_ansys/spaceclaim/test_config.py`, `test_launcher.py`, and `test_diagnostics.py`.
- Create `tests/cases/batterie_heat_exchanger/test_audit.py` and `test_registration.py`.
- Modify `tests/architecture/test_single_launch_entry.py`, `test_local_ansys_boundaries.py`, and `tests/test_workflow_catalog.py`.
- Modify `.env.example`, `AGENTS.md`, relevant module README files, and `examples/results/README.md`.
- Create `docs/guides/spaceclaim-geometry-audit.md`.

---

### Task 1: Extend the trusted job protocol without adding arbitrary execution

**Files:**
- Modify: `src/fluent_automation/local_ansys/job_schema.py`
- Modify: `tests/local_ansys/test_job_schema.py`

**Interfaces:**
- Produces: `APPLICATION_MODES: dict[str, frozenset[str]]`
- Preserves: `AnsysJob.from_mapping(payload) -> AnsysJob`

- [ ] **Step 1: Add failing compatibility-matrix tests**

Add tests that parse `application="spaceclaim", mode="batch"`, retain all valid Fluent pairs, and reject cross-pairs such as `spaceclaim/solver` and `fluent/batch`:

```python
@pytest.mark.parametrize(
    ("application", "mode"),
    [("fluent", "solver"), ("fluent", "meshing"), ("spaceclaim", "batch")],
)
def test_accept_supported_application_mode_pairs(
    tmp_path: Path, application: str, mode: str
) -> None:
    payload = valid_payload(tmp_path)
    payload["application"] = application
    payload["mode"] = mode
    assert AnsysJob.from_mapping(payload).application == application


@pytest.mark.parametrize(
    ("application", "mode"),
    [("spaceclaim", "solver"), ("spaceclaim", "meshing"), ("fluent", "batch")],
)
def test_reject_unsupported_application_mode_pairs(
    tmp_path: Path, application: str, mode: str
) -> None:
    payload = valid_payload(tmp_path)
    payload["application"] = application
    payload["mode"] = mode
    with pytest.raises(JobValidationError, match="application/mode"):
        AnsysJob.from_mapping(payload)
```

- [ ] **Step 2: Run the focused tests and require failure**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests\local_ansys\test_job_schema.py -q
```

Expected: the new SpaceClaim acceptance test fails because `application` is currently hard-coded to `fluent`.

- [ ] **Step 3: Implement the explicit matrix**

Replace the two hard-coded checks with:

```python
APPLICATION_MODES = {
    "fluent": frozenset({"solver", "meshing"}),
    "spaceclaim": frozenset({"batch"}),
}

application = payload["application"]
mode = payload["mode"]
if not isinstance(application, str) or not isinstance(mode, str):
    raise JobValidationError("application and mode must be strings")
if mode not in APPLICATION_MODES.get(application, frozenset()):
    raise JobValidationError(
        f"unsupported application/mode pair: {application}/{mode}"
    )
```

Construct the dataclass with the validated `application` rather than the literal `"fluent"`.

- [ ] **Step 4: Run the focused tests and require success**

Expected: all job-schema tests pass and the arbitrary `command`, `exe`, `python_file`, `shell`, and `env` fields remain rejected.

- [ ] **Step 5: Check the task diff**

Run `git diff --check` and inspect only the two files above. Do not commit.

---

### Task 2: Add the generic SpaceClaim configuration and controlled launcher

**Files:**
- Create: `src/fluent_automation/local_ansys/spaceclaim/__init__.py`
- Create: `src/fluent_automation/local_ansys/spaceclaim/README.md`
- Create: `src/fluent_automation/local_ansys/spaceclaim/config.py`
- Create: `src/fluent_automation/local_ansys/spaceclaim/reports.py`
- Create: `src/fluent_automation/local_ansys/spaceclaim/launcher.py`
- Create: `tests/local_ansys/spaceclaim/__init__.py`
- Create: `tests/local_ansys/spaceclaim/test_config.py`
- Create: `tests/local_ansys/spaceclaim/test_launcher.py`
- Modify: `tests/architecture/test_single_launch_entry.py`

**Interfaces:**
- Produces: `SpaceClaimConfig.from_env(env_file: Path | None = None) -> SpaceClaimConfig`
- Produces: `build_spaceclaim_command(config, script_path, script_output) -> list[str]`
- Produces: `launch_spaceclaim_script(*, config: SpaceClaimConfig, script_path: Path, run_root: Path, script_output: Path, report_path: Path, install_roots: Sequence[Path], run_function: Callable = subprocess.run) -> SpaceClaimLaunchReport`
- Consumes: `RunnerPolicy.ansys_install_roots`

- [ ] **Step 1: Write failing configuration tests**

Test explicit `.env` precedence, the defaults `SpaceClaim.exe` and `V241`, missing executable rejection, and rejection when the executable is outside the allowed install roots:

```python
def test_from_explicit_env_file_prefers_file(tmp_path: Path, monkeypatch) -> None:
    exe = tmp_path / "v241" / "scdm" / "SpaceClaim.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    env_file = tmp_path / ".env"
    env_file.write_text(
        f"SPACECLAIM_EXE={exe}\nSPACECLAIM_SCRIPT_API=V241\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("SPACECLAIM_EXE", "ignored.exe")
    config = SpaceClaimConfig.from_env(env_file)
    assert config.executable == exe
    assert config.script_api == "V241"
```

- [ ] **Step 2: Write failing launcher tests with an injected process function**

Cover the exact argument vector, Unicode/space paths, non-zero exit, timeout, report writing, and install-root rejection. The successful fake returns `subprocess.CompletedProcess(command, 0, "out", "")`.

Require this fixed argument set:

```python
[
    str(config.executable),
    f"/RunScript={script_path}",
    f"/ScriptAPI={config.script_api}",
    f"/ScriptOutput={script_output}",
    "/Headless=True",
    "/ExitAfterScript=True",
    "/Splash=False",
    "/UseCurrentDirectory=True",
]
```

The process call must receive `cwd=run_root`, `timeout=config.timeout_seconds`, `capture_output=True`, `text=True`, `encoding="utf-8"`, `errors="replace"`, and `check=False`.

- [ ] **Step 3: Run the new tests and require import failures**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests\local_ansys\spaceclaim -q
```

Expected: collection fails because the module does not exist.

- [ ] **Step 4: Implement `SpaceClaimConfig`**

Use this public dataclass shape:

```python
@dataclass(frozen=True)
class SpaceClaimConfig:
    executable: Path = Path("SpaceClaim.exe")
    script_api: str = "V241"
    timeout_seconds: int = 600

    def __post_init__(self) -> None:
        if not re.fullmatch(r"V[0-9]+", self.script_api):
            raise ValueError("SPACECLAIM_SCRIPT_API must match V followed by digits")
        if self.timeout_seconds <= 0:
            raise ValueError("SPACECLAIM_TIMEOUT_SECONDS must be positive")

    @classmethod
    def from_env(cls, env_file: Path | None = None) -> "SpaceClaimConfig":
        explicit_env_file = env_file is not None
        selected = Path.cwd() / ".env" if env_file is None else env_file
        file_values = dotenv_values(selected) if selected.exists() else {}

        def value(name: str, default: str) -> str:
            file_value = file_values.get(name)
            if explicit_env_file and file_value is not None:
                return str(file_value)
            return os.getenv(name) or str(file_value or default)

        return cls(
            executable=Path(value("SPACECLAIM_EXE", "SpaceClaim.exe")),
            script_api=value("SPACECLAIM_SCRIPT_API", "V241"),
            timeout_seconds=int(value("SPACECLAIM_TIMEOUT_SECONDS", "600")),
        )

    def ensure_executable_allowed(self, install_roots: Sequence[Path]) -> Path:
        resolved = self.executable.resolve()
        if resolved.name.lower() != "spaceclaim.exe":
            raise FileNotFoundError(f"Not a SpaceClaim executable: {resolved}")
        if not resolved.is_file():
            raise FileNotFoundError(f"SpaceClaim executable was not found: {resolved}")
        if not any(resolved.is_relative_to(root.resolve()) for root in install_roots):
            raise PermissionError(
                f"SpaceClaim executable is outside allowed install roots: {resolved}"
            )
        return resolved
```

Validation rules are: executable exists, filename is exactly `SpaceClaim.exe` case-insensitively, resolved path is under an allowed install root, script API matches `V` followed by digits, and timeout is a positive integer. Do not read or set license variables.

- [ ] **Step 5: Implement `SpaceClaimLaunchReport`**

Include `route="spaceclaim-command-line"`, timestamp, mode, executable, script API, fixed script path, working directory, timeout, process-started flag, PID when obtainable, return code, stdout/stderr tails, script-output path, elapsed seconds, error type/message, and exit-confirmed flag. Serialize with UTF-8 JSON. Do not include environment variables or license content.

- [ ] **Step 6: Implement the launcher**

`launcher.py` is the only production Python file allowed to import `subprocess`. It must:

1. resolve and validate the executable and fixed repository script;
2. require the script to be under either `local_ansys/spaceclaim/scripts` or a registered case's `geometry/spaceclaim_scripts` directory;
3. require `cwd` and `script_output` to be inside the current run root;
4. invoke the executable with the fixed list form above, never `shell=True`;
5. write a report on success, non-zero exit, timeout, or OS error;
6. raise `JobExecutionError(JobStage.PROCESS_START, "SpaceClaim process start or timeout failure")` for start/timeout failures and `JobExecutionError(JobStage.MESH_OR_GEOMETRY, "SpaceClaim script returned a non-zero exit code")` for non-zero script execution.

- [ ] **Step 7: Narrowly update the single-entry architecture test**

Permit only `src/fluent_automation/local_ansys/spaceclaim/launcher.py` to contain `subprocess.run`; continue rejecting `subprocess.Popen`, `os.system`, and process launches everywhere else. Add a separate assertion that no file except this launcher contains the literal `SpaceClaim.exe` as a process target.

- [ ] **Step 8: Run focused and architecture tests**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests\local_ansys\spaceclaim tests\architecture\test_single_launch_entry.py -q
```

Expected: all pass. Run `git diff --check`. Do not commit.

---

### Task 3: Register and test `doctor.spaceclaim`

**Files:**
- Create: `src/fluent_automation/local_ansys/spaceclaim/scripts/README.md`
- Create: `src/fluent_automation/local_ansys/spaceclaim/scripts/doctor.py`
- Create: `src/fluent_automation/local_ansys/spaceclaim/diagnostics.py`
- Create: `tests/local_ansys/spaceclaim/test_diagnostics.py`
- Modify: `src/fluent_automation/workflow_catalog.py`
- Modify: `tests/test_workflow_catalog.py`

**Interfaces:**
- Produces: `register_spaceclaim_workflows(registry: WorkflowRegistry) -> None`
- Registers: `doctor.spaceclaim`, application `spaceclaim`, mode `batch`, no inputs, no parameters

- [ ] **Step 1: Write failing registration and handler tests**

Assert the exact workflow spec and test the handler with an injected launcher. The handler must create `spaceclaim_request.json`, `artifacts/spaceclaim-doctor.json`, `logs/spaceclaim-script.log`, and `evidence/spaceclaim-launch-report.json`; `WorkflowResult.ok` is true only when the doctor JSON contains `ok: true` and `api_version: "V241"`.

- [ ] **Step 2: Run the focused test and require failure**

Expected: import or registry assertion failure because the workflow is absent.

- [ ] **Step 3: Add the fixed IronPython Doctor script**

The script must be Python 2.7 compatible and read only the fixed request filename from the process working directory:

```python
# Python Script, API Version = V241
import json
import os
import sys
from SpaceClaim.Api.V241 import Application

request_path = os.path.join(os.getcwd(), "spaceclaim_request.json")
with open(request_path, "r") as stream:
    request = json.load(stream)

result = {
    "ok": True,
    "application_version": str(Application.Version),
    "api_version": "V241",
    "python_version": sys.version,
}
with open(request["result_path"], "w") as stream:
    json.dump(result, stream, indent=2)
```

It must not access license APIs, launch processes, or accept arbitrary code through the request.

- [ ] **Step 4: Implement the Doctor handler and registration**

The handler writes only this request object:

```json
{
  "schema_version": 1,
  "operation": "doctor",
  "result_path": "<RUN_ROOT>/artifacts/spaceclaim-doctor.json"
}
```

Then call the platform launcher with the fixed bundled script. Register the workflow directly from `workflow_catalog.py`; `local_ansys.spaceclaim` must not import the catalog.

- [ ] **Step 5: Update catalog expectations and run tests**

Add `doctor.spaceclaim` to the sorted registry tuple. Run the SpaceClaim unit tests and `tests/test_workflow_catalog.py`; require all pass.

---

### Task 4: Add the Batterie audit host workflow

**Files:**
- Create: `src/fluent_automation/cases/batterie_heat_exchanger/__init__.py`
- Create: `src/fluent_automation/cases/batterie_heat_exchanger/README.md`
- Create: `src/fluent_automation/cases/batterie_heat_exchanger/registration.py`
- Create: `src/fluent_automation/cases/batterie_heat_exchanger/geometry/__init__.py`
- Create: `src/fluent_automation/cases/batterie_heat_exchanger/geometry/README.md`
- Create: `src/fluent_automation/cases/batterie_heat_exchanger/geometry/audit.py`
- Create: `tests/cases/batterie_heat_exchanger/__init__.py`
- Create: `tests/cases/batterie_heat_exchanger/test_audit.py`
- Create: `tests/cases/batterie_heat_exchanger/test_registration.py`

**Interfaces:**
- Produces: `sha256_file(path: Path) -> str`
- Produces: `run_geometry_audit(context: WorkflowContext) -> WorkflowResult`
- Produces: `register_batterie_heat_exchanger_workflows(registry) -> None`
- Registers: `batterie_heat_exchanger.geometry_audit`, application `spaceclaim`, mode `batch`, input `source_geometry`, no parameters

- [ ] **Step 1: Write failing pure host tests**

Test:

- `.stp` and `.step` acceptance, other suffix rejection;
- source copy is byte-identical and source SHA-256 is unchanged;
- output request contains only fixed operation and absolute paths inside the run root;
- acceptance fails for missing/empty manifest, candidates, SCDOC, or PNG;
- a complete evidence set returns `ok: true`, `truth_status: "pending_review"`, and `ready_for_extraction: false`;
- the workflow never reports that the fluid domain is confirmed.

Use a fake launcher that writes deterministic JSON and four non-empty PNG byte strings; do not invoke SpaceClaim in pytest.

- [ ] **Step 2: Run tests and require import failures**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests\cases\batterie_heat_exchanger -q
```

- [ ] **Step 3: Implement source protection and request creation**

`run_geometry_audit` must:

1. resolve the already policy-validated input;
2. compute its SHA-256;
3. create `run_root/input` and copy with `shutil.copy2` to `source-copy` plus the original suffix;
4. verify the copy hash before launch;
5. write `spaceclaim_request.json` with fixed keys `schema_version`, `operation`, `source_path`, `audit_scdoc_path`, `manifest_path`, `candidates_path`, and four fixed view paths;
6. call only `local_ansys.spaceclaim.launcher.launch_spaceclaim_script` with the bundled audit script;
7. recompute the original source hash after launch;
8. parse artifacts and return an audit-only `WorkflowResult`.

- [ ] **Step 4: Implement hard audit acceptance**

Require:

```python
acceptance = {
    "ok": all(required_evidence),
    "truth_status": "pending_review",
    "ready_for_extraction": False,
    "source_unchanged": before_hash == after_hash,
    "source_sha256": before_hash,
    "manifest_body_count": manifest.get("body_count"),
    "candidate_opening_count": len(candidates.get("candidates", [])),
    "required_views_nonempty": all(view.stat().st_size > 0 for view in views),
}
```

`ok` must also require a positive body count, a declared millimetre source unit, no script error field, and exact source-hash equality. Candidate count may be zero without pretending extraction is ready, but the audit report must say so explicitly.

- [ ] **Step 5: Register the workflow and run focused tests**

The validator accepts one `source_geometry` ending in `.stp` or `.step`, rejects parameters, and relies on Runner policy for path-root enforcement. Require all case tests pass.

---

### Task 5: Implement the V241 geometry-audit script

**Files:**
- Create: `src/fluent_automation/cases/batterie_heat_exchanger/geometry/spaceclaim_scripts/README.md`
- Create: `src/fluent_automation/cases/batterie_heat_exchanger/geometry/spaceclaim_scripts/audit_geometry.py`
- Modify: `tests/cases/batterie_heat_exchanger/test_audit.py`

**Interfaces:**
- Consumes: fixed `spaceclaim_request.json` written by Task 4
- Produces: `audit.scdoc`, `geometry_manifest.json`, `candidate_openings.json`, and four PNG views

- [ ] **Step 1: Add static contract tests for the IronPython script**

Assert the file:

- starts with `# Python Script, API Version = V241`;
- reads `spaceclaim_request.json` from `os.getcwd()`;
- calls `Document.Open`, `SaveAsSnapshot`, `Window.ActiveWindow`, `ZoomExtents`, and `Window.Export`;
- contains no `subprocess`, `os.system`, `exec(`, `eval(`, license APIs, or source-file write operation;
- uses only request keys declared in Task 4.

- [ ] **Step 2: Write the V241 audit script**

Use direct V241 API objects:

```python
from SpaceClaim.Api.V241 import (
    Application,
    Document,
    IComponent,
    IDesignBody,
    Matrix,
    Window,
    WindowExportFormat,
)
from SpaceClaim.Api.V241.Scripting.Helpers import ViewHelper
```

Open the copied STEP with `Document.Open(request["source_path"], None)`, save an SCDOC snapshot, and enumerate root plus descendant bodies/components without changing topology. For each body record name, parent name, face/edge counts, `Shape.Volume`, `Shape.SurfaceArea`, manifold flag, and the tight identity-matrix bounding box.

For every face record its geometry runtime type and area. Add a candidate opening only when the face geometry type is `Plane`, the face has one edge, and that edge's geometry type is `Circle`. Record candidate ID, body name, area, equivalent diameter, bounding-box centre, plane normal, circular-edge radius, and edge length. These are candidates, never automatic inlet/outlet assignments.

Use this fixed view loop:

```python
views = (
    (ViewHelper.ViewProjection.Trimetric, request["view_trimetric_path"]),
    (ViewHelper.ViewProjection.Front, request["view_front_path"]),
    (ViewHelper.ViewProjection.Right, request["view_right_path"]),
    (ViewHelper.ViewProjection.Top, request["view_top_path"]),
)
window = Window.ActiveWindow
for projection, output_path in views:
    ViewHelper.SetProjection(projection, True, False)
    window.ZoomExtents()
    window.RefreshRendering()
    window.Export(WindowExportFormat.Png, output_path)
```

Write a top-level manifest containing application/API versions, `source_unit: "mm"`, body/component/face/edge totals, surface-type counts, source path, and any caught import/render warnings. On exception, write an error manifest before re-raising so the Runner retains evidence.

- [ ] **Step 3: Run static audit tests**

Expected: all case tests pass without real SpaceClaim.

- [ ] **Step 4: Register the case in the catalog**

Modify `workflow_catalog.py` to call `register_batterie_heat_exchanger_workflows(registry)` and update the exact sorted tuple in `tests/test_workflow_catalog.py`.

---

### Task 6: Enforce boundaries and document the new route

**Files:**
- Modify: `tests/architecture/test_local_ansys_boundaries.py`
- Modify: `tests/architecture/test_single_launch_entry.py`
- Modify: `.env.example`
- Modify: `AGENTS.md`
- Modify: `src/fluent_automation/local_ansys/README.md`
- Modify: `src/fluent_automation/cases/README.md`
- Modify: `examples/results/README.md`
- Create: `docs/guides/spaceclaim-geometry-audit.md`

**Interfaces:**
- Documents: one Runner command, two new workflow names, result layout, and the manual truth gate

- [ ] **Step 1: Add architecture assertions**

Require:

- no `local_ansys` import of `cases` or `workflow_catalog`;
- no case file imports `subprocess` or contains `SpaceClaim.exe`;
- only `local_ansys/spaceclaim/launcher.py` invokes a SpaceClaim process;
- every new package directory containing `__init__.py` has a README;
- the fixed PowerShell runner remains the only Windows Ansys entry;
- no production code reads or writes known license configuration filenames.

- [ ] **Step 2: Add generic local configuration documentation**

Append to `.env.example`:

```dotenv
SPACECLAIM_EXE=SpaceClaim.exe
SPACECLAIM_SCRIPT_API=V241
SPACECLAIM_TIMEOUT_SECONDS=600
```

Document that a real machine should set the installed absolute executable path locally in ignored `.env`; never document a license override as a SpaceClaim prerequisite.

- [ ] **Step 3: Write the operating guide**

`docs/guides/spaceclaim-geometry-audit.md` must explain:

1. why the target is tube-internal volume, not external air;
2. how to configure `SPACECLAIM_EXE` without altering licensing;
3. how to create and run `doctor.spaceclaim` and `batterie_heat_exchanger.geometry_audit` job JSON;
4. where each artifact is written;
5. how to inspect four views, body statistics, and candidate circular faces;
6. that `truth_status=pending_review` is expected;
7. the exact criteria needed before writing the extraction contract;
8. that failed run roots are retained and a rerun uses a new ID.

- [ ] **Step 4: Run documentation and architecture checks**

Run architecture tests, search for stale “Fluent-only Runner” statements, and run `git diff --check`. Do not commit.

---

### Task 7: Run the complete static verification gate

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

- [ ] **Step 3: Check formatting, absolute paths, and forbidden routes**

Run:

```powershell
git diff --check
rg -n "C:\\Users\\|D:\\" docs src tests .env.example AGENTS.md
rg -n "Start-Process|Invoke-Expression|os\.system|shell=True" src scripts
```

Expected: no new committed-document absolute machine paths and no second execution route. Any intentional forbidden-token assertion in tests must be reviewed rather than blindly removed.

- [ ] **Step 4: Inspect status**

Use `git status --short` and ensure only planned source, tests, and documentation are modified. Do not commit.

---

### Task 8: Prove the real SpaceClaim Doctor through the trusted Runner

**Files:**
- Modify locally ignored: `.env`
- Create ignored: `examples/results/jobs/<timestamp>_doctor_spaceclaim.json`
- Create ignored: `examples/results/trusted_jobs/<timestamp>_doctor_spaceclaim/`

- [ ] **Step 1: Configure the installed executable locally**

Set only these non-license keys in ignored `.env`:

```dotenv
SPACECLAIM_EXE=<ANSYS_INSTALL_ROOT>/v241/scdm/SpaceClaim.exe
SPACECLAIM_SCRIPT_API=V241
SPACECLAIM_TIMEOUT_SECONDS=600
```

Preserve all existing Fluent settings and do not modify license keys.

- [ ] **Step 2: Create a new Doctor job**

```json
{
  "schema_version": 1,
  "application": "spaceclaim",
  "mode": "batch",
  "workflow": "doctor.spaceclaim",
  "inputs": {},
  "output_root": "<REPO_ROOT>/examples/results/trusted_jobs/<timestamp>_doctor_spaceclaim",
  "parameters": {}
}
```

- [ ] **Step 3: Run only through the fixed entry**

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\windows\run-ansys-job.ps1 -Job <JOB_JSON>
```

Expected: exit code 0, `acceptance.ok=true`, API `V241`, launch return code 0, and `process_audit.json` with no remaining owned PID. If it fails, retain the run root and diagnose from reports without changing license configuration.

- [ ] **Step 4: Confirm user-process preservation**

Compare the process audit's before/after records and confirm any pre-existing Ansys GUI PID remains untouched.

---

### Task 9: Produce and review the real Batterie geometry audit

**Files:**
- Read-only input: `<INPUT_ROOT>/batterie-chaude-froide-circulaire-1 1 STP/Batterie circ Ø400 200ht.stp`
- Create ignored: `examples/results/jobs/<timestamp>_batterie_geometry_audit.json`
- Create ignored: `examples/results/batterie_heat_exchanger/geometry_audit/<timestamp>/`

- [ ] **Step 1: Record the source hash and create the audit job**

```json
{
  "schema_version": 1,
  "application": "spaceclaim",
  "mode": "batch",
  "workflow": "batterie_heat_exchanger.geometry_audit",
  "inputs": {
    "source_geometry": "<INPUT_ROOT>/batterie-chaude-froide-circulaire-1 1 STP/Batterie circ Ø400 200ht.stp"
  },
  "output_root": "<REPO_ROOT>/examples/results/batterie_heat_exchanger/geometry_audit/<timestamp>",
  "parameters": {}
}
```

- [ ] **Step 2: Execute through the fixed Runner**

Expected: a new append-only run root. If the V241 API exposes a minor signature difference, adjust only the fixed audit script, extend the static/fake tests, and rerun into a new run root; never overwrite the failed evidence.

- [ ] **Step 3: Verify mechanical acceptance**

Require source hash unchanged, source copy hash equal, positive body count, millimetre units, non-empty manifest/candidate JSON/SCDOC/views, no remaining owned PID, and `truth_status=pending_review` with `ready_for_extraction=false`.

- [ ] **Step 4: Visually review the four exported views**

Inspect original assembly, candidate circular ends, tube continuity, and whether the audit has identified the correct physical object family. Do not infer the fluid domain solely from candidate count.

- [ ] **Step 5: Write the audit conclusion without implementing extraction**

Report:

- actual SpaceClaim body/component/face counts and bounding box;
- candidate opening count and geometric characteristics;
- whether the two visible ends appear to belong to one continuous tube;
- any ambiguity, broken topology, or import warning;
- the recommended extraction mechanism supported by evidence;
- exact geometric predicates to place in the next geometry contract.

Stop here for user confirmation. Do not implement `extract_internal_volume`, Fluent Meshing, or solver setup in this plan.

---

## Completion Gate

This plan is complete only when:

- the full Python test suite and Ruff pass;
- `doctor.spaceclaim` succeeds through the existing trusted Runner;
- the real STEP source remains byte-identical;
- the audit workflow creates a reloadable SCDOC, structured manifest, candidate report, and four non-empty views;
- process audit shows no task-owned residue and no pre-existing user process was terminated;
- the audit explicitly remains pending human truth confirmation;
- no second launcher, arbitrary script interface, license mutation, extraction guess, mesh, or solve route has been introduced;
- no commit has been created.
