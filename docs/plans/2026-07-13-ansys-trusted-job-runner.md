# Ansys Trusted Job Runner Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 建立一个可持久授权、严格校验、可审计的唯一 Ansys 沙箱外执行入口，先可靠覆盖 Fluent Solver 与 Fluent Meshing，并为 SpaceClaim、Workbench 预留适配器边界。

**Architecture:** Agent 在沙箱内只生成结构化 `job.json`；固定 PowerShell 入口在沙箱外调用 Python Job Runner。Runner 依次执行 Schema、本机策略、路径、Ansys 运行目录写权限和单实例门禁，再从显式 workflow 注册表调用现有统一 PyFluent launcher，最后写出结果与进程审计。

**Tech Stack:** Python 3.11、PyFluent `ansys-fluent-core==0.37.0`、`psutil`、PowerShell、pytest、ruff、JSON。

## Global Constraints

- 第一阶段只支持 Fluent Solver 与 Fluent Meshing；SpaceClaim、Workbench 只保留适配器接口。
- `fluent_automation.runtime.launcher` 继续作为唯一 PyFluent 会话启动层。
- Runner 不修改许可服务器、许可文件、Windows 许可服务或 Licensing Settings。
- Runner 不接受任意 exe、Python 文件、Shell 字符串、工作目录或环境变量字典。
- 真实 Ansys 进程只允许通过 `scripts/windows/run-ansys-job.ps1` 在沙箱外启动。
- 输入必须位于本机策略允许的根目录；输出必须位于 `examples/results` 且运行目录不能预先存在。
- 第一阶段最大并发数固定为 `1`。
- 只清理本次任务创建且可证明归属本次任务的进程；启动前存在的用户 GUI 进程永不清理。
- 源几何、源工程、基准 case 和基准 mesh 均不得覆盖。
- 不自动提交。每个任务完成后展示测试和 diff；只有用户明确批准时才执行该任务的提交命令。

---

## File Map

### New runtime modules

- `src/fluent_automation/runtime/job_schema.py`：严格解析 `job.json`，拒绝未知字段和任意执行字段。
- `src/fluent_automation/runtime/policy.py`：读取本机策略并执行路径包含性校验。
- `src/fluent_automation/runtime/job_errors.py`：Runner 阶段和结构化异常。
- `src/fluent_automation/runtime/environment.py`：Ansys 运行目录可写性探针。
- `src/fluent_automation/runtime/processes.py`：进程快照、归属判断、等待与安全清理。
- `src/fluent_automation/runtime/registry.py`：workflow 规格、注册表和执行上下文。
- `src/fluent_automation/runtime/builtin_workflows.py`：第一阶段内建 workflow 注册。
- `src/fluent_automation/runtime/job_runner.py`：任务编排、锁、报告和 CLI。

### New reusable workflows

- `src/fluent_automation/workflows/__init__.py`：可注册工作流包。
- `src/fluent_automation/workflows/steel_filling.py`：钢水 Solver 和重载审计可调用函数。
- `src/fluent_automation/workflows/meshing_smoke.py`：Meshing 读取、检查、写出最小闭环。

### Configuration and Windows entry

- `config/ansys-runner.example.json`：可提交的本机策略模板。
- `config/ansys-runner.local.json`：本机策略，加入 `.gitignore`。
- `scripts/windows/run-ansys-job.ps1`：唯一沙箱外入口。

### Existing files to modify

- `.gitignore`：忽略本机 Runner 策略。
- `pyproject.toml`：显式依赖 `psutil`，增加 `ansys-job-runner` CLI。
- `examples/steel_filling_001/run_solver.py`：保留 CLI，委托可复用工作流函数。
- `examples/steel_filling_001/inspect_solver_result.py`：保留 CLI，委托可复用审计函数。
- `docs/guides/fluent-local-launch-runbook.md`：记录沙箱门禁和唯一 Runner。
- `README.md`：更新真实 Ansys 运行入口。

---

### Task 1: Strict Job Schema and Local Policy

**Files:**
- Create: `src/fluent_automation/runtime/job_schema.py`
- Create: `src/fluent_automation/runtime/policy.py`
- Create: `tests/runtime/test_job_schema.py`
- Create: `tests/runtime/test_policy.py`
- Create: `config/ansys-runner.example.json`
- Modify: `.gitignore`

**Interfaces:**
- Produces: `AnsysJob.from_mapping(payload: Mapping[str, object]) -> AnsysJob`
- Produces: `RunnerPolicy.load(path: Path) -> RunnerPolicy`
- Produces: `RunnerPolicy.validate_input(path: Path) -> Path`
- Produces: `RunnerPolicy.validate_new_output(path: Path) -> Path`

- [ ] **Step 1: Write failing job-schema tests**

```python
from pathlib import Path

import pytest

from fluent_automation.runtime.job_schema import AnsysJob, JobValidationError


def valid_payload(tmp_path: Path) -> dict[str, object]:
    return {
        "schema_version": 1,
        "application": "fluent",
        "mode": "solver",
        "workflow": "doctor.solver",
        "inputs": {},
        "output_root": str(tmp_path / "results" / "run-1"),
        "parameters": {"level": 2},
    }


def test_parse_strict_job(tmp_path: Path) -> None:
    job = AnsysJob.from_mapping(valid_payload(tmp_path))
    assert job.workflow == "doctor.solver"
    assert job.mode == "solver"
    assert job.output_root == tmp_path / "results" / "run-1"


@pytest.mark.parametrize("field", ["command", "shell", "exe", "python_file", "env"])
def test_reject_arbitrary_execution_fields(tmp_path: Path, field: str) -> None:
    payload = valid_payload(tmp_path)
    payload[field] = "forbidden"
    with pytest.raises(JobValidationError, match="unknown fields"):
        AnsysJob.from_mapping(payload)


def test_reject_unknown_mode(tmp_path: Path) -> None:
    payload = valid_payload(tmp_path)
    payload["mode"] = "spaceclaim"
    with pytest.raises(JobValidationError, match="mode"):
        AnsysJob.from_mapping(payload)
```

- [ ] **Step 2: Run job-schema tests and verify failure**

Run:

```powershell
& .\.venv\Scripts\python.exe -m pytest tests\runtime\test_job_schema.py -q
```

Expected: collection fails because `fluent_automation.runtime.job_schema` does not exist.

- [ ] **Step 3: Implement strict job parsing**

Implement these public types and exact field rules:

```python
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Mapping


class JobValidationError(ValueError):
    pass


@dataclass(frozen=True)
class AnsysJob:
    schema_version: int
    application: str
    mode: str
    workflow: str
    inputs: dict[str, object]
    output_root: Path
    parameters: dict[str, object]

    @classmethod
    def from_mapping(cls, payload: Mapping[str, object]) -> "AnsysJob":
        required = {
            "schema_version",
            "application",
            "mode",
            "workflow",
            "inputs",
            "output_root",
            "parameters",
        }
        unknown = set(payload) - required
        missing = required - set(payload)
        if unknown:
            raise JobValidationError(f"unknown fields: {sorted(unknown)}")
        if missing:
            raise JobValidationError(f"missing fields: {sorted(missing)}")
        if payload["schema_version"] != 1:
            raise JobValidationError("schema_version must be 1")
        if payload["application"] != "fluent":
            raise JobValidationError("application must be fluent")
        if payload["mode"] not in {"solver", "meshing"}:
            raise JobValidationError("mode must be solver or meshing")
        if not isinstance(payload["workflow"], str) or not payload["workflow"]:
            raise JobValidationError("workflow must be a non-empty string")
        if not isinstance(payload["inputs"], dict):
            raise JobValidationError("inputs must be an object")
        if not isinstance(payload["parameters"], dict):
            raise JobValidationError("parameters must be an object")
        if not isinstance(payload["output_root"], str):
            raise JobValidationError("output_root must be a string")
        return cls(
            schema_version=1,
            application="fluent",
            mode=str(payload["mode"]),
            workflow=str(payload["workflow"]),
            inputs=dict(payload["inputs"]),
            output_root=Path(payload["output_root"]),
            parameters=dict(payload["parameters"]),
        )
```

- [ ] **Step 4: Write failing policy tests**

```python
import json
from pathlib import Path

import pytest

from fluent_automation.runtime.policy import PolicyError, RunnerPolicy


def write_policy(tmp_path: Path) -> tuple[Path, Path, Path]:
    inputs = tmp_path / "inputs"
    results = tmp_path / "repo" / "examples" / "results"
    install = tmp_path / "ANSYS Inc"
    for path in (inputs, results, install):
        path.mkdir(parents=True)
    policy = tmp_path / "policy.json"
    policy.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "ansys_install_roots": [str(install)],
                "input_roots": [str(inputs)],
                "output_root": str(results),
                "max_concurrent_jobs": 1,
                "process_exit_grace_seconds": 15,
                "allow_owned_process_cleanup": True,
            }
        ),
        encoding="utf-8",
    )
    return policy, inputs, results


def test_policy_accepts_contained_input_and_new_output(tmp_path: Path) -> None:
    policy_path, inputs, results = write_policy(tmp_path)
    source = inputs / "mesh.msh.h5"
    source.write_bytes(b"mesh")
    policy = RunnerPolicy.load(policy_path)
    assert policy.validate_input(source) == source.resolve()
    assert policy.validate_new_output(results / "case" / "run-1") == (
        results / "case" / "run-1"
    ).resolve()


def test_policy_rejects_existing_or_outside_output(tmp_path: Path) -> None:
    policy_path, _inputs, results = write_policy(tmp_path)
    policy = RunnerPolicy.load(policy_path)
    existing = results / "existing"
    existing.mkdir()
    with pytest.raises(PolicyError, match="already exists"):
        policy.validate_new_output(existing)
    with pytest.raises(PolicyError, match="outside output root"):
        policy.validate_new_output(tmp_path / "outside")
```

- [ ] **Step 5: Implement policy loading and resolved-path containment**

Use `Path.resolve(strict=False)` and `Path.is_relative_to()` after resolution. Require `max_concurrent_jobs == 1`, a positive grace period, and non-empty install/input roots. `validate_input()` must require an existing file; `validate_new_output()` must reject an existing path.

- [ ] **Step 6: Add policy template and ignore local policy**

Create `config/ansys-runner.example.json`:

```json
{
  "schema_version": 1,
  "ansys_install_roots": ["D:/path/to/ANSYS Inc"],
  "input_roots": ["C:/path/to/fluent-automation", "C:/Users/USER/Downloads"],
  "output_root": "C:/path/to/fluent-automation/examples/results",
  "max_concurrent_jobs": 1,
  "process_exit_grace_seconds": 15,
  "allow_owned_process_cleanup": true
}
```

Add to `.gitignore`:

```gitignore
/config/ansys-runner.local.json
```

- [ ] **Step 7: Run focused tests**

Run:

```powershell
& .\.venv\Scripts\python.exe -m pytest tests\runtime\test_job_schema.py tests\runtime\test_policy.py -q
```

Expected: all tests pass.

- [ ] **Step 8: Review checkpoint; commit only after explicit approval**

Proposed commit command:

```powershell
git add .gitignore config/ansys-runner.example.json src/fluent_automation/runtime/job_schema.py src/fluent_automation/runtime/policy.py tests/runtime/test_job_schema.py tests/runtime/test_policy.py
git commit -m "feat: add strict Ansys job and policy models"
```

---

### Task 2: Runtime Write Probes and Error Taxonomy

**Files:**
- Create: `src/fluent_automation/runtime/job_errors.py`
- Create: `src/fluent_automation/runtime/environment.py`
- Create: `tests/runtime/test_environment.py`
- Modify: `src/fluent_automation/runtime/reports.py`
- Modify: `tests/runtime/test_errors.py`

**Interfaces:**
- Produces: `JobStage` enum with the eleven design stages.
- Produces: `JobExecutionError(stage: JobStage, message: str)`.
- Produces: `probe_runtime_directories(paths: Mapping[str, Path]) -> RuntimeProbeReport`.
- Produces: `JobReport(ok, workflow, runtime_directory_writable, execution_environment, failure_stage, error_type, error_message)` in `runtime/reports.py`.

- [ ] **Step 1: Write failing probe tests**

```python
from pathlib import Path

from fluent_automation.runtime.environment import probe_runtime_directories
from fluent_automation.runtime.job_errors import JobStage


def test_probe_reports_all_writable_directories(tmp_path: Path) -> None:
    report = probe_runtime_directories(
        {"appdata_ansys": tmp_path / "appdata", "temp_ansys": tmp_path / "temp"}
    )
    assert report.ok is True
    assert report.failures == []
    assert all(item.writable for item in report.directories)


def test_probe_classifies_denied_write(tmp_path: Path) -> None:
    def deny(_path: Path) -> None:
        raise PermissionError("denied by execution environment")

    report = probe_runtime_directories(
        {"appdata_ansys": tmp_path / "appdata"}, probe_one=deny
    )
    assert report.ok is False
    assert report.failure_stage is JobStage.EXECUTION_ENVIRONMENT_BLOCKED
    assert report.failures == ["appdata_ansys:PermissionError"]
```

- [ ] **Step 2: Verify the tests fail**

Run:

```powershell
& .\.venv\Scripts\python.exe -m pytest tests\runtime\test_environment.py -q
```

Expected: import failure for the new modules.

- [ ] **Step 3: Implement probe and structured stages**

`JobStage` must define these exact string values:

```python
class JobStage(str, Enum):
    JOB_VALIDATION = "job_validation"
    EXECUTION_ENVIRONMENT_BLOCKED = "execution_environment_blocked"
    PROCESS_START = "process_start"
    LICENSING_CHECKOUT = "licensing_checkout"
    PYFLUENT_CONNECTION = "pyfluent_connection"
    FILE_READ = "file_read"
    MESH_OR_GEOMETRY = "mesh_or_geometry"
    PHYSICS_SETUP = "physics_setup"
    SOLVER_EXECUTION = "solver_execution"
    ARTIFACT_VALIDATION = "artifact_validation"
    PROCESS_CLEANUP = "process_cleanup"
```

The default probe must create the directory when its parent is allowed, create a uniquely named file with `os.open(..., os.O_CREAT | os.O_EXCL | os.O_WRONLY)`, close it, and delete only that exact file in `finally`.

- [ ] **Step 4: Extend reports without recording sensitive values**

Add a separate `JobReport` dataclass to `runtime/reports.py`; do not overload the existing PyFluent `LaunchReport`:

```python
@dataclass
class JobReport:
    ok: bool = False
    workflow: str = ""
    runtime_directory_writable: bool = False
    execution_environment: str = "unknown"
    failure_stage: str | None = None
    error_type: str | None = None
    error_message: str | None = None
```

Store path labels and booleans; do not store license file contents or server tokens.

- [ ] **Step 5: Run focused tests**

Run:

```powershell
& .\.venv\Scripts\python.exe -m pytest tests\runtime\test_environment.py tests\runtime\test_errors.py -q
```

Expected: all tests pass.

- [ ] **Step 6: Review checkpoint; commit only after explicit approval**

Proposed commit:

```powershell
git add src/fluent_automation/runtime/job_errors.py src/fluent_automation/runtime/environment.py src/fluent_automation/runtime/reports.py tests/runtime/test_environment.py tests/runtime/test_errors.py
git commit -m "feat: detect blocked Ansys runtime directories"
```

---

### Task 3: Process Ownership Audit and Safe Cleanup

**Files:**
- Create: `src/fluent_automation/runtime/processes.py`
- Create: `tests/runtime/test_processes.py`
- Modify: `pyproject.toml`

**Interfaces:**
- Produces: `ProcessRecord(pid, parent_pid, name, exe, create_time)`.
- Produces: `capture_ansys_processes(install_roots: Sequence[Path]) -> dict[int, ProcessRecord]`.
- Produces: `identify_owned_processes(before, after, started_at, install_roots) -> list[ProcessRecord]`.
- Produces: `wait_and_cleanup_owned(records, grace_seconds, allow_cleanup) -> ProcessAudit`.

- [ ] **Step 1: Add explicit dependency**

Add to `pyproject.toml` dependencies:

```toml
"psutil>=5.9,<8"
```

- [ ] **Step 2: Write failing ownership tests**

```python
from pathlib import Path

from fluent_automation.runtime.processes import ProcessRecord, identify_owned_processes


def record(pid: int, started: float, exe: Path) -> ProcessRecord:
    return ProcessRecord(
        pid=pid,
        parent_pid=1,
        name=exe.name,
        exe=exe,
        create_time=started,
    )


def test_owned_processes_exclude_existing_gui_and_outside_executables(tmp_path: Path) -> None:
    install = tmp_path / "ANSYS Inc"
    fluent = install / "v241" / "fluent.exe"
    outside = tmp_path / "other" / "fluent.exe"
    before = {10: record(10, 1.0, fluent)}
    after = {
        10: record(10, 1.0, fluent),
        20: record(20, 11.0, fluent),
        30: record(30, 12.0, outside),
    }
    owned = identify_owned_processes(before, after, 10.0, [install])
    assert [item.pid for item in owned] == [20]
```

- [ ] **Step 3: Verify failure**

Run:

```powershell
& .\.venv\Scripts\python.exe -m pytest tests\runtime\test_processes.py -q
```

Expected: import failure.

- [ ] **Step 4: Implement snapshots and ownership rules**

Use `psutil.process_iter(["pid", "ppid", "name", "exe", "create_time"])`. Ignore `NoSuchProcess`, `AccessDenied`, and records without an executable path. Resolve executable paths before checking `is_relative_to()` against resolved install roots.

- [ ] **Step 5: Implement wait-first cleanup with dependency injection**

The cleanup API must accept a process-provider callable for unit tests. It must:

1. wait until the deadline;
2. report processes that exited naturally;
3. if cleanup is enabled, terminate owned child processes before parents;
4. wait again and kill only still-alive owned records;
5. never discover new cleanup targets by process name alone.

- [ ] **Step 6: Test that existing GUI PIDs are never terminated**

Add a fake provider whose `terminate()` raises if called for a PID present in the `before` snapshot. Assert only owned PID `20` receives termination.

- [ ] **Step 7: Run tests and lint**

```powershell
& .\.venv\Scripts\python.exe -m pytest tests\runtime\test_processes.py -q
& .\.venv\Scripts\python.exe -m ruff check src\fluent_automation\runtime\processes.py tests\runtime\test_processes.py
```

Expected: tests and lint pass.

- [ ] **Step 8: Review checkpoint; commit only after explicit approval**

Proposed commit:

```powershell
git add pyproject.toml src/fluent_automation/runtime/processes.py tests/runtime/test_processes.py
git commit -m "feat: audit and clean owned Ansys processes"
```

---

### Task 4: Workflow Registry and Doctor Adapters

**Files:**
- Create: `src/fluent_automation/runtime/registry.py`
- Create: `src/fluent_automation/runtime/builtin_workflows.py`
- Create: `tests/runtime/test_registry.py`
- Modify: `src/fluent_automation/runtime/doctor.py`

**Interfaces:**
- Produces: `WorkflowContext(job, policy, run_root)`.
- Produces: `WorkflowResult(ok, acceptance, artifacts)`.
- Produces: `WorkflowSpec(name, application, mode, input_fields, parameter_fields, handler)`.
- Produces: `WorkflowRegistry.register(spec)` and `WorkflowRegistry.resolve(job)`.
- Produces: `build_builtin_registry() -> WorkflowRegistry`.

- [ ] **Step 1: Write failing registry tests**

```python
import pytest

from fluent_automation.runtime.job_schema import AnsysJob
from fluent_automation.runtime.registry import WorkflowRegistry, WorkflowSpec


def test_registry_rejects_duplicate_and_mode_mismatch(tmp_path) -> None:
    registry = WorkflowRegistry()
    spec = WorkflowSpec(
        name="doctor.solver",
        application="fluent",
        mode="solver",
        input_fields=frozenset(),
        parameter_fields=frozenset({"level"}),
        handler=lambda context: None,
    )
    registry.register(spec)
    with pytest.raises(ValueError, match="already registered"):
        registry.register(spec)
    job = AnsysJob(
        schema_version=1,
        application="fluent",
        mode="meshing",
        workflow="doctor.solver",
        inputs={},
        output_root=tmp_path / "run",
        parameters={"level": 2},
    )
    with pytest.raises(ValueError, match="mode mismatch"):
        registry.resolve(job)
```

- [ ] **Step 2: Verify failure**

Run:

```powershell
& .\.venv\Scripts\python.exe -m pytest tests\runtime\test_registry.py -q
```

Expected: import failure.

- [ ] **Step 3: Implement strict registry validation**

`resolve()` must require exact input and parameter key sets. It must reject extra or missing keys before calling a handler.

- [ ] **Step 4: Expose a callable doctor workflow**

Keep `run_doctor()` as the implementation. Add adapter functions in `builtin_workflows.py`:

```python
def run_solver_doctor(context: WorkflowContext) -> WorkflowResult:
    return _run_doctor_workflow(context, mode="solver")


def run_meshing_doctor(context: WorkflowContext) -> WorkflowResult:
    return _run_doctor_workflow(context, mode="meshing")
```

Both must require `parameters == {"level": 2}` and write their existing doctor and launch reports under `run_root / "evidence"`.

- [ ] **Step 5: Register doctor workflows**

`build_builtin_registry()` must initially contain exactly `doctor.solver` and `doctor.meshing`. Later tasks extend the same function.

- [ ] **Step 6: Run focused tests**

```powershell
& .\.venv\Scripts\python.exe -m pytest tests\runtime\test_registry.py tests\runtime\test_doctor.py -q
```

Expected: all tests pass.

- [ ] **Step 7: Review checkpoint; commit only after explicit approval**

Proposed commit:

```powershell
git add src/fluent_automation/runtime/registry.py src/fluent_automation/runtime/builtin_workflows.py src/fluent_automation/runtime/doctor.py tests/runtime/test_registry.py
git commit -m "feat: register trusted Fluent doctor workflows"
```

---

### Task 5: Migrate Steel-Filling Solver and Reload Audit to Reusable Workflows

**Files:**
- Create: `src/fluent_automation/workflows/__init__.py`
- Create: `src/fluent_automation/workflows/steel_filling.py`
- Modify: `examples/steel_filling_001/run_solver.py`
- Modify: `examples/steel_filling_001/inspect_solver_result.py`
- Modify: `src/fluent_automation/runtime/builtin_workflows.py`
- Modify: `tests/test_steel_filling_solver_workflow.py`
- Create: `tests/workflows/test_steel_filling_audit.py`

**Interfaces:**
- Produces: `run_steel_filling_solver(template_case: Path, mesh: Path, run_root: Path, iterations: int = 20) -> int`.
- Produces: `audit_steel_filling_result(case_data: Path, output: Path) -> dict[str, object]`.
- Registers: `steel_filling.solve` and `steel_filling.reload_audit`.

- [ ] **Step 1: Add failing delegation tests**

Patch the reusable functions and call each CLI `main(argv)` with explicit argument lists. Assert the CLI passes resolved paths and returns the reusable function's return code.

```python
def test_solver_cli_delegates_to_reusable_workflow(monkeypatch, tmp_path) -> None:
    captured = {}

    def fake_run(template_case, mesh, run_root, iterations):
        captured.update(
            template_case=template_case,
            mesh=mesh,
            run_root=run_root,
            iterations=iterations,
        )
        return 0

    monkeypatch.setattr(run_solver, "run_steel_filling_solver", fake_run)
    code = run_solver.main(
        [
            "--template-case",
            str(tmp_path / "template.cas.h5"),
            "--mesh",
            str(tmp_path / "mesh.msh.h5"),
            "--run-root",
            str(tmp_path / "run"),
            "--iterations",
            "20",
        ]
    )
    assert code == 0
    assert captured["iterations"] == 20
```

- [ ] **Step 2: Verify delegation tests fail**

Run:

```powershell
& .\.venv\Scripts\python.exe -m pytest tests\test_steel_filling_solver_workflow.py tests\workflows\test_steel_filling_audit.py -q
```

Expected: missing reusable workflow imports or incompatible `main()` signatures.

- [ ] **Step 3: Move logic without changing physics**

Move the current Solver functions, staged gates and exception handling into `workflows/steel_filling.py`. Preserve these exact physical requirements:

- Hybrid Initialization;
- patch only `fluid`, phase `liquid`, variable `mp`, value `0.0`;
- inlet liquid volume fraction equals `1.0`;
- time step `0.001 s`;
- 2 steps followed by 8 steps;
- initial maximum VOF equals `0` within tolerance;
- interface cells after step 2 greater than `0`;
- liquid volume increases from step 0 to 2 and from step 2 to 10.

Do not change baseline filenames or acceptance field names.

- [ ] **Step 4: Make both example scripts thin CLIs**

Each `main()` accepts `argv: Sequence[str] | None = None`, parses only CLI arguments, and calls the reusable function. It must not call `launch_fluent_session()` directly.

- [ ] **Step 5: Register strict workflow specs**

`steel_filling.solve`:

```text
mode=solver
inputs={template_case, mesh}
parameters={iterations}
```

`steel_filling.reload_audit`:

```text
mode=solver
inputs={case_data}
parameters={}
```

Validate extensions `.cas.h5`, `.msh.h5`, and the existence of paired `.dat.h5` for reload audit.

- [ ] **Step 6: Run the existing physics unit suite**

```powershell
& .\.venv\Scripts\python.exe -m pytest tests\test_steel_filling_solver_workflow.py tests\workflows\test_steel_filling_audit.py -q
```

Expected: all tests pass and existing VOF assertions remain unchanged.

- [ ] **Step 7: Run architecture guard**

```powershell
& .\.venv\Scripts\python.exe -m pytest tests\runtime\test_single_launch_entry.py -q
```

Expected: only the shared runtime launcher calls PyFluent directly.

- [ ] **Step 8: Review checkpoint; commit only after explicit approval**

Proposed commit:

```powershell
git add src/fluent_automation/workflows examples/steel_filling_001/run_solver.py examples/steel_filling_001/inspect_solver_result.py src/fluent_automation/runtime/builtin_workflows.py tests/test_steel_filling_solver_workflow.py tests/workflows/test_steel_filling_audit.py
git commit -m "refactor: register steel filling workflows"
```

---

### Task 6: Fluent Meshing Smoke Workflow

**Files:**
- Create: `src/fluent_automation/workflows/meshing_smoke.py`
- Create: `tests/workflows/test_meshing_smoke.py`
- Modify: `src/fluent_automation/runtime/builtin_workflows.py`

**Interfaces:**
- Produces: `run_meshing_smoke(input_mesh: Path, output_mesh: Path, report_path: Path) -> dict[str, object]`.
- Registers: `fluent_meshing.smoke` with one input `mesh` and no parameters.

- [ ] **Step 1: Write a failing fake-session test**

```python
from pathlib import Path

from fluent_automation.workflows.meshing_smoke import run_meshing_smoke


def test_meshing_smoke_reads_checks_and_writes(monkeypatch, tmp_path: Path) -> None:
    calls = []

    class FileTui:
        def read_mesh(self, path):
            calls.append(("read", path))

        def write_mesh(self, path):
            calls.append(("write", path))

    class MeshTui:
        def check(self):
            calls.append(("check", None))

    class Session:
        tui = type("Tui", (), {"file": FileTui(), "mesh": MeshTui()})()

    monkeypatch.setattr(
        "fluent_automation.workflows.meshing_smoke.launch_fluent_session",
        lambda **kwargs: (Session(), type("Report", (), {"launch_kwargs": {}})()),
    )
    monkeypatch.setattr(
        "fluent_automation.workflows.meshing_smoke.close_fluent_session",
        lambda *args, **kwargs: None,
    )
    mesh = tmp_path / "input.msh.h5"
    mesh.write_bytes(b"mesh")
    output = tmp_path / "run" / "artifacts" / "roundtrip.msh.h5"
    report = run_meshing_smoke(mesh, output, tmp_path / "launch.json")
    assert report["ok"] is True
    assert [name for name, _value in calls] == ["read", "check", "write"]
```

- [ ] **Step 2: Verify failure**

```powershell
& .\.venv\Scripts\python.exe -m pytest tests\workflows\test_meshing_smoke.py -q
```

Expected: import failure.

- [ ] **Step 3: Implement the minimal Meshing round trip**

Launch mode `meshing` through `launch_fluent_session()`, call `read_mesh`, `mesh.check`, and `write_mesh`, verify the output exists and is non-empty, then call the shared closer in `finally`.

- [ ] **Step 4: Register and validate the workflow**

Register:

```text
name=fluent_meshing.smoke
application=fluent
mode=meshing
inputs={mesh}
parameters={}
```

Require `.msh.h5` and write only `run_root/artifacts/meshing-roundtrip.msh.h5`.

- [ ] **Step 5: Run focused tests and launcher guard**

```powershell
& .\.venv\Scripts\python.exe -m pytest tests\workflows\test_meshing_smoke.py tests\runtime\test_registry.py tests\runtime\test_single_launch_entry.py -q
```

Expected: all tests pass.

- [ ] **Step 6: Review checkpoint; commit only after explicit approval**

Proposed commit:

```powershell
git add src/fluent_automation/workflows/meshing_smoke.py src/fluent_automation/runtime/builtin_workflows.py tests/workflows/test_meshing_smoke.py
git commit -m "feat: add trusted Fluent Meshing smoke workflow"
```

---

### Task 7: Job Runner Orchestration and Fixed PowerShell Entry

**Files:**
- Create: `src/fluent_automation/runtime/job_runner.py`
- Create: `tests/runtime/test_job_runner.py`
- Create: `scripts/windows/run-ansys-job.ps1`
- Modify: `pyproject.toml`
- Modify: `tests/runtime/test_single_launch_entry.py`

**Interfaces:**
- Produces: `run_job(job_path: Path, policy_path: Path, registry: WorkflowRegistry | None = None) -> int`.
- Produces CLI: `ansys-job-runner --job <path>`.
- PowerShell accepts only mandatory `-Job <path>`.

- [ ] **Step 1: Write failing orchestration tests**

Create a fake registry handler and injectable probe/process functions. Assert successful execution creates:

```text
job.json
checkpoint.json
launch_report.json or workflow-specific launch report
acceptance.json
process_audit.json
```

Assert the handler is not called when the runtime directory probe fails, and the checkpoint contains `failure_stage=execution_environment_blocked`.

- [ ] **Step 2: Write a failing single-instance test**

Acquire the runner lock in the test, then call `run_job()` again and assert it returns a non-zero code with `failure_stage=job_validation` and message `another Ansys job is active`.

- [ ] **Step 3: Verify tests fail**

```powershell
& .\.venv\Scripts\python.exe -m pytest tests\runtime\test_job_runner.py -q
```

Expected: import failure.

- [ ] **Step 4: Implement runner sequencing**

Implement this exact order:

```text
load job JSON
load fixed local policy
validate job file is under examples/results/jobs
validate workflow and all input paths
validate new output path
acquire single-instance lock
probe %APPDATA%/Ansys, %TEMP%/.ansys, output parent
create output directory
copy normalized job.json
capture before process snapshot
call registered handler
capture after process snapshot
identify and wait/clean owned processes
write acceptance and process_audit
release lock
return 0 only when workflow and required artifacts pass
```

Before `output_root` exists, write validation, lock, and permission failures atomically to a sidecar named `<job-stem>.result.json` beside the queued job file. After `output_root` is created, write all updates to `output_root/checkpoint.json` and leave the sidecar as a pointer containing the resolved checkpoint path. Preserve the original exception type and message in logs, but expose the fixed `JobStage` value in reports.

- [ ] **Step 5: Add the fixed CLI**

Add to `pyproject.toml`:

```toml
ansys-job-runner = "fluent_automation.runtime.job_runner:main"
```

CLI arguments:

```text
--job <required path>
```

The policy path is fixed to `<repo>/config/ansys-runner.local.json`; it is not a CLI option.

- [ ] **Step 6: Add the fixed PowerShell wrapper**

```powershell
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$Job
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Python = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $Python)) {
    throw "Repository virtual environment was not found: $Python"
}

Push-Location $RepoRoot
try {
    & $Python -m fluent_automation.runtime.job_runner --job $Job
    exit $LASTEXITCODE
}
finally {
    Pop-Location
}
```

- [ ] **Step 7: Strengthen the architecture guard**

Update `test_single_launch_entry.py` to assert:

- application code does not invoke `fluent.exe` directly;
- no new PowerShell/CMD file except `run-ansys-job.ps1` is an Ansys execution entry;
- the wrapper invokes only `fluent_automation.runtime.job_runner`;
- the wrapper has no `-Command`, `Invoke-Expression`, `Start-Process`, or arbitrary executable parameter.

- [ ] **Step 8: Run runner, PowerShell syntax, and architecture tests**

```powershell
& .\.venv\Scripts\python.exe -m pytest tests\runtime\test_job_runner.py tests\runtime\test_single_launch_entry.py -q
$errors = $null
[System.Management.Automation.Language.Parser]::ParseFile((Resolve-Path '.\scripts\windows\run-ansys-job.ps1'), [ref]$null, [ref]$errors) | Out-Null
if ($errors.Count -ne 0) { $errors; exit 1 }
```

Expected: tests pass and PowerShell parser returns no errors.

- [ ] **Step 9: Review checkpoint; request persistent narrow permission**

Request a persistent approval prefix for the exact wrapper invocation:

```text
powershell -NoProfile -ExecutionPolicy Bypass -File <repo-root>\scripts\windows\run-ansys-job.ps1
```

Do not request persistent approval for generic Python or `powershell -Command`.

- [ ] **Step 10: Commit only after explicit approval**

Proposed commit:

```powershell
git add pyproject.toml src/fluent_automation/runtime/job_runner.py scripts/windows/run-ansys-job.ps1 tests/runtime/test_job_runner.py tests/runtime/test_single_launch_entry.py
git commit -m "feat: add trusted Ansys job runner"
```

---

### Task 8: Local Policy, Real Solver/Meshing Gates, and Documentation

**Files:**
- Create locally, do not commit: `config/ansys-runner.local.json`
- Create as ignored result: `examples/results/jobs/doctor-solver.json`
- Create as ignored result: `examples/results/jobs/doctor-meshing.json`
- Create as ignored result: `examples/results/jobs/steel-filling-regression.json`
- Create as ignored result: `examples/results/jobs/meshing-smoke.json`
- Modify: `docs/guides/fluent-local-launch-runbook.md`
- Modify: `README.md`
- Modify: `docs/README.md`

**Interfaces:**
- Consumes: the exact PowerShell runner from Task 7.
- Produces: validated local policy and four reproducible integration jobs.

- [ ] **Step 1: Create the local policy from the example**

Use resolved paths for this machine:

```json
{
  "schema_version": 1,
  "ansys_install_roots": ["<ansys-install-root>"],
  "input_roots": [
    "<repo-root>",
    "<allowed-input-root>"
  ],
  "output_root": "<results-root>",
  "max_concurrent_jobs": 1,
  "process_exit_grace_seconds": 15,
  "allow_owned_process_cleanup": true
}
```

Confirm `git status --ignored` reports it as ignored.

- [ ] **Step 2: Run the full unit and lint suite**

```powershell
& .\.venv\Scripts\python.exe -m pytest -q
& .\.venv\Scripts\python.exe -m ruff check .
git diff --check
```

Expected: all tests pass, ruff reports no violations, diff check exits `0`.

- [ ] **Step 3: Verify blocked sandbox classification without starting Fluent**

Run `python -m fluent_automation.runtime.job_runner --job <doctor-job>` directly in the normal restricted context, not through the trusted PowerShell wrapper. Expected sidecar result:

```json
{
  "ok": false,
  "failure_stage": "execution_environment_blocked"
}
```

Confirm no new Fluent or Cortex PID appears.

- [ ] **Step 4: Run Solver Level 2 through the trusted wrapper outside the sandbox**

Use `doctor-solver.json` and the exact wrapper. Expected: exit code `0`, `connected=true`, version `Ansys Fluent 2024 R1`, and an exit/process audit report.

- [ ] **Step 5: Run Meshing Level 2 through the trusted wrapper**

Use `doctor-meshing.json`. Expected: exit code `0`, mode `meshing`, connected version recorded, no owned residual process.

- [ ] **Step 6: Run the steel-filling regression job**

Use the validated baseline template and mesh. Require:

```text
initial maximum liquid VOF = 0
step 2 interface cell count > 0
step 2 liquid volume > initial volume
step 10 liquid volume > step 2 volume
acceptance.ok = true
```

Then run `steel_filling.reload_audit` as a separate registered job and require VOF model, two phases, inlet liquid VOF `1`, and readable field data.

- [ ] **Step 7: Run Meshing smoke round trip**

Use the validated steel mesh as input to `fluent_meshing.smoke`. Require a non-empty `artifacts/meshing-roundtrip.msh.h5`, successful mesh check, and no owned residual process.

- [ ] **Step 8: Verify user GUI process protection**

If a GUI Fluent session existed before the jobs, compare its PID and start time with every `process_audit.json`. Assert it appears only in the `before` snapshot and never in `terminated` or `killed`.

- [ ] **Step 9: Update documentation**

Document:

- why `%APPDATA%\Ansys` write access is required;
- why a blocked write is not a license failure;
- that Agent must never launch Ansys through ordinary shell execution;
- how to create a job file;
- how to call the fixed Runner;
- how to add a new registered workflow;
- how SpaceClaim and Workbench will attach through adapters;
- how to inspect `checkpoint.json`, `acceptance.json`, and `process_audit.json`.

- [ ] **Step 10: Run final verification**

```powershell
& .\.venv\Scripts\python.exe -m pytest -q
& .\.venv\Scripts\python.exe -m ruff check .
git diff --check
git status --short --ignored
```

Expected: all tests and lint pass; only intended source/docs changes are unignored; local policy and integration results are ignored.

- [ ] **Step 11: Present final diff and commit only after explicit approval**

Proposed final documentation commit if task commits were intentionally deferred:

```powershell
git add README.md docs/README.md docs/guides/fluent-local-launch-runbook.md docs/designs/2026-07-13-ansys-trusted-job-runner-design.md docs/plans/2026-07-13-ansys-trusted-job-runner.md
git commit -m "docs: define trusted local Ansys execution workflow"
```

Do not add `config/ansys-runner.local.json`, `examples/results`, Ansys logs, case/data, mesh outputs, or `fluenterror.log`.
