# Batterie Approved Pipeline Closure Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 为已批准的 Batterie CAD 建立可恢复的分阶段 Agent 流水线，并用全新 Fluent Solver 会话完成最终 case/data 重载审计。

**Architecture:** 通用批准清单校验位于 `local_ansys`，Batterie 工程语义、阶段控制器和重载审计位于案例包。控制器只验证证据并生成下一 registered job；所有 SpaceClaim、Meshing 和 Solver 进程仍由唯一 PowerShell Runner 启动。

**Tech Stack:** Python 3.11、PyFluent 0.37、Fluent/SpaceClaim 2024 R1、pytest、Ruff、PowerShell Runner。

## Global Constraints

- 实施依据为 `docs/designs/2026-07-16-batterie-approved-pipeline-closure-design.md`。
- 当前批准源 SHA-256 固定为 `3185fd0720b4d0e6441530a89ee9e838a2c44b8485480fc9becf928e3997e163`。
- 只允许 `scripts/windows/run-ansys-job.ps1 -Job <job-json>` 启动真实 Ansys。
- 不新增跨应用 Runner、第二套 PowerShell 启动器或任意脚本执行字段。
- 不删除、覆盖或改名既有 append-only 运行目录。
- 不恢复 enclosure、12 条独立流路或删除 cap 后 Volume Extract 路线。
- 本轮不创建 commit；每个任务以定向测试、Ruff 和状态检查作为检查点。

---

### Task 1: 通用受信几何批准契约

**Files:**
- Create: `src/fluent_automation/local_ansys/approval.py`
- Create: `tests/local_ansys/test_approval.py`
- Create: `src/fluent_automation/cases/batterie_heat_exchanger/approved_geometry.json`
- Modify: `pyproject.toml`

**Interfaces:**
- Produces: `GeometryApproval`
- Produces: `load_geometry_approval(path: Path) -> GeometryApproval`
- Produces: `validate_geometry_approval(path: Path, source: Path, *, case_id: str, contract_version: int, approved_route: str) -> GeometryApproval`

- [x] **Step 1: Write failing approval tests**

Tests must create temporary manifests and assert:

```python
approval = validate_geometry_approval(
    manifest,
    source,
    case_id="batterie_heat_exchanger",
    contract_version=1,
    approved_route="centerline-sweep-d20-v1",
)
assert approval.source_sha256 == sha256_file(source)
assert approval.approval_status == "approved"
```

Separate tests must reject `pending_review`, a changed source byte, wrong case ID, wrong contract version, wrong route, an unknown field and missing `approved_evidence`.

- [x] **Step 2: Run tests and verify RED**

Run: `& .\.venv\Scripts\python.exe -m pytest tests/local_ansys/test_approval.py -q`

Expected: import failure because `approval.py` does not exist.

- [x] **Step 3: Implement the strict manifest parser**

Use a frozen dataclass and exact field set. `validate_geometry_approval` must calculate the actual file hash; it must not trust a caller-provided hash. Error messages must identify `approval_status`, `source_sha256`, `case_id`, `workflow_contract_version` or `approved_route` as appropriate.

The tracked Batterie manifest contains:

```json
{
  "schema_version": 1,
  "case_id": "batterie_heat_exchanger",
  "approval_status": "approved",
  "source_sha256": "3185fd0720b4d0e6441530a89ee9e838a2c44b8485480fc9becf928e3997e163",
  "workflow_contract_version": 1,
  "approved_route": "centerline-sweep-d20-v1",
  "approved_evidence": {
    "true_terminal_count": 2,
    "centerline_carrier_count": 15,
    "centerline_node_count": 16,
    "centerline_endpoint_count": 2,
    "centerline_branch_count": 0,
    "inner_diameter_mm": 20.0,
    "outer_diameter_mm": 22.0
  }
}
```

Add the JSON to package data so editable and built installations both retain it.

- [x] **Step 4: Verify GREEN and lint**

Run: `& .\.venv\Scripts\python.exe -m pytest tests/local_ansys/test_approval.py -q`

Run: `& .\.venv\Scripts\python.exe -m ruff check src/fluent_automation/local_ansys/approval.py tests/local_ansys/test_approval.py`

Expected: both commands pass.

### Task 2: Enforce approval at the fluid-domain mutation boundary

**Files:**
- Modify: `src/fluent_automation/cases/batterie_heat_exchanger/geometry/fluid_domain.py`
- Modify: `src/fluent_automation/cases/batterie_heat_exchanger/registration.py`
- Modify: `tests/cases/batterie_heat_exchanger/test_fluid_domain.py`
- Modify: `tests/cases/batterie_heat_exchanger/test_registration.py`

**Interfaces:**
- Consumes: `validate_geometry_approval(...)`
- Changes workflow input contract to `{source_geometry, measurement, centerline_surface_inventory, geometry_approval}`
- Adds acceptance fields `geometry_approval_valid`, `approval_source_sha256`, `approval_contract_version`, `approved_route`

- [x] **Step 1: Write failing workflow and registration tests**

Update exact contract tests to require `geometry_approval`. Add tests proving a manifest with a mismatched hash prevents the injected SpaceClaim launcher from being called, and a valid manifest is included in successful acceptance.

- [x] **Step 2: Run tests and verify RED**

Run: `& .\.venv\Scripts\python.exe -m pytest tests/cases/batterie_heat_exchanger/test_fluid_domain.py tests/cases/batterie_heat_exchanger/test_registration.py -q`

Expected: failures because the current workflow neither accepts nor validates the approval input.

- [x] **Step 3: Implement the mutation gate**

Validate the approval before writing `spaceclaim_request.json` or invoking SpaceClaim. Keep `geometry_measure.ready_for_extraction=false`; do not grant approval in the measurement workflow. Require the approval hash to match the same source hash already required from measurement and inventory.

- [x] **Step 4: Verify GREEN**

Run the same directed pytest command and Ruff over the four changed files. Expected: pass.

### Task 3: Make Fluent exit and failure stages authoritative

**Files:**
- Modify: `src/fluent_automation/local_ansys/launcher.py`
- Modify: `src/fluent_automation/local_ansys/runner.py`
- Modify: `src/fluent_automation/cases/batterie_heat_exchanger/meshing.py`
- Modify: `src/fluent_automation/cases/batterie_heat_exchanger/solver.py`
- Modify: `src/fluent_automation/cases/batterie_heat_exchanger/registration.py`
- Modify: `tests/local_ansys/test_launcher.py`
- Modify: `tests/local_ansys/test_runner.py`
- Modify: `tests/cases/batterie_heat_exchanger/test_meshing.py`
- Modify: `tests/cases/batterie_heat_exchanger/test_solver.py`
- Modify: `tests/cases/batterie_heat_exchanger/test_registration.py`

**Interfaces:**
- `close_fluent_session` raises `JobExecutionError(JobStage.PROCESS_CLEANUP, ...)` when `session.exit()` fails, after writing `exit_confirmed=false` and the error fields.
- Runner validates any artifact named `launch_report` before declaring success.
- Batterie Fluent launch report path becomes `evidence/launch_report.json`.

- [x] **Step 1: Write failing exit/report tests**

Add tests that require:

```python
with pytest.raises(JobExecutionError) as captured:
    close_fluent_session(failing_session, report, report_path=path)
assert captured.value.stage is JobStage.PROCESS_CLEANUP
assert json.loads(path.read_text())["exit_confirmed"] is False
```

Runner tests must return an existing launch report with `exit_confirmed=false` and assert `failure_stage=artifact_validation`. Update the success fixture to include `process_started=true`, `connected=true` and `exit_confirmed=true`.

- [x] **Step 2: Write failing Batterie stage-classification tests**

Use fake sessions to make mesh read fail, physics configuration fail, iteration fail and Meshing geometry import fail. Assert the workflow raises respectively `FILE_READ`, `PHYSICS_SETUP`, `SOLVER_EXECUTION` and `MESH_OR_GEOMETRY` rather than a generic exception.

- [x] **Step 3: Run directed tests and verify RED**

Run: `& .\.venv\Scripts\python.exe -m pytest tests/local_ansys/test_launcher.py tests/local_ansys/test_runner.py tests/cases/batterie_heat_exchanger/test_meshing.py tests/cases/batterie_heat_exchanger/test_solver.py -q`

- [x] **Step 4: Implement strict close and launch-report validation**

Runner validation requires `process_started=true`, `exit_confirmed=true`, and for `application=fluent`, `connected=true`. SpaceClaim reports continue using their case-specific artifact names and existing return-code gates.

Remove `suppress(Exception)` around Batterie Fluent close calls. Preserve an earlier classified workflow error if cleanup also fails; cleanup remains recorded by process audit.

- [x] **Step 5: Implement explicit stage wrapping**

Wrap only the operation being classified. Do not classify configuration or Fluent API failures by message substring. File read, physics setup, solve execution, mesh/geometry and artifact write each raise a `JobExecutionError` with the fixed stage and original message.

- [x] **Step 6: Verify GREEN and naming migration**

Run the directed tests. Then run:

`rg -n "launch-report\.json" src/fluent_automation/cases/batterie_heat_exchanger tests/cases/batterie_heat_exchanger`

Expected: no current-code matches. Historical `examples/results/**` names remain untouched.

### Task 4: Batterie independent Solver reload audit

**Files:**
- Create: `src/fluent_automation/cases/batterie_heat_exchanger/reload_audit.py`
- Create: `tests/cases/batterie_heat_exchanger/test_reload_audit.py`
- Modify: `src/fluent_automation/cases/batterie_heat_exchanger/solver.py`
- Modify: `src/fluent_automation/cases/batterie_heat_exchanger/registration.py`
- Modify: `tests/cases/batterie_heat_exchanger/test_registration.py`
- Modify: `tests/local_ansys/test_registry.py`
- Modify: `tests/test_workflow_catalog.py`

**Interfaces:**
- Produces: `validate_reload_inputs(case_data: Path, expected_iterations: int) -> Path`
- Produces: `audit_isothermal_setup(session) -> dict[str, object]`
- Produces: `reload_acceptance(...) -> dict[str, object]`
- Produces: `run_batterie_reload_audit(case_data: Path, run_root: Path, expected_iterations: int) -> dict[str, object]`
- Registers: `batterie_heat_exchanger.reload_audit`, inputs `{case_data}`, parameters `{expected_iterations}`

- [x] **Step 1: Write failing pure contract tests**

Require paired nonempty `.cas.h5`/`.dat.h5`, expected iterations 1–10, exact isothermal settings, readable finite `pressure@fluid` data, `data_valid=true`, exact RP variable iteration position and confirmed launch exit.

- [x] **Step 2: Run new tests and verify RED**

Run: `& .\.venv\Scripts\python.exe -m pytest tests/cases/batterie_heat_exchanger/test_reload_audit.py -q`

Expected: import failure.

- [x] **Step 3: Extract read-only setup audit**

Move the non-mutating setup readback from `configure_isothermal_case` into `audit_isothermal_setup(session)`. Configuration calls the audit after applying settings; reload calls the same audit without changing the loaded case.

- [x] **Step 4: Implement fresh-session reload**

The real sequence is:

```python
session, report = launch_fluent_session(..., mode="solver")
session.file.read_case_data(file_name=case_data.as_posix())
setup = audit_isothermal_setup(session)
iteration_position = int(session.rp_vars("iteration"))
field_info = session.fields.field_info.get_scalar_fields_info()
field_data = session.fields.field_data.get_scalar_field_data(
    field_name="pressure", surfaces=["fluid"], node_value=False
)
close_fluent_session(session, report, report_path=launch_report_path)
```

If the target 2024 R1 session exposes a different exact pressure field name, stop after the first real run, preserve the failed result and add the observed name as a deterministic tested compatibility branch; do not guess or fall back to arbitrary fields.

- [x] **Step 5: Register and verify the exact job contract**

Update registry/catalog expectations and artifact maps for `reload-audit.json` and `launch_report.json`. Run all directed reload, registration and catalog tests; expected pass.

### Task 5: Resumable Agent pipeline controller

**Files:**
- Create: `src/fluent_automation/cases/batterie_heat_exchanger/pipeline.py`
- Create: `tests/cases/batterie_heat_exchanger/test_pipeline.py`

**Interfaces:**
- Produces: `StageEvidence`
- Produces: `validate_stage_result(stage: str, run_root: Path, *, source_sha256: str, upstream: StageEvidence | None = None) -> StageEvidence`
- Produces: `discover_coherent_chain(results_root: Path, *, source_sha256: str) -> dict[str, StageEvidence]`
- Produces: `build_stage_job(stage: str, *, source: Path, approval: Path, output_root: Path, upstream: Mapping[str, StageEvidence], iterations: int) -> dict[str, object]`
- Produces: `advance_pipeline(source: Path, pipeline_root: Path, results_root: Path, jobs_root: Path, *, approval: Path, iterations: int = 5, retry_failed: bool = False) -> dict[str, object]`
- CLI: `python -m fluent_automation.cases.batterie_heat_exchanger.pipeline ...`

- [x] **Step 1: Write failing stage evidence tests**

Fixtures must model the real root checkpoint, acceptance, launch report, process audit and artifact layout. Test each individual missing/false gate. Include legacy read-only support for existing `launch-report.json`, but all newly generated jobs expect `launch_report.json`.

- [x] **Step 2: Write failing coherent-chain tests**

Create multiple successful-looking directories where one mesh references a different SCDOC or one solve references a different mesh. The controller must select only a chain whose normalized `job.json` inputs exactly reference the preceding selected artifact.

Existing pre-approval `geometry_build_fluid/20260716_133140` may be adopted only when its source/measurement/inventory hashes match the tracked approval and current actual source. New build jobs always include `geometry_approval`.

- [x] **Step 3: Write failing next-job and resume tests**

Assert exact job payloads for measure, build, mesh, solve and reload. If an expected output does not yet exist, rerunning without `--retry-failed` returns the same pending job. If a failed output exists, the controller stops; `--retry-failed` creates a new attempt path without deleting the old one.

- [x] **Step 4: Run new tests and verify RED**

Run: `& .\.venv\Scripts\python.exe -m pytest tests/cases/batterie_heat_exchanger/test_pipeline.py -q`

- [x] **Step 5: Implement the pure state machine and CLI**

The CLI accepts absolute or repository-relative paths for `--source`, `--pipeline-root`, `--results-root`, `--jobs-root`, `--iterations 1..10` and `--retry-failed`. The approval authority is fixed to the case-packaged manifest and is not caller-selectable. It writes JSON atomically and prints only the state file and pending job path needed by the Agent.

It never calls `subprocess`, `launch_fluent_session`, `launch_spaceclaim_script` or the Runner Python API.

- [x] **Step 6: Verify GREEN and architecture boundary**

Run pipeline tests and extend `tests/architecture/test_single_launch_entry.py` or a focused assertion proving the controller contains no process-launch imports/calls.

### Task 6: Replace stale documentation with the supported route

**Files:**
- Modify: `README.md`
- Modify: `AGENTS.md`
- Modify: `docs/guides/ansys-trusted-job-runner.md`
- Modify: `docs/guides/integrating-pyfluent-case.md`
- Modify: `docs/guides/spaceclaim-geometry-audit.md`
- Modify: `src/fluent_automation/cases/batterie_heat_exchanger/README.md`
- Modify: `examples/results/README.md`
- Modify: `docs/plans/2026-07-16-batterie-isothermal-solver-validation.md`
- Modify: `docs/designs/2026-07-16-batterie-isothermal-solver-validation-design.md`
- Modify: `tests/architecture/test_documented_entry.py`

**Interfaces:**
- Documents one authoritative approved pipeline and recovery command sequence.
- Marks the actual Solver smoke baseline as `solve/20260716_162000`.
- Adds the real reload result and final pipeline completion directory after Task 7.

- [x] **Step 1: Write/extend documentation contract tests**

Require the guides to mention the approval manifest, `manual_review_required`, all five stages, `reload_audit`, `pipeline-complete.json`, unique Runner and the limitation that `complete` is not convergence or heat-transfer validity.

- [x] **Step 2: Update the runbooks**

Provide exact controller and Runner commands, input/output handoff, retry semantics and completion fields. The scope list in the trusted Runner guide must include Batterie construct, mesh, solve and reload.

- [x] **Step 3: Remove obsolete recommendations**

Remove current-document recommendations for the rejected report type, rejected read/iterate APIs and failed `150700` baseline. Preserve only a concise statement that earlier append-only failures exist for diagnosis; do not reproduce executable obsolete snippets.

Mark the old solver plan completed with the actual valid `162000` result, or rewrite it as a completed historical record. It must not remain an unchecked executable plan.

- [x] **Step 4: Verify documentation consistency**

Run documentation tests and search all current guides, plans, designs and case documentation for the rejected
report type, rejected read/iterate calls and the failed early Solver baseline. Expected: no obsolete executable
recommendation; historical failures are described only generically as non-current append-only evidence.

### Task 7: Static verification, real reload and pipeline closure

**Files:**
- Create locally under ignored results: reload job JSON and new append-only reload result
- Create locally under ignored results: pipeline state and `pipeline-complete.json`
- Modify documentation files from Task 6 with actual run IDs and evidence

**Interfaces:**
- Consumes: existing successful solve case/data from `solve/20260716_162000`
- Produces: real `batterie_heat_exchanger.reload_audit` result
- Produces: complete pipeline state referencing the coherent approved chain

- [x] **Step 1: Run full static verification before host execution**

Run full pytest, Ruff, `git diff --check` and PowerShell parser validation. All must pass before starting Fluent.

- [x] **Step 2: Initialize/resume the approved pipeline**

Run the controller against the approved source and current `examples/results/batterie_heat_exchanger`. It must adopt the matching measurement/build/mesh/solve chain and generate only the reload job. Inspect the generated job before execution.

- [x] **Step 3: Run the reload job through the unique Runner**

Run only:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\windows\run-ansys-job.ps1 -Job <generated-reload-job.json>
```

If the run fails, retain it, diagnose from its exact API evidence, add a failing regression test and retry in a new output directory. Do not rerun SpaceClaim, geometry construction, Meshing or the five-step solve.

- [x] **Step 4: Advance to complete and inspect evidence**

Rerun the controller. Require `pipeline-complete.json`, reload acceptance, `exit_confirmed=true`, `remaining_pids=[]`, exact settings, readable finite pressure field and expected iteration position.

- [x] **Step 5: Update actual evidence references**

Replace placeholders in current docs with the real reload and pipeline run IDs. Do not copy ignored case/data or large results into Git.

- [x] **Step 6: Fresh final verification**

Re-run full pytest, Ruff, `git diff --check`, PowerShell parser validation, pipeline completion inspection and active Ansys process audit. Confirm `git status --short` shows all intended source/docs/tests and no commit was created.
