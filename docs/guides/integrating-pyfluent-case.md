# 将 PyFluent 算例接入受信 Ansys 工作流

## 1. 本指南解决什么问题

本指南用于把一个已有或准备编写的 PyFluent Solver/Fluent Meshing 脚本接入本仓库，最终得到：

- 可测试的工程 workflow；
- 严格注册的 job 接口；
- 唯一且稳定的本机 Ansys 启动路线；
- 标准化的 checkpoint、acceptance、launch report 和进程审计；
- 能由新 AI 会话或人工开发者重复执行的最小闭环和物理验收流程。

这里的“接入”不是让 Runner 执行任意 `.py` 文件。正确做法是把脚本拆成
`fluent_automation.cases.<case_name>` 中的可调用函数，再注册成 `WorkflowSpec`，最后通过
job JSON 和固定 PowerShell 入口执行。

首次进入仓库时先读根目录 [`AGENTS.md`](../../AGENTS.md)。启动与权限故障见
[`fluent-local-launch-runbook.md`](fluent-local-launch-runbook.md)，job、策略和产物协议见
[`ansys-trusted-job-runner.md`](ansys-trusted-job-runner.md)，本机结果目录的职责、保留和清理
规则见 [`examples/results/README.md`](../../examples/results/README.md)。

## 2. 必须保持的架构边界

```text
fluent_automation.local_ansys <- fluent_automation.cases
local_ansys + cases <- fluent_automation.workflow_catalog <- fluent_automation.cli
```

各层职责如下：

| 位置 | 负责 | 不负责 |
|---|---|---|
| `local_ansys` | 本机配置、启动、权限探针、Runner、进程归属、通用诊断 | 具体材料、边界值、网格尺寸、物理验收 |
| `cases/<case_name>` | 输入角色、几何/网格/物理设置、求解顺序、硬验收 | 修改许可服务、任意进程清理、建立第二个启动器 |
| `workflow_catalog.py` | 调用注册函数，组成完整目录 | 实现求解或启动 Fluent |
| `cli/ansys_job.py` | 将目录注入 Runner | 解析任意代码或工程参数 |
| `scripts/windows/run-ansys-job.ps1` | 唯一宿主包装入口 | 实现工程逻辑或许可证切换 |

仓库不保留旧导入路径兼容包。只有 `fluent_automation.local_ansys.launcher` 可以直接调用
`pyfluent.launch_fluent()` 和 `session.exit()`。

## 3. 接入前先判断算例是否已经定义清楚

不要先写 Fluent API。先写一张角色表，至少回答：

| 问题 | 必须明确的内容 |
|---|---|
| 求解对象 | 内流、外流、多相、传热、结构耦合或其他 |
| 流体域/固体域 | 每个 cell zone 的物理角色，是否真的需要 enclosure |
| 边界 | 入口、出口、壁面、对称面、周期面和接口的几何依据 |
| 单位 | 几何输入单位、Fluent 内部单位和输出单位 |
| 模型 | 稳态/瞬态、能量方程、湍流、多相、组分、辐射等 |
| 材料 | 名称、密度、黏度、比热、导热系数及温度依赖 |
| 初始条件 | 需要 initialize 还是 patch，patch 哪个域、哪个变量 |
| 最小运行 | 几个迭代或时间步足以证明链路和物理方向正确 |
| 硬验收 | 哪些数值或字段必须满足，如何防止“能跑但方向错误” |

如果流体域、入口或物理目标仍有歧义，停在这里核对几何，不要靠自动化猜测。

两个已确认的方向示例：

- 钢水充型：唯一 `fluid` 域初始液相 VOF=0，入口液相 VOF=1，液相随时间进入；
- Batterie 换热器：求解域是蛇形管内部体积，两圆孔是入口/出口，管内表面是壁面，
  不是外部空气 enclosure。

## 4. 把已有脚本拆成平台逻辑和工程逻辑

已有脚本常把以下内容混在一个文件中：

```text
设置环境变量 -> 启动 Fluent -> 读文件 -> 设置物理 -> 求解 -> 写文件 -> 结束进程
```

接入时按以下规则拆分：

| 旧脚本内容 | 接入后的归属 |
|---|---|
| `pyfluent.launch_fluent(...)` | 删除，统一调用 `local_ansys.launcher.launch_fluent_session()` |
| `session.exit()` | 删除，统一调用 `close_fluent_session()` |
| 修改 `ANSYSLMD_LICENSE_FILE` 或许可服务 | 删除；只读取用户已配置环境 |
| 任意输出目录 | 改为 `WorkflowContext.run_root` 下的标准子目录 |
| `taskkill`、按名称杀进程 | 删除；Runner 负责归属审计 |
| case/mesh/geometry 路径 | 改为 job 的 `inputs` |
| 迭代数、时间步、边界值 | 改为严格 `parameters` 或案例常量 |
| 物理设置、求解顺序 | 保留在案例 `workflow.py` |
| 成功判断 | 改成机器可判定的 acceptance 字段 |

不要把原脚本整体塞进 handler，也不要让 job 指向脚本路径。

## 5. 标准目录结构

以 `example_case` 为例：

```text
src/fluent_automation/cases/example_case/
  __init__.py
  workflow.py
  registration.py

tests/cases/example_case/
  __init__.py
  test_workflow.py
  test_registration.py
```

职责：

- `workflow.py`：输入验证、PyFluent API 顺序、物理验收和案例产物；
- `registration.py`：把 job 转换为 workflow 调用，并返回 `WorkflowResult`；
- `test_workflow.py`：用假会话验证 API 顺序和物理门禁；
- `test_registration.py`：验证 workflow 名称、mode、输入字段和参数字段。

钢水规范实现位于：

- `src/fluent_automation/cases/steel_filling/workflow.py`
- `src/fluent_automation/cases/steel_filling/registration.py`

## 6. 编写 Solver workflow

下面是结构模板，不代表任何具体物理设置。实际 zone 名称、模型和边界值必须来自算例定义。

```python
from __future__ import annotations

import json
from contextlib import suppress
from pathlib import Path

from fluent_automation.local_ansys.config import FluentConfig
from fluent_automation.local_ansys.errors import JobExecutionError, JobStage
from fluent_automation.local_ansys.launcher import (
    close_fluent_session,
    launch_fluent_session,
)


def run_example_solver(
    *,
    input_case: Path,
    run_root: Path,
    iterations: int,
) -> dict[str, object]:
    input_case = input_case.resolve()
    if not input_case.name.lower().endswith(".cas.h5"):
        raise ValueError("input_case must be a .cas.h5 file")
    if not input_case.is_file():
        raise FileNotFoundError(input_case)
    if type(iterations) is not int or iterations <= 0:
        raise ValueError("iterations must be a positive integer")

    evidence = run_root / "evidence"
    artifacts = run_root / "artifacts"
    evidence.mkdir(parents=True, exist_ok=True)
    artifacts.mkdir(parents=True, exist_ok=True)
    launch_report_path = evidence / "launch_report.json"
    acceptance_path = evidence / "case_acceptance.json"
    output_base = artifacts / "example-result"

    session = None
    launch_report = None
    try:
        session, launch_report = launch_fluent_session(
            config=FluentConfig.from_env(),
            mode="solver",
            cwd=run_root,
            ui_mode="no_gui_or_graphics",
            report_path=launch_report_path,
        )
        session.tui.file.read_case(input_case.as_posix())

        # 在这里设置本算例明确的模型、材料、cell zone 和边界条件。
        # 在这里 initialize/patch，并在求解前检查初始场。

        session.solution.run_calculation.iterate(iter_count=iterations)

        # 用可读取字段或报告计算硬验收，不要只判断 API 没抛异常。
        acceptance: dict[str, object] = {
            "ok": True,
            "iterations": iterations,
        }
        acceptance_path.write_text(
            json.dumps(acceptance, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        session.tui.file.write_case_data(output_base.as_posix())
        if not output_base.with_suffix(".cas.h5").is_file():
            raise JobExecutionError(
                JobStage.ARTIFACT_VALIDATION,
                "Solver did not write the expected case file",
            )
        return acceptance
    except JobExecutionError:
        raise
    except Exception as exc:
        raise JobExecutionError(JobStage.SOLVER_EXECUTION, str(exc)) from exc
    finally:
        if session is not None and launch_report is not None:
            with suppress(Exception):
                close_fluent_session(
                    session,
                    launch_report,
                    report_path=launch_report_path,
                )
```

实际实现还应根据风险保存初始化、少量步数和最终结果。瞬态、多相或传热案例必须在
求解前后读取能证明物理方向的字段。

## 7. 编写 Fluent Meshing workflow

Meshing 使用同一个 launcher，只把 `mode` 改为 `"meshing"`。一个最小闭环必须完成：

1. 读入已知 geometry 或 mesh；
2. 执行目标 meshing workflow；
3. `check_mesh`；
4. 写出非空 `.msh.h5`；
5. 记录单元数和网格质量门禁。

已有网格的读—查—写参考实现是
`fluent_automation.local_ansys.diagnostics.fluent_meshing.run_meshing_smoke()`。它不能替代
新几何的表面网格、边界层和体网格质量验收。

工程 Meshing workflow 应额外检查：

- cell zone 数量和名称；
- 入口、出口和壁面 face zone 是否存在；
- 最小体积必须为正；
- skewness、orthogonal quality 等阈值符合案例要求；
- 输出单位和几何尺度正确；
- 没有把固体域或外部空气误当成目标流体域。

## 8. 编写 registration.py

Runner handler 接收 `WorkflowContext` 并返回 `WorkflowResult`。示例：

```python
from __future__ import annotations

from pathlib import Path

from fluent_automation.cases.example_case.workflow import run_example_solver
from fluent_automation.local_ansys.job_schema import AnsysJob
from fluent_automation.local_ansys.registry import (
    WorkflowContext,
    WorkflowRegistry,
    WorkflowResult,
    WorkflowSpec,
)


def validate_example_job(job: AnsysJob) -> None:
    input_case = job.inputs["input_case"]
    iterations = job.parameters["iterations"]
    if not isinstance(input_case, str) or not input_case.lower().endswith(".cas.h5"):
        raise ValueError("input_case must be a .cas.h5 path")
    if type(iterations) is not int or iterations <= 0:
        raise ValueError("iterations must be a positive integer")


def run_example_workflow(context: WorkflowContext) -> WorkflowResult:
    acceptance_path = context.run_root / "evidence" / "case_acceptance.json"
    acceptance = run_example_solver(
        input_case=Path(str(context.job.inputs["input_case"])),
        run_root=context.run_root,
        iterations=int(context.job.parameters["iterations"]),
    )
    return WorkflowResult(
        ok=bool(acceptance.get("ok")),
        acceptance=acceptance,
        artifacts={"acceptance": str(acceptance_path)},
    )


def register_example_workflows(registry: WorkflowRegistry) -> None:
    registry.register(
        WorkflowSpec(
            name="example_case.solve",
            application="fluent",
            mode="solver",
            input_fields=frozenset({"input_case"}),
            parameter_fields=frozenset({"iterations"}),
            handler=run_example_workflow,
            validator=validate_example_job,
        )
    )
```

字段集合是严格相等而不是“至少包含”。缺字段和额外字段都会在启动 Ansys 前被拒绝。

## 9. 接入唯一 workflow catalog

只修改 `src/fluent_automation/workflow_catalog.py`，导入新注册函数并调用一次：

```python
from fluent_automation.cases.cgns_validation.registration import (
    register_cgns_validation_workflows,
)
from fluent_automation.cases.example_case.registration import (
    register_example_workflows,
)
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
    register_cgns_validation_workflows(registry)
    register_steel_filling_workflows(registry)
    register_example_workflows(registry)
    return registry
```

新增注册函数时必须保留 catalog 中已有的所有注册调用。不要让 `local_ansys.runner` 导入案例，
也不要建立第二份 workflow 目录。

## 10. 编写测试

### 10.1 workflow 单元测试

使用假会话验证：

- 文件读取发生在物理设置之前；
- zone 名称和边界值准确；
- initialize/patch 顺序准确；
- 求解步数或迭代数准确；
- acceptance 对明显错误的物理场返回失败。

不要在单元测试中启动 Fluent。

### 10.2 registration 测试

```python
from fluent_automation.cases.example_case.registration import (
    register_example_workflows,
)
from fluent_automation.local_ansys.registry import WorkflowRegistry


def test_register_example_workflows_adds_only_case_workflows() -> None:
    registry = WorkflowRegistry()
    register_example_workflows(registry)
    assert registry.names == ("example_case.solve",)
```

再测试错误扩展名、错误参数类型、额外字段和 mode 不匹配会被拒绝。

### 10.3 静态验证

```powershell
& .\.venv\Scripts\python.exe -m pytest -q
& .\.venv\Scripts\python.exe -m ruff check .
git diff --check
```

架构测试必须继续保证：

- `local_ansys` 不导入 `cases` 或 `workflow_catalog`；
- 只有 canonical launcher 直接启动和关闭 PyFluent；
- 只有一个 Windows Ansys 入口；
- 旧兼容文件不出现第二份实现。

## 11. 创建 job JSON

job 必须位于 `examples/results/jobs/`，固定包含七个顶层字段：

```json
{
  "schema_version": 1,
  "application": "fluent",
  "mode": "solver",
  "workflow": "example_case.solve",
  "inputs": {
    "input_case": "C:/absolute/allowed/input.cas.h5"
  },
  "output_root": "C:/path/to/repo/examples/results/trusted_jobs/UNIQUE_example_case",
  "parameters": {
    "iterations": 5
  }
}
```

要求：

- input 必须位于 `config/ansys-runner.local.json` 的 `input_roots`；
- output 必须位于策略 `output_root` 下；
- output 目录必须尚不存在；
- `workflow` 必须已经注册；
- 不允许 `command`、`shell`、`exe`、`python_file` 或任意代码字段。

## 12. 正确的验证顺序

### 12.1 静态 Level 0/1

不启动 Fluent：

```powershell
& .\.venv\Scripts\python.exe -m fluent_automation.local_ansys.diagnostics.preflight `
  --mode solver --level 0
& .\.venv\Scripts\python.exe -m fluent_automation.local_ansys.diagnostics.doctor `
  --mode solver --level 1
```

Meshing 案例把 `--mode` 改为 `meshing`。

### 12.2 受限环境门禁

在受限 Agent 上直接调用 Python CLI 时，Runner 会先探测 `%APPDATA%\Ansys`、临时目录和
输出父目录。若不能写，应得到：

```text
failure_stage = execution_environment_blocked
没有新增 Ansys PID
```

这说明需要通过受信宿主入口执行，不说明许可证或安装损坏。

### 12.3 Solver/Meshing Doctor

真实 Doctor 也使用 job：

```text
doctor.solver:  mode=solver,  inputs={}, parameters={level: 2}
doctor.meshing: mode=meshing, inputs={}, parameters={level: 2}
```

通过唯一命令运行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File `
  .\scripts\windows\run-ansys-job.ps1 `
  -Job .\examples\results\jobs\doctor-solver.json
```

成功必须同时满足 `connected=true`、版本可读、`exit_confirmed=true` 和
`remaining_pids=[]`。

### 12.4 最小文件闭环

Doctor 通过后才运行最小文件闭环：

- Solver：读一个已知小 case/mesh、执行 mesh check、少量迭代、写出 case/data；
- Meshing：读已知 geometry/mesh、检查、写出非空 `.msh.h5`；
- 不在这一阶段加入所有复杂物理或长时间计算。

最小闭环用于证明“启动、连接、文件 API、写出和退出”完整，不等于物理正确。

### 12.5 物理验收

随后只运行足以验证方向的迭代或时间步。验收应回答：

- 初始场是否正确；
- 入口和出口方向是否正确；
- 目标量是否按预期增加、降低或守恒；
- 界面、温度或压力场是否出现在正确区域；
- 是否出现 NaN、发散、负体积或明显不合理量级。

退出码为 0、文件存在或残差下降都不能单独作为物理验收。

### 12.6 独立重载

关键结果必须在一个全新 Solver 会话中重载 case/data，并检查：

- 模型仍启用；
- 材料和相数正确；
- 入口关键值正确；
- 关键字段可读；
- 输出时间或迭代位置正确。

Batterie 已把这一门禁注册为 `batterie_heat_exchanger.reload_audit`。它必须读取成对且非空的
`.cas.h5/.dat.h5`，在全新 Solver 会话回读设置和迭代位置，并验证 `fluid` 域压力场有限。
不得在原求解会话中“写完再读一下”冒充独立重载。

### 12.7 已批准 CAD 的可恢复控制器

`batterie_heat_exchanger.pipeline` 是仓库自身定义的五阶段状态机：

```text
geometry_measure -> geometry_build_fluid -> mesh -> solve -> reload_audit
```

它先用 `approved_geometry.json` 对源 CAD 做精确 SHA-256、案例、契约版本和路线校验；没有批准
或哈希变化时返回 `manual_review_required`。随后它只读取 Runner 证据、选择最长一致上游链、
写下一份 job JSON；它绝不启动 Ansys。Agent 必须把待执行 job 交给唯一入口：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File `
  .\scripts\windows\run-ansys-job.ps1 -Job <job-json>
```

重复调用会稳定返回同一个待执行 job。已有失败输出时必须检查证据，并由操作者明确决定是否加
`--retry-failed`；不能自动重试或覆盖目录。只有五阶段的 checkpoint、acceptance、关键产物、
启动退出和 `process_audit.json` 全部通过，并且输入引用形成同一条链，才写
`pipeline-complete.json`。complete 不表示收敛，也不表示定量压降或换热有效。

## 13. 标准产物怎么验收

每个 Runner 结果目录至少包含：

| 文件 | 用途 |
|---|---|
| `job.json` | 实际执行的规范化 job |
| `checkpoint.json` | 当前/最终阶段，失败时定位层级 |
| `acceptance.json` | Runner 汇总的 workflow 验收 |
| `process_audit.json` | 启动前后快照、归属 PID、清理和残留 |
| `evidence/launch_report.json` | Fluent 路径、参数、连接、版本和退出 |
| `evidence/<case>_acceptance.json` | 案例自己的物理门禁 |
| `artifacts/` 或案例子目录 | 网格、case/data、报告和可视化产物 |

最终至少确认：

```text
checkpoint.ok = true
acceptance.ok = true
launch_report.connected = true
launch_report.exit_confirmed = true
process_audit.ownership.remaining_pids = []
```

并比较启动前已有 GUI PID，确认它们仍在运行。

## 14. 错误分层

| 层级 | 证据 | 正确动作 |
|---|---|---|
| job/schema | 未注册 workflow、字段不匹配、路径越界 | 修 job、validator 或策略允许路径 |
| execution environment | `%APPDATA%\Ansys` 写探针失败 | 使用固定宿主入口，不启动 Fluent |
| process start | exe 不存在、工作目录错误 | 检查 `.env` 和安装路径 |
| licensing | journal/case 读取前有明确许可错误 | 记录实际来源；不自动切换或修改服务 |
| connection | 进程存在但没有 server info/gRPC | 检查 AWP root、timeout 和启动日志 |
| file read | 已连接但 case/mesh/geometry 读入失败 | 检查格式、版本、路径和文件完整性 |
| mesh/geometry | 负体积、缺 zone、几何不闭合 | 返回几何清洗和 Meshing，不改许可证 |
| physics setup | API allowed values、材料或边界错误 | 核对版本 API、zone 名和工程定义 |
| solver | 发散、NaN、物理方向错误 | 检查初值、时间步、网格和模型 |
| artifact validation | 文件缺失或物理门禁失败 | 保留结果目录，修案例后用新目录重跑 |
| process cleanup | 有本次归属残留 PID | 只处理归属进程，不关闭用户会话 |

一旦 Fluent 已连接，后续文件、网格和物理错误不能重新解释为启动或许可证错误。

## 15. SpaceClaim 和 Workbench 如何纳入

它们后续应使用同一 job、策略、结果目录和进程审计，但需要各自明确适配器。基本约束：

- 源 `.scdoc`、STEP、Workbench 工程默认只读；
- 在 `run_root` 下创建工作副本和导出文件；
- 显式声明允许启动的 Ansys 可执行文件和模式；
- 记录输入哈希、输出几何/工程路径和软件版本；
- 不覆盖源文件，不关闭用户先前打开的软件；
- SpaceClaim 的验收是正确流体体积、封闭性、边界面和单位，不只是“成功导出”；
- Workbench 的验收还应包含系统连接、单元状态和下游可读性。

SpaceClaim、Workbench 适配器属于 `local_ansys` 的本机执行能力；某个换热器或铸造件的
几何选择规则仍属于对应 `cases/<case_name>`。不要把案例几何语义写进通用适配器。

## 16. 新会话执行清单

新 AI 会话接手一个算例时逐项确认：

- [ ] 已阅读根 `AGENTS.md` 和本指南；
- [ ] 已检查工作树，未覆盖用户未提交内容；
- [ ] 已明确求解域、边界、单位、材料、模型、初值和硬验收；
- [ ] 已确认不需要错误的 enclosure 或额外流体域；
- [ ] 工程逻辑位于 `cases/<case_name>`；
- [ ] 没有新增直接 Fluent 启动、许可证修改或按名称杀进程；
- [ ] registration 严格声明 mode、inputs 和 parameters；
- [ ] 只在 `workflow_catalog.py` 组合注册；
- [ ] 单元测试证明 API 顺序和错误物理会被拒绝；
- [ ] 完整 pytest、Ruff 和 diff check 通过；
- [ ] Doctor 通过且没有残留归属 PID；
- [ ] 最小文件闭环通过；
- [ ] 少量迭代/时间步物理验收通过；
- [ ] 新会话重载关键结果通过；
- [ ] 已批准 CAD 的清单哈希和契约版本匹配；新 CAD 保持 `manual_review_required`；
- [ ] 分阶段控制器只生成 job，真实执行仍使用 `scripts/windows/run-ansys-job.ps1`；
- [ ] `pipeline-complete.json` 仅在五阶段一致证据链全部通过后生成；
- [ ] 用户已有 Ansys 进程仍在；
- [ ] 结果写入新的 append-only 目录；
- [ ] 未经用户明确授权没有提交、推送或清理工作树。

满足这份清单后，才能把算例描述为“已接入并跑通”；仅能启动 Fluent 或仅能写出文件都不够。
