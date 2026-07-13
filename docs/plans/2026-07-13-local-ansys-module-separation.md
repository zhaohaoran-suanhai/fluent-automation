# Local Ansys Module Separation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将本机 Ansys 配置、启动、Runner、策略、权限探针和进程审计迁入纯平台模块 `fluent_automation.local_ansys`，同时把钢水物理流程迁入案例模块，并保持已经验证的外部接口和仿真行为不变。

**Architecture:** `local_ansys` 是不依赖任何工程案例的执行平台；`cases.steel_filling` 保存钢水工程语义；`workflow_catalog` 是唯一组合点；`cli.ansys_job` 是唯一应用 CLI。旧 `runtime.*` 和 `workflows.*` 路径在过渡期只重新导出新实现，不维护第二份逻辑。

**Tech Stack:** Python 3.11、ansys-fluent-core 0.37.0、psutil、python-dotenv、pytest、Ruff、PowerShell 5/7。

## Global Constraints

- 直接在当前 `preprocess` 分支工作，不创建 worktree。
- 未经用户明确同意，不执行 `git commit`、merge、push 或 PR。
- `scripts/windows/run-ansys-job.ps1` 的外部路径和唯一 `-Job` 参数保持不变。
- job JSON 七个顶层字段、workflow 名称、本机策略 JSON 和结果结构保持不变。
- `local_ansys` 不得导入 `cases`、`workflow_catalog` 或 `examples`。
- `local_ansys.runner.run_job()` 必须显式接收 `WorkflowRegistry`，不能自行构建案例注册表。
- `cases` 可以依赖 `local_ansys`，但不能直接启动进程、修改本机策略或清理其他会话。
- 只有 `local_ansys.launcher` 可以调用 `pyfluent.launch_fluent()` 和 `session.exit()`。
- 不修改许可证文件、许可证服务、Licensing Settings 或用户已有许可证环境。
- 不改变钢水入口 VOF、Hybrid Initialization、`fluid` 域 `liquid/mp=0` patch、`0.001 s` 时间步和 0/2/10 步验收。
- 不覆盖已有 `examples/results` 运行目录，不清理用户启动前已有的 GUI Ansys 进程。
- `fluenterror.log` 是用户文件，不修改、不删除、不加入提交范围。

---

## File Map

### New platform package

- `src/fluent_automation/local_ansys/__init__.py`：最小公共导出。
- `src/fluent_automation/local_ansys/config.py`：`FluentConfig` 与 `.env` 读取。
- `src/fluent_automation/local_ansys/errors.py`：启动和 Job 固定错误阶段。
- `src/fluent_automation/local_ansys/reports.py`：启动与 Job 报告。
- `src/fluent_automation/local_ansys/launcher.py`：唯一 PyFluent 启动和关闭实现。
- `src/fluent_automation/local_ansys/job_schema.py`：严格 Job Schema。
- `src/fluent_automation/local_ansys/policy.py`：本机路径和进程策略。
- `src/fluent_automation/local_ansys/environment.py`：运行目录写探针。
- `src/fluent_automation/local_ansys/processes.py`：进程快照、归属和清理。
- `src/fluent_automation/local_ansys/registry.py`：workflow 接口与严格注册表。
- `src/fluent_automation/local_ansys/runner.py`：与案例无关的受信 Job 编排。

### New diagnostics package

- `src/fluent_automation/local_ansys/diagnostics/__init__.py`：诊断包标记。
- `src/fluent_automation/local_ansys/diagnostics/preflight.py`：Level 0/1 静态检查。
- `src/fluent_automation/local_ansys/diagnostics/doctor.py`：Doctor 可调用函数与静态 CLI。
- `src/fluent_automation/local_ansys/diagnostics/fluent_meshing.py`：Meshing 读、查、写能力检查。
- `src/fluent_automation/local_ansys/diagnostics/registration.py`：三个平台诊断 workflow 的注册。

### New case package

- `src/fluent_automation/cases/__init__.py`：案例包标记。
- `src/fluent_automation/cases/steel_filling/__init__.py`：钢水包公共导出。
- `src/fluent_automation/cases/steel_filling/workflow.py`：钢水求解、验收与重载实现。
- `src/fluent_automation/cases/steel_filling/registration.py`：两个钢水 workflow 的注册。

### New composition package

- `src/fluent_automation/workflow_catalog.py`：唯一平台/案例组合点。
- `src/fluent_automation/cli/__init__.py`：CLI 包标记。
- `src/fluent_automation/cli/ansys_job.py`：固定策略和 catalog 的 CLI 组合入口。

### Compatibility files

- `src/fluent_automation/config.py`：重新导出 `local_ansys.config`。
- `src/fluent_automation/runtime/*.py`：重新导出或委托 `local_ansys`。
- `src/fluent_automation/workflows/meshing_smoke.py`：重新导出平台诊断实现。
- `src/fluent_automation/workflows/steel_filling.py`：重新导出案例实现。
- `src/fluent_automation/runtime/builtin_workflows.py`：只委托 `workflow_catalog.build_workflow_registry()`。

---

### Task 1: Add Architecture Boundaries Before Moving Code

**Files:**
- Create: `tests/architecture/test_local_ansys_boundaries.py`
- Modify: `tests/runtime/test_single_launch_entry.py`

**Interfaces:**
- Consumes: current source tree and Python AST.
- Produces: import-boundary tests used by every later task.

- [ ] **Step 1: Write a failing package-existence and dependency-boundary test**

```python
from __future__ import annotations

import ast
from pathlib import Path


def imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
    return modules


def test_local_ansys_package_exists_and_has_no_case_dependencies() -> None:
    root = Path("src/fluent_automation/local_ansys")
    assert root.is_dir()
    offenders: dict[str, list[str]] = {}
    for path in root.rglob("*.py"):
        forbidden = sorted(
            module
            for module in imported_modules(path)
            if module.startswith("fluent_automation.cases")
            or module == "fluent_automation.workflow_catalog"
        )
        if forbidden:
            offenders[path.as_posix()] = forbidden
    assert offenders == {}
```

- [ ] **Step 2: Add a failing test for the only direct PyFluent implementation**

Replace the existing allowed launcher path in `test_single_launch_entry.py`:

```python
allowed = Path("src/fluent_automation/local_ansys/launcher.py")
```

Add a second assertion for direct session exit:

```python
def test_only_local_ansys_launcher_closes_sessions() -> None:
    allowed = Path("src/fluent_automation/local_ansys/launcher.py")
    offenders = []
    for root in (Path("src"), Path("examples"), Path("scripts")):
        for path in root.rglob("*.py"):
            if path != allowed and ".exit()" in path.read_text(encoding="utf-8"):
                offenders.append(path.as_posix())
    assert offenders == []
```

- [ ] **Step 3: Run the tests and observe the intended failure**

Run:

```powershell
& .\.venv\Scripts\python.exe -m pytest `
  tests\architecture\test_local_ansys_boundaries.py `
  tests\runtime\test_single_launch_entry.py -q
```

Expected: failure because `local_ansys` and its launcher do not yet exist.

- [ ] **Step 4: Record the checkpoint without committing**

Run:

```powershell
git status --short
```

Expected: only the new architecture test and previously approved working-tree changes; do not commit.

---

### Task 2: Move Core Local Execution Infrastructure

**Files:**
- Create: `src/fluent_automation/local_ansys/__init__.py`
- Create: `src/fluent_automation/local_ansys/config.py`
- Create: `src/fluent_automation/local_ansys/errors.py`
- Create: `src/fluent_automation/local_ansys/reports.py`
- Create: `src/fluent_automation/local_ansys/launcher.py`
- Create: `src/fluent_automation/local_ansys/job_schema.py`
- Create: `src/fluent_automation/local_ansys/policy.py`
- Create: `src/fluent_automation/local_ansys/environment.py`
- Create: `src/fluent_automation/local_ansys/processes.py`
- Create: `src/fluent_automation/local_ansys/registry.py`
- Modify: `src/fluent_automation/config.py`
- Modify: `src/fluent_automation/runtime/errors.py`
- Modify: `src/fluent_automation/runtime/job_errors.py`
- Modify: `src/fluent_automation/runtime/reports.py`
- Modify: `src/fluent_automation/runtime/launcher.py`
- Modify: `src/fluent_automation/runtime/job_schema.py`
- Modify: `src/fluent_automation/runtime/policy.py`
- Modify: `src/fluent_automation/runtime/environment.py`
- Modify: `src/fluent_automation/runtime/processes.py`
- Modify: `src/fluent_automation/runtime/registry.py`
- Modify: relevant imports in `src/` and `tests/`
- Test: `tests/local_ansys/test_compatibility.py`

**Interfaces:**
- Consumes: current implementations under top-level `config.py` and `runtime/`.
- Produces: canonical imports under `fluent_automation.local_ansys` and one-way compatibility re-exports.

- [ ] **Step 1: Write failing canonical/compatibility identity tests**

```python
from fluent_automation.config import FluentConfig as OldFluentConfig
from fluent_automation.local_ansys.config import FluentConfig
from fluent_automation.local_ansys.registry import WorkflowRegistry
from fluent_automation.runtime.registry import WorkflowRegistry as OldWorkflowRegistry


def test_old_config_path_reexports_canonical_type() -> None:
    assert OldFluentConfig is FluentConfig


def test_old_registry_path_reexports_canonical_type() -> None:
    assert OldWorkflowRegistry is WorkflowRegistry
```

Also assert `LaunchReport`, `JobStage`, `AnsysJob`, `RunnerPolicy`, `ProcessRecord`, and
`WorkflowSpec` have identical old/new objects.

- [ ] **Step 2: Run the compatibility test and verify import failure**

Run:

```powershell
& .\.venv\Scripts\python.exe -m pytest tests\local_ansys\test_compatibility.py -q
```

Expected: collection fails because `fluent_automation.local_ansys` is missing.

- [ ] **Step 3: Move implementations into canonical files**

Create the new files by moving the current implementations without changing behavior. Consolidate the
contents of `runtime/errors.py` and `runtime/job_errors.py` into `local_ansys/errors.py` with these public
types:

```python
class LaunchStage(StrEnum): ...
class LaunchFailure: ...
def classify_launch_exception(exc: BaseException) -> LaunchFailure: ...
class FluentLaunchError(RuntimeError): ...
class JobStage(StrEnum): ...
class JobExecutionError(RuntimeError): ...
```

Update canonical imports so they only point inside `local_ansys`, for example:

```python
from fluent_automation.local_ansys.config import FluentConfig
from fluent_automation.local_ansys.errors import FluentLaunchError, JobStage
from fluent_automation.local_ansys.reports import LaunchReport
```

The only file importing `ansys.fluent.core` dynamically must be
`local_ansys/launcher.py`.

- [ ] **Step 4: Replace old implementation files with exact forwarding modules**

Example `src/fluent_automation/runtime/registry.py`:

```python
from fluent_automation.local_ansys.registry import (
    WorkflowContext,
    WorkflowRegistry,
    WorkflowResult,
    WorkflowSpec,
)

__all__ = ["WorkflowContext", "WorkflowRegistry", "WorkflowResult", "WorkflowSpec"]
```

Example `src/fluent_automation/config.py`:

```python
from fluent_automation.local_ansys.config import (
    DEFAULT_FLUENT_EXE,
    DEFAULT_FLUENT_VERSION,
    FluentConfig,
)

__all__ = ["DEFAULT_FLUENT_EXE", "DEFAULT_FLUENT_VERSION", "FluentConfig"]
```

Use the same explicit `__all__` pattern for every compatibility module. `runtime/job_errors.py` and
`runtime/errors.py` both re-export their respective names from the single canonical `local_ansys.errors`.

- [ ] **Step 5: Define the minimal platform public surface**

`local_ansys/__init__.py`:

```python
from fluent_automation.local_ansys.config import FluentConfig
from fluent_automation.local_ansys.registry import (
    WorkflowRegistry,
    WorkflowResult,
    WorkflowSpec,
)

__all__ = ["FluentConfig", "WorkflowRegistry", "WorkflowResult", "WorkflowSpec"]
```

Do not export internal probe or process-cleanup helpers from the package root.

- [ ] **Step 6: Run focused infrastructure tests**

Run:

```powershell
& .\.venv\Scripts\python.exe -m pytest `
  tests\test_config.py `
  tests\runtime\test_launcher.py `
  tests\runtime\test_job_schema.py `
  tests\runtime\test_policy.py `
  tests\runtime\test_environment.py `
  tests\runtime\test_processes.py `
  tests\local_ansys\test_compatibility.py -q
```

Expected: all pass; old/new identity assertions prove there is one implementation.

- [ ] **Step 7: Run Ruff and the architecture gate**

Run:

```powershell
& .\.venv\Scripts\python.exe -m ruff check `
  src\fluent_automation\local_ansys `
  src\fluent_automation\runtime `
  src\fluent_automation\config.py `
  tests\local_ansys
& .\.venv\Scripts\python.exe -m pytest `
  tests\architecture\test_local_ansys_boundaries.py `
  tests\runtime\test_single_launch_entry.py -q
```

Expected: clean; only the canonical launcher contains direct PyFluent/exit implementation.

- [ ] **Step 8: Review checkpoint; do not commit without approval**

Show `git diff --stat`, focused test output, and compatibility identities to the user. Do not commit.

---

### Task 3: Move Platform Diagnostics Out of Engineering Workflows

**Files:**
- Create: `src/fluent_automation/local_ansys/diagnostics/__init__.py`
- Create: `src/fluent_automation/local_ansys/diagnostics/preflight.py`
- Create: `src/fluent_automation/local_ansys/diagnostics/doctor.py`
- Create: `src/fluent_automation/local_ansys/diagnostics/fluent_meshing.py`
- Create: `src/fluent_automation/local_ansys/diagnostics/registration.py`
- Modify: `src/fluent_automation/runtime/preflight.py`
- Modify: `src/fluent_automation/runtime/doctor.py`
- Modify: `src/fluent_automation/workflows/meshing_smoke.py`
- Modify: `src/fluent_automation/runtime/builtin_workflows.py`
- Modify: `tests/runtime/test_doctor.py`
- Modify: `tests/workflows/test_meshing_smoke.py`
- Create: `tests/local_ansys/diagnostics/test_registration.py`

**Interfaces:**
- Consumes: `FluentConfig`, launcher, registry and reports from Task 2.
- Produces: `register_diagnostic_workflows(registry: WorkflowRegistry) -> None`.

- [ ] **Step 1: Write a failing diagnostics registration test**

```python
from fluent_automation.local_ansys.diagnostics.registration import (
    register_diagnostic_workflows,
)
from fluent_automation.local_ansys.registry import WorkflowRegistry


def test_register_diagnostic_workflows_adds_only_platform_checks() -> None:
    registry = WorkflowRegistry()
    register_diagnostic_workflows(registry)
    assert registry.names == (
        "doctor.meshing",
        "doctor.solver",
        "fluent_meshing.smoke",
    )
```

- [ ] **Step 2: Run the test and verify import failure**

```powershell
& .\.venv\Scripts\python.exe -m pytest `
  tests\local_ansys\diagnostics\test_registration.py -q
```

Expected: collection fails because the diagnostics package is missing.

- [ ] **Step 3: Move preflight, Doctor and Meshing smoke implementations**

Move code without changing arguments or acceptance fields:

```python
def run_doctor(
    *,
    config: FluentConfig,
    mode: str,
    level: int,
    cwd: Path,
    environ: MutableMapping[str, str] | None = None,
    launch_function: Callable[..., Any] | None = None,
    report_path: Path | None = None,
) -> dict[str, object]: ...

def run_meshing_smoke(
    input_mesh: Path,
    output_mesh: Path,
    report_path: Path,
) -> dict[str, object]: ...
```

The Meshing command remains `session.tui.mesh.check_mesh()`. Any read/check/write error remains wrapped
as `JobExecutionError(JobStage.MESH_OR_GEOMETRY, ...)`.

- [ ] **Step 4: Implement diagnostic registration**

`registration.py` must expose:

```python
def register_diagnostic_workflows(registry: WorkflowRegistry) -> None:
    registry.register(
        WorkflowSpec(
            name="doctor.solver",
            application="fluent",
            mode="solver",
            input_fields=frozenset(),
            parameter_fields=frozenset({"level"}),
            handler=run_solver_doctor,
            validator=validate_doctor_job,
        )
    )
    registry.register(
        WorkflowSpec(
            name="doctor.meshing",
            application="fluent",
            mode="meshing",
            input_fields=frozenset(),
            parameter_fields=frozenset({"level"}),
            handler=run_meshing_doctor,
            validator=validate_doctor_job,
        )
    )
    registry.register(
        WorkflowSpec(
            name="fluent_meshing.smoke",
            application="fluent",
            mode="meshing",
            input_fields=frozenset({"mesh"}),
            parameter_fields=frozenset(),
            handler=run_fluent_meshing_smoke,
            validator=validate_meshing_smoke_job,
        )
    )
```

Move the current adapter bodies and validators from `runtime/builtin_workflows.py` into this file.

- [ ] **Step 5: Replace old paths with forwarding modules**

`runtime/doctor.py` and `runtime/preflight.py` re-export `run_doctor`/`run_preflight` and delegate their
`main()` functions. `workflows/meshing_smoke.py` explicitly re-exports `run_meshing_smoke`.

Do not leave launch calls or TUI operations in forwarding modules.

- [ ] **Step 6: Make the temporary builtin registry use diagnostic registration**

Until the final catalog task, `build_builtin_registry()` starts with:

```python
registry = WorkflowRegistry()
register_diagnostic_workflows(registry)
```

It may still register the current steel workflow temporarily, but must not duplicate the three diagnostic
specifications.

- [ ] **Step 7: Run diagnostic and compatibility tests**

```powershell
& .\.venv\Scripts\python.exe -m pytest `
  tests\runtime\test_doctor.py `
  tests\workflows\test_meshing_smoke.py `
  tests\local_ansys\diagnostics\test_registration.py `
  tests\runtime\test_registry.py -q
```

Expected: all pass; registration contains exactly three platform workflows before case composition.

- [ ] **Step 8: Run architecture and lint checks**

```powershell
& .\.venv\Scripts\python.exe -m pytest `
  tests\architecture\test_local_ansys_boundaries.py `
  tests\runtime\test_single_launch_entry.py -q
& .\.venv\Scripts\python.exe -m ruff check .
```

Expected: clean.

- [ ] **Step 9: Review checkpoint; do not commit without approval**

Show the new diagnostics package and focused test results. Do not commit.

---

### Task 4: Move Steel Filling Into a Case Package

**Files:**
- Create: `src/fluent_automation/cases/__init__.py`
- Create: `src/fluent_automation/cases/steel_filling/__init__.py`
- Create: `src/fluent_automation/cases/steel_filling/workflow.py`
- Create: `src/fluent_automation/cases/steel_filling/registration.py`
- Modify: `src/fluent_automation/workflows/steel_filling.py`
- Modify: `src/fluent_automation/runtime/builtin_workflows.py`
- Modify: `examples/steel_filling_001/run_solver.py`
- Modify: `examples/steel_filling_001/inspect_solver_result.py`
- Modify: `tests/test_steel_filling_solver_workflow.py`
- Modify: `tests/workflows/test_steel_filling_audit.py`
- Create: `tests/cases/steel_filling/test_registration.py`

**Interfaces:**
- Consumes: launcher and registry types from `local_ansys`.
- Produces: `register_steel_filling_workflows(registry: WorkflowRegistry) -> None`.

- [ ] **Step 1: Write failing case-boundary and registration tests**

```python
from fluent_automation.cases.steel_filling.registration import (
    register_steel_filling_workflows,
)
from fluent_automation.local_ansys.registry import WorkflowRegistry


def test_register_steel_filling_workflows_adds_only_case_workflows() -> None:
    registry = WorkflowRegistry()
    register_steel_filling_workflows(registry)
    assert registry.names == (
        "steel_filling.reload_audit",
        "steel_filling.solve",
    )
```

Add compatibility identity:

```python
from fluent_automation.cases.steel_filling.workflow import summarize_vof
from fluent_automation.workflows.steel_filling import summarize_vof as old_summarize

assert old_summarize is summarize_vof
```

- [ ] **Step 2: Run tests and verify import failure**

```powershell
& .\.venv\Scripts\python.exe -m pytest `
  tests\cases\steel_filling\test_registration.py `
  tests\test_steel_filling_solver_workflow.py `
  tests\workflows\test_steel_filling_audit.py -q
```

Expected: missing `fluent_automation.cases` import.

- [ ] **Step 3: Move the steel workflow without changing physics**

Move the current implementation into `cases/steel_filling/workflow.py`. Preserve these exact calls and
gates:

```python
session.tui.file.read_case(template_case.as_posix())
session.tui.file.replace_mesh(mesh.as_posix())
session.tui.mesh.check()
session.tui.solve.initialize.hyb_initialization()
patch_empty_fluid_domain(session)
session.tui.solve.dual_time_iterate(2, iterations)
session.tui.solve.dual_time_iterate(8, iterations)
```

`patch_empty_fluid_domain()` remains:

```python
session.solution.initialization.patch.calculate_patch(
    domain="liquid",
    cell_zones=["fluid"],
    registers=[],
    variable="mp",
    reference_frame="Relative to Cell Zone",
    use_custom_field_function=False,
    custom_field_function_name="",
    value=0.0,
)
```

The time step remains `0.001`, inlet liquid VOF remains exactly `1`, and acceptance field names remain
unchanged.

- [ ] **Step 4: Implement case registration**

Expose two adapters and register exactly:

```python
def register_steel_filling_workflows(registry: WorkflowRegistry) -> None:
    registry.register(
        WorkflowSpec(
            name="steel_filling.solve",
            application="fluent",
            mode="solver",
            input_fields=frozenset({"template_case", "mesh"}),
            parameter_fields=frozenset({"iterations"}),
            handler=run_steel_filling_solve,
            validator=validate_steel_solve_job,
        )
    )
    registry.register(
        WorkflowSpec(
            name="steel_filling.reload_audit",
            application="fluent",
            mode="solver",
            input_fields=frozenset({"case_data"}),
            parameter_fields=frozenset(),
            handler=run_steel_filling_reload_audit,
            validator=validate_steel_audit_job,
        )
    )
```

Move the current adapter bodies and validators from `runtime/builtin_workflows.py`; the case registration
module may import `local_ansys.registry` but no platform module imports this file.

- [ ] **Step 5: Replace the old workflow module with explicit re-exports**

`workflows/steel_filling.py` contains imports and `__all__` only. Include every symbol used by example CLIs
and tests:

```python
from fluent_automation.cases.steel_filling.workflow import (
    acceptance_from_snapshots,
    audit_steel_filling_result,
    capture_fluid_vof_snapshot,
    patch_empty_fluid_domain,
    reload_audit_acceptance,
    run_steel_filling_solver,
    solver_artifact_paths,
    summarize_vof,
    validate_steel_filling_inputs,
)
```

- [ ] **Step 6: Point example CLIs at the canonical case path**

Replace imports with:

```python
from fluent_automation.cases.steel_filling.workflow import (
    audit_steel_filling_result,
)
```

and:

```python
from fluent_automation.cases.steel_filling.workflow import run_steel_filling_solver
```

No example CLI may import launcher, process or policy modules.

- [ ] **Step 7: Make temporary builtin registry call both registration functions**

```python
def build_builtin_registry() -> WorkflowRegistry:
    registry = WorkflowRegistry()
    register_diagnostic_workflows(registry)
    register_steel_filling_workflows(registry)
    return registry
```

This is the last task in which the compatibility `builtin_workflows` knows both packages.

- [ ] **Step 8: Run physics, audit and registration tests**

```powershell
& .\.venv\Scripts\python.exe -m pytest `
  tests\test_steel_filling_solver_workflow.py `
  tests\workflows\test_steel_filling_audit.py `
  tests\cases\steel_filling\test_registration.py `
  tests\runtime\test_registry.py -q
```

Expected: all VOF assertions and strict reload gates pass unchanged.

- [ ] **Step 9: Run dependency-boundary checks**

```powershell
& .\.venv\Scripts\python.exe -m pytest `
  tests\architecture\test_local_ansys_boundaries.py -q
& .\.venv\Scripts\python.exe -m ruff check .
```

Expected: `local_ansys` has no case imports.

- [ ] **Step 10: Review checkpoint; do not commit without approval**

Show the steel case package, unchanged physical tests and import graph. Do not commit.

---

### Task 5: Make Runner Registry-Injection-Only

**Files:**
- Create: `src/fluent_automation/local_ansys/runner.py`
- Modify: `src/fluent_automation/runtime/job_runner.py`
- Modify: `tests/runtime/test_job_runner.py`
- Create: `tests/local_ansys/test_runner_boundaries.py`

**Interfaces:**
- Consumes: `AnsysJob`, `RunnerPolicy`, process helpers and `WorkflowRegistry` from `local_ansys`.
- Produces: `run_job(job_path: Path, policy_path: Path, registry: WorkflowRegistry) -> int`.

- [ ] **Step 1: Change tests to require an injected registry**

Canonical import:

```python
from fluent_automation.local_ansys.runner import run_job, runner_lock
```

Every test call must pass `registry=make_registry(called)` explicitly. Add:

```python
import inspect


def test_run_job_requires_registry() -> None:
    parameter = inspect.signature(run_job).parameters["registry"]
    assert parameter.default is inspect.Parameter.empty
```

- [ ] **Step 2: Add a failing static dependency test**

```python
from pathlib import Path


def test_runner_does_not_import_catalog_or_cases() -> None:
    source = Path("src/fluent_automation/local_ansys/runner.py").read_text(
        encoding="utf-8"
    )
    assert "workflow_catalog" not in source
    assert "fluent_automation.cases" not in source
    assert "build_builtin_registry" not in source
```

- [ ] **Step 3: Run tests and verify canonical runner is missing**

```powershell
& .\.venv\Scripts\python.exe -m pytest `
  tests\runtime\test_job_runner.py `
  tests\local_ansys\test_runner_boundaries.py -q
```

Expected: import failure or signature failure.

- [ ] **Step 4: Move Runner implementation and require registry**

Canonical signature:

```python
def run_job(
    job_path: Path,
    policy_path: Path,
    registry: WorkflowRegistry,
) -> int:
```

Delete this behavior from the implementation:

```python
active_registry = registry or build_builtin_registry()
```

Resolve directly:

```python
spec = registry.resolve(job)
```

Move `_write_json_atomic`, `runner_lock`, validation, probes, process audit and failure reporting unchanged.
Do not add a CLI `main()` to the canonical Runner; CLI composition belongs to Task 6.

- [ ] **Step 5: Keep a temporary compatibility wrapper**

Until Task 6 creates the application CLI, `runtime/job_runner.py` explicitly re-exports `run_job` and
`runner_lock`. Its temporary `main()` may construct the compatibility builtin registry, but canonical
`local_ansys.runner` must remain case-free. Task 6 removes that temporary composition.

- [ ] **Step 6: Run Runner, policy and process tests**

```powershell
& .\.venv\Scripts\python.exe -m pytest `
  tests\runtime\test_job_runner.py `
  tests\local_ansys\test_runner_boundaries.py `
  tests\runtime\test_policy.py `
  tests\runtime\test_environment.py `
  tests\runtime\test_processes.py -q
```

Expected: all pass.

- [ ] **Step 7: Run architecture and lint checks**

```powershell
& .\.venv\Scripts\python.exe -m pytest `
  tests\architecture\test_local_ansys_boundaries.py -q
& .\.venv\Scripts\python.exe -m ruff check .
```

Expected: Runner has no catalog or case dependency.

- [ ] **Step 8: Review checkpoint; do not commit without approval**

Show the required signature and passing orchestration tests. Do not commit.

---

### Task 6: Add the Single Composition Root and Stable CLI

**Files:**
- Create: `src/fluent_automation/workflow_catalog.py`
- Create: `src/fluent_automation/cli/__init__.py`
- Create: `src/fluent_automation/cli/ansys_job.py`
- Modify: `src/fluent_automation/runtime/builtin_workflows.py`
- Modify: `src/fluent_automation/runtime/job_runner.py`
- Modify: `scripts/windows/run-ansys-job.ps1`
- Modify: `pyproject.toml`
- Modify: `tests/runtime/test_registry.py`
- Modify: `tests/runtime/test_single_launch_entry.py`
- Create: `tests/test_workflow_catalog.py`
- Create: `tests/cli/test_ansys_job.py`

**Interfaces:**
- Consumes: diagnostic and steel registration functions, canonical Runner.
- Produces: `build_workflow_registry() -> WorkflowRegistry` and `main(argv: Sequence[str] | None = None) -> int`.

- [ ] **Step 1: Write a failing catalog composition test**

```python
from fluent_automation.workflow_catalog import build_workflow_registry


def test_catalog_contains_platform_and_case_workflows() -> None:
    registry = build_workflow_registry()
    assert registry.names == (
        "doctor.meshing",
        "doctor.solver",
        "fluent_meshing.smoke",
        "steel_filling.reload_audit",
        "steel_filling.solve",
    )
```

- [ ] **Step 2: Write a failing CLI injection test**

```python
from pathlib import Path

from fluent_automation.cli import ansys_job


def test_cli_builds_catalog_and_injects_it(monkeypatch, tmp_path: Path) -> None:
    registry = object()
    captured = {}
    monkeypatch.setattr(ansys_job, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(ansys_job, "build_workflow_registry", lambda: registry)

    def fake_run(job_path, policy_path, injected_registry):
        captured.update(
            job_path=job_path,
            policy_path=policy_path,
            registry=injected_registry,
        )
        return 0

    monkeypatch.setattr(ansys_job, "run_job", fake_run)
    code = ansys_job.main(["--job", str(tmp_path / "job.json")])
    assert code == 0
    assert captured["registry"] is registry
    assert captured["policy_path"] == tmp_path / "config" / "ansys-runner.local.json"
```

- [ ] **Step 3: Run tests and verify imports fail**

```powershell
& .\.venv\Scripts\python.exe -m pytest `
  tests\test_workflow_catalog.py `
  tests\cli\test_ansys_job.py -q
```

Expected: missing catalog/CLI modules.

- [ ] **Step 4: Implement the only workflow composition root**

`workflow_catalog.py`:

```python
from fluent_automation.cases.steel_filling.registration import (
    register_steel_filling_workflows,
)
from fluent_automation.local_ansys.diagnostics.registration import (
    register_diagnostic_workflows,
)
from fluent_automation.local_ansys.registry import WorkflowRegistry


def build_workflow_registry() -> WorkflowRegistry:
    registry = WorkflowRegistry()
    register_diagnostic_workflows(registry)
    register_steel_filling_workflows(registry)
    return registry
```

- [ ] **Step 5: Implement the CLI composition entry**

`cli/ansys_job.py`:

```python
from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from fluent_automation.local_ansys.runner import run_job
from fluent_automation.workflow_catalog import build_workflow_registry

REPO_ROOT = Path(__file__).resolve().parents[3]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run one trusted local Ansys job.")
    parser.add_argument("--job", type=Path, required=True)
    args = parser.parse_args(argv)
    return run_job(
        args.job,
        REPO_ROOT / "config" / "ansys-runner.local.json",
        build_workflow_registry(),
    )


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 6: Convert old composition modules into compatibility shims**

`runtime/builtin_workflows.py`:

```python
from fluent_automation.workflow_catalog import build_workflow_registry


def build_builtin_registry():
    return build_workflow_registry()


__all__ = ["build_builtin_registry"]
```

`runtime/job_runner.py`:

```python
from fluent_automation.cli.ansys_job import main
from fluent_automation.local_ansys.runner import run_job, runner_lock

__all__ = ["main", "run_job", "runner_lock"]


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 7: Switch internal entry targets without changing external commands**

PowerShell line becomes:

```powershell
& $Python -m fluent_automation.cli.ansys_job --job $Job
```

`pyproject.toml` becomes:

```toml
ansys-job-runner = "fluent_automation.cli.ansys_job:main"
```

The script path and console command name remain unchanged.

- [ ] **Step 8: Update architecture guards for the new entry**

Assert the wrapper contains only `fluent_automation.cli.ansys_job`, does not contain
`fluent_automation.runtime.job_runner`, and still rejects `-Command`, `Invoke-Expression`,
`Start-Process`, arbitrary executable parameters and `fluent.exe`.

- [ ] **Step 9: Run catalog, CLI, Runner and architecture tests**

```powershell
& .\.venv\Scripts\python.exe -m pytest `
  tests\test_workflow_catalog.py `
  tests\cli\test_ansys_job.py `
  tests\runtime\test_registry.py `
  tests\runtime\test_job_runner.py `
  tests\runtime\test_single_launch_entry.py `
  tests\architecture\test_local_ansys_boundaries.py -q
```

Expected: all pass.

- [ ] **Step 10: Parse the PowerShell entry**

```powershell
$errors = $null
[System.Management.Automation.Language.Parser]::ParseFile(
  (Resolve-Path '.\scripts\windows\run-ansys-job.ps1'),
  [ref]$null,
  [ref]$errors
) | Out-Null
if ($errors.Count -ne 0) { $errors; exit 1 }
```

Expected: exit `0`, no parser errors.

- [ ] **Step 11: Review checkpoint; do not commit without approval**

Show the exact unchanged external command and new internal dependency graph. Do not commit.

---

### Task 7: Enforce Compatibility Shims and Remove Duplicate Implementations

**Files:**
- Create: `tests/architecture/test_compatibility_shims.py`
- Modify: all files under `src/fluent_automation/runtime/` that were migrated
- Modify: `src/fluent_automation/workflows/meshing_smoke.py`
- Modify: `src/fluent_automation/workflows/steel_filling.py`

**Interfaces:**
- Consumes: canonical platform, diagnostics and case packages.
- Produces: enforceable guarantee that old paths contain no second implementation.

- [ ] **Step 1: Write a failing shim-content test**

```python
from pathlib import Path


MIGRATED_RUNTIME_FILES = (
    "errors.py",
    "job_errors.py",
    "reports.py",
    "launcher.py",
    "job_schema.py",
    "policy.py",
    "environment.py",
    "processes.py",
    "registry.py",
    "preflight.py",
    "doctor.py",
    "job_runner.py",
    "builtin_workflows.py",
)


def test_runtime_compatibility_files_contain_no_implementation_tokens() -> None:
    forbidden = (
        "class RunnerPolicy",
        "class WorkflowRegistry",
        "def launch_fluent_session",
        "def capture_ansys_processes",
        "def probe_runtime_directories",
        "def run_job(",
        "pyfluent.launch_fluent",
        "psutil.process_iter",
    )
    offenders = {}
    for name in MIGRATED_RUNTIME_FILES:
        path = Path("src/fluent_automation/runtime") / name
        matches = [token for token in forbidden if token in path.read_text(encoding="utf-8")]
        if matches:
            offenders[path.as_posix()] = matches
    assert offenders == {}
```

- [ ] **Step 2: Add compatibility import tests for public symbols**

For each old path used by repository code, assert identity with the new canonical symbol. Include
`FluentConfig`, `launch_fluent_session`, `run_doctor`, `run_meshing_smoke`, `run_steel_filling_solver`,
`AnsysJob`, `RunnerPolicy`, `WorkflowRegistry`, `run_job`, and `runner_lock`.

- [ ] **Step 3: Run tests and inspect any duplicate implementation failures**

```powershell
& .\.venv\Scripts\python.exe -m pytest `
  tests\architecture\test_compatibility_shims.py `
  tests\local_ansys\test_compatibility.py -q
```

Expected: failures identify any old file still containing implementation.

- [ ] **Step 4: Reduce every migrated file to imports, `__all__`, and optional CLI delegation**

Do not use wildcard imports. Every shim explicitly lists public symbols. Files with module execution support
may contain only:

```python
if __name__ == "__main__":
    raise SystemExit(main())
```

No shim may import `cases` except `runtime/builtin_workflows.py`, which imports only the neutral catalog
function and contains no case name.

- [ ] **Step 5: Run the full static architecture suite**

```powershell
& .\.venv\Scripts\python.exe -m pytest `
  tests\architecture `
  tests\runtime\test_single_launch_entry.py `
  tests\local_ansys\test_compatibility.py -q
& .\.venv\Scripts\python.exe -m ruff check .
```

Expected: all pass; no duplicate implementation tokens.

- [ ] **Step 6: Review checkpoint; do not commit without approval**

Show shim sizes and architecture results. Do not commit.

---

### Task 8: Update Documentation to the Canonical Module Boundary

**Files:**
- Modify: `README.md`
- Modify: `docs/README.md`
- Modify: `docs/guides/ansys-trusted-job-runner.md`
- Modify: `docs/guides/fluent-local-launch-runbook.md`
- Modify: `examples/steel_filling_001/README.md`
- Preserve: historical files under `docs/plans/` and prior design documents

**Interfaces:**
- Consumes: final module paths and unchanged external commands.
- Produces: operator and developer documentation with one unambiguous dependency model.

- [ ] **Step 1: Add a documentation consistency test**

Create `tests/architecture/test_documented_entry.py`:

```python
from pathlib import Path


def test_current_guides_use_canonical_module_and_single_entry() -> None:
    current_docs = (
        Path("README.md"),
        Path("docs/guides/ansys-trusted-job-runner.md"),
        Path("docs/guides/fluent-local-launch-runbook.md"),
    )
    combined = "\n".join(path.read_text(encoding="utf-8") for path in current_docs)
    assert "fluent_automation.local_ansys" in combined
    assert "fluent_automation.cli.ansys_job" in combined
    assert "scripts/windows/run-ansys-job.ps1" in combined
    assert "scripts/windows/fluent-doctor.ps1" not in combined
```

- [ ] **Step 2: Run the documentation test and verify it fails**

```powershell
& .\.venv\Scripts\python.exe -m pytest `
  tests\architecture\test_documented_entry.py -q
```

Expected: failure because current guides still describe `runtime` as canonical.

- [ ] **Step 3: Update the root README**

Document:

- `local_ansys/` as pure local execution platform;
- `cases/` as engineering scenarios;
- `workflow_catalog.py` as the only composition root;
- `cli.ansys_job` as internal CLI;
- unchanged PowerShell command as the only external host entry;
- compatibility `runtime` as deprecated internal transition layer, not a place for new code.

- [ ] **Step 4: Update the trusted Runner guide**

Replace developer instructions so new platform features go to `local_ansys`, new case physics goes to
`cases/<case_name>`, and only registration functions enter `workflow_catalog`. Include the dependency rule:

```text
local_ansys <- cases
local_ansys + cases <- workflow_catalog <- cli
```

Explicitly forbid new code in compatibility shims.

- [ ] **Step 5: Update launch and steel guides**

The launch guide points to `local_ansys.launcher` and `local_ansys.runner`. The steel README points to
`cases.steel_filling` and states that platform code contains no steel physics.

Do not rewrite historical implementation plans; add a note in current guides that historical paths describe
the repository at the time they were written.

- [ ] **Step 6: Run documentation and link-oriented checks**

```powershell
& .\.venv\Scripts\python.exe -m pytest `
  tests\architecture\test_documented_entry.py -q
rg -n "scripts/windows/fluent-doctor.ps1|runtime\.builtin_workflows.*注册" `
  README.md docs\guides examples\steel_filling_001\README.md
```

Expected: test passes; `rg` returns no obsolete current-guide instructions.

- [ ] **Step 7: Review checkpoint; do not commit without approval**

Show the updated architecture section and the current-guide scan. Do not commit.

---

### Task 9: Full Static Verification

**Files:**
- Verify only; fix failures in their owning canonical modules or tests.

**Interfaces:**
- Consumes: Tasks 1–8.
- Produces: a statically verified refactor before any real Ansys launch.

- [ ] **Step 1: Run the complete test suite**

```powershell
& .\.venv\Scripts\python.exe -m pytest -q
```

Expected: all tests pass with zero failures.

- [ ] **Step 2: Run the complete lint suite**

```powershell
& .\.venv\Scripts\python.exe -m ruff check .
```

Expected: `All checks passed!`

- [ ] **Step 3: Check whitespace and patch integrity**

```powershell
git diff --check
```

Expected: exit `0`; CRLF conversion warnings are acceptable, whitespace errors are not.

- [ ] **Step 4: Parse the only PowerShell entry**

```powershell
$errors = $null
[System.Management.Automation.Language.Parser]::ParseFile(
  (Resolve-Path '.\scripts\windows\run-ansys-job.ps1'),
  [ref]$null,
  [ref]$errors
) | Out-Null
if ($errors.Count -ne 0) { $errors; exit 1 }
```

Expected: no errors.

- [ ] **Step 5: Inspect the final dependency graph**

```powershell
rg -n "fluent_automation\.cases|workflow_catalog" `
  src\fluent_automation\local_ansys
rg -n "pyfluent\.launch_fluent|\.exit\(\)" `
  src examples scripts
```

Expected: first command returns no matches; second reports direct calls only in
`local_ansys/launcher.py`.

- [ ] **Step 6: Inspect the working tree without committing**

```powershell
git status --short
git diff --stat
```

Confirm `fluenterror.log` remains unrelated and unmodified. Do not commit.

---

### Task 10: Real Host Regression Through the Unchanged Entry

**Files:**
- Create locally, ignored: fresh job JSON files under `examples/results/jobs/`.
- Produce locally, ignored: fresh append-only runs under `examples/results/trusted_jobs/`.
- Do not modify source files during successful runs.

**Interfaces:**
- Consumes: unchanged `scripts/windows/run-ansys-job.ps1` and local policy.
- Produces: real Solver, Meshing and steel evidence from the refactored module graph.

- [ ] **Step 1: Verify the restricted-context gate before starting Fluent**

Create a Doctor job with a unique non-existing output directory, then run directly in the restricted context:

```powershell
& .\.venv\Scripts\python.exe -m fluent_automation.cli.ansys_job `
  --job .\examples\results\jobs\doctor-solver-refactor.json
```

Expected: exit `1`, sidecar `failure_stage=execution_environment_blocked`, no new Ansys PID.

- [ ] **Step 2: Run Solver Doctor through the unchanged PowerShell path**

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File `
  .\scripts\windows\run-ansys-job.ps1 `
  -Job .\examples\results\jobs\doctor-solver-refactor.json
```

Expected: `connected=true`, reported version `Ansys Fluent 2024 R1`, exit confirmed, no remaining owned PID.

- [ ] **Step 3: Run Meshing round-trip through the same entry**

Use the validated steel `.msh.h5` and a fresh `fluent_meshing.smoke` output directory.

Expected: `mesh.check_mesh()` completes, output `.msh.h5` exists and is non-empty, no remaining owned PID.

- [ ] **Step 4: Run the steel 0/2/10-step regression**

Use the validated template case and steel mesh. Expected hard gates:

```text
initial maximum liquid VOF = 0
step 2 interface cells > 0
step 2 liquid volume > 0
step 10 liquid volume > step 2 liquid volume
inlet liquid VOF = 1
```

Do not accept a run based only on exit code.

- [ ] **Step 5: Run strict reload audit in a fresh Solver session**

Point `steel_filling.reload_audit` at the new step-10 case. Expected:

```text
vof_model_enabled = true
two_phases = true
inlet_liquid_vof_is_one = true
liquid_vof_field_readable = true
remaining_pids = []
```

The known invalid `l_height/height` template report warning remains non-fatal and documented.

- [ ] **Step 6: Confirm the user GUI was preserved**

Compare pre-run GUI Fluent/Cortex PIDs with post-run processes and process audits. Existing user PIDs must
remain; only new owned PIDs may be cleaned.

- [ ] **Step 7: Re-run final static verification after real runs**

```powershell
& .\.venv\Scripts\python.exe -m pytest -q
& .\.venv\Scripts\python.exe -m ruff check .
git diff --check
```

Expected: all pass.

- [ ] **Step 8: Final review and integration decision**

Report:

- canonical module paths;
- compatibility shims retained;
- static verification counts;
- Solver/Meshing/steel/reload acceptance values;
- process preservation evidence;
- complete `git status --short` scope.

Do not commit until the user explicitly authorizes a specific commit scope and message.
