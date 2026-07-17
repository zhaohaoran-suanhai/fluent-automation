# Local Ansys 模块解耦设计

## 1. 背景

仓库已经建立并真实验证了 Agent、固定 PowerShell Runner、PyFluent 和本机 Ansys 之间的
可靠执行链路。当前实现能够在 Fluent 启动前识别 Agent 沙箱对 `%APPDATA%\Ansys` 的写入
限制，并通过唯一宿主入口完成 Solver、Meshing、钢水求解和结果重载审计。

现有实现仍有一个结构性问题：`runtime/builtin_workflows.py` 同时导入本机运行基础设施、
通用 Fluent 诊断和钢水工程案例。`runtime.job_runner` 又默认构造这个注册表，因此本机
Ansys 执行平台反向依赖具体工程场景。

这种依赖会导致后续开发换热器、SpaceClaim 或 Workbench 工作流时，平台代码持续增长工程
语义，也会增加修改一个案例时影响本机启动链路的风险。

## 2. 目标

本次重构建立一个独立的 `fluent_automation.local_ansys` 模块。该模块只负责让本机 Ansys
安全、稳定、可审计地进入自动化工作流，不负责任何具体工程场景。

完成后应满足：

1. 本机配置、Fluent 会话启动、Job Runner、策略、权限探针、错误报告和进程审计集中在
   `local_ansys`；
2. `local_ansys` 不导入钢水、换热器或其他案例；
3. 钢水物理逻辑位于明确的案例模块；
4. 平台诊断与工程案例只在一个应用组合入口中汇合；
5. 现有 PowerShell 路径、job JSON、workflow 名称和结果结构在本次重构中保持不变；
6. 现有 Solver、Meshing 和钢水真实成功链路不发生行为变化；
7. 为以后收敛到简洁、统一的公共接口保留清晰路径。

## 3. 非目标

本次不包括：

- 修改 Fluent 许可证服务、许可证文件或 Licensing Settings；
- 修改钢水案例的物理模型、边界条件、时间步或验收阈值；
- 实现换热器、SpaceClaim 或 Workbench 工作流；
- 修改 job JSON 协议或已有 workflow 名称；
- 新建第二个 PowerShell、CMD 或直接 Fluent 启动入口；
- 将 `local_ansys` 拆成独立仓库或独立发布包；
- 删除所有旧 Python 导入路径。

## 4. 方案选择

### 4.1 方案一：渐进式分层迁移

建立 `local_ansys`、案例模块和应用组合入口。旧 `runtime` 路径暂时成为兼容转发层，现有
外部接口保持不变。完成真实回归后，再在独立任务中收敛和删除兼容路径。

优点是风险低、可逐层验证、不会使已经授予权限的固定入口失效。缺点是过渡期存在少量兼容
文件。

### 4.2 方案二：一次性破坏性改名

立即删除 `runtime` 并修改所有 Python、PowerShell、测试和文档引用。最终目录最直接，但会
同时改变内部结构和已验证入口，故障定位困难。

### 4.3 方案三：独立 Python 包

将本机 Ansys 集成拆成单独的安装包。隔离最彻底，但会引入版本发布、依赖安装和跨仓库协同，
超过当前仓库规模的需要。

本次采用方案一。

## 5. 目标目录结构

```text
src/fluent_automation/
├─ local_ansys/
│  ├─ __init__.py
│  ├─ config.py
│  ├─ launcher.py
│  ├─ runner.py
│  ├─ job_schema.py
│  ├─ policy.py
│  ├─ environment.py
│  ├─ processes.py
│  ├─ registry.py
│  ├─ errors.py
│  ├─ reports.py
│  └─ diagnostics/
│     ├─ __init__.py
│     ├─ doctor.py
│     └─ fluent_meshing.py
│
├─ cases/
│  ├─ __init__.py
│  └─ steel_filling/
│     ├─ __init__.py
│     ├─ workflow.py
│     └─ registration.py
│
├─ cli/
│  ├─ __init__.py
│  └─ ansys_job.py
│
├─ workflow_catalog.py
└─ runtime/                 # 过渡期兼容转发层
```

根目录操作文件继续保留：

```text
config/ansys-runner.example.json
config/ansys-runner.local.json
scripts/windows/run-ansys-job.ps1
```

PowerShell 是操作系统入口，策略 JSON 是部署配置；它们不属于可导入 Python 包，因此不应
为了目录表面集中而移动进 `src`。它们的格式和行为由 `local_ansys` 定义。

## 6. 模块职责

### 6.1 `local_ansys`

`local_ansys` 是纯本机执行平台，包含：

- `.env` 与 Fluent 可执行文件配置；
- AWP Root 和 PyFluent 启动参数；
- 受信 Job Schema 和本机路径策略；
- APPDATA、TEMP 和结果目录写权限探针；
- 单实例锁；
- 启动前后 Ansys 进程快照、归属和安全清理；
- 固定错误阶段、checkpoint 和审计报告；
- workflow 注册接口；
- 不含工程语义的 Solver/Meshing 能力诊断。

`local_ansys` 不得导入 `cases`、`workflow_catalog` 或 `examples`。

### 6.2 `cases`

`cases` 保存具体工程场景的语义。`cases.steel_filling` 负责：

- 模板 case 与网格扩展名要求；
- Replace Mesh；
- 入口液相 VOF 门禁；
- Hybrid Initialization；
- 只对 `fluid` 域 patch `liquid/mp=0`；
- 0、2、10 步 VOF 和液相总体积门禁；
- case/data 写出和独立重载审计；
- `steel_filling.solve` 与 `steel_filling.reload_audit` 注册。

案例可以依赖 `local_ansys.launcher` 和 `local_ansys.registry`，但不能自行启动进程、修改本机
配置或清理其他会话。

### 6.3 `local_ansys.diagnostics`

诊断模块只验证本机能力：

- `doctor.solver`；
- `doctor.meshing`；
- `fluent_meshing.smoke`。

Meshing smoke 使用已有网格完成读入、`check_mesh()` 和写出，不设置材料、边界或工程物理，
因此属于平台能力检查，不属于钢水案例。

### 6.4 `workflow_catalog`

`workflow_catalog.py` 是唯一组合点。它创建注册表，然后按顺序注册：

1. 本机 Ansys 诊断 workflow；
2. 钢水案例 workflow；
3. 未来其他经过测试的案例 workflow。

除组合入口外，任何模块都不得同时导入平台诊断和工程案例。

### 6.5 `cli.ansys_job`

CLI 组合入口负责：

1. 解析唯一的 `--job` 参数；
2. 定位固定本机策略；
3. 从 `workflow_catalog` 构建注册表；
4. 将 job、策略和注册表传给 `local_ansys.runner.run_job()`；
5. 原样返回退出码。

CLI 不实现权限探针、会话启动、案例逻辑或进程清理。

## 7. 依赖方向

固定依赖方向为：

```text
scripts/windows/run-ansys-job.ps1
                 │
                 ▼
           cli.ansys_job
                 │
                 ├──────────────┐
                 ▼              ▼
       workflow_catalog     local_ansys.runner
          │          │             │
          ▼          ▼             ▼
local diagnostics  cases     local_ansys platform
          │          │             ▲
          └──────────┴─────────────┘
```

强制规则：

- `local_ansys` → 不允许依赖 `cases`；
- `cases` → 可以依赖 `local_ansys`；
- `workflow_catalog` → 可以依赖二者；
- `local_ansys.runner` → 必须由调用方注入 registry；
- PowerShell → 只能调用 CLI 组合入口；
- 所有 PyFluent 会话 → 只能通过 `local_ansys.launcher`。

## 8. Runner 接口

平台核心接口调整为显式依赖注入：

```python
run_job(
    job_path: Path,
    policy_path: Path,
    registry: WorkflowRegistry,
) -> int
```

`registry` 不再可选，Runner 不再默认导入或构建任何 workflow。这样可以只测试 Runner，或在
未来为 SpaceClaim、Workbench 使用不同组合，而不修改执行平台。

公开接口最终拟收敛为：

```python
local_ansys.run_job(...)
local_ansys.launch_fluent(...)
local_ansys.WorkflowRegistry
local_ansys.WorkflowSpec
```

本次先建立内部结构和兼容层，不立即承诺长期公共 API 的全部名称。

## 9. 外部兼容策略

本次保持不变：

- `scripts/windows/run-ansys-job.ps1` 路径；
- `--job` 参数；
- `ansys-job-runner` console entry；
- job JSON 七个顶层字段；
- workflow 名称；
- 本机策略 JSON；
- 结果目录、checkpoint、acceptance、launch report 和 process audit 格式。

过渡期 `runtime` 文件只允许从 `local_ansys` 重新导出符号或委托 CLI，不能保留第二份实现。
兼容层必须有架构测试，避免后续修复只改其中一份。

## 10. 数据流

一次任务按以下顺序执行：

1. PowerShell 定位仓库虚拟环境并调用 CLI；
2. CLI 构建 workflow catalog；
3. Runner 读取 job 和固定本机策略；
4. Runner 验证 workflow、参数和路径；
5. Runner 获取单实例锁；
6. Runner 探测 `%APPDATA%\Ansys`、`%TEMP%\.ansys` 和输出父目录；
7. Runner 创建 append-only 运行目录和标准证据目录；
8. Runner 记录启动前进程；
9. 注册表调用诊断或案例 handler；
10. handler 通过 `local_ansys.launcher` 启动并关闭会话；
11. Runner 验收产物，审计并仅清理本次归属进程；
12. Runner 写入最终报告并释放锁。

该流程不因工程案例变化而改变。

## 11. 错误处理与安全边界

保留现有错误阶段：

- `job_validation`；
- `execution_environment_blocked`；
- `process_start`；
- `licensing_checkout`；
- `pyfluent_connection`；
- `file_read`；
- `mesh_or_geometry`；
- `physics_setup`；
- `solver_execution`；
- `artifact_validation`；
- `process_cleanup`。

重构不得改变以下安全行为：

- 写权限探针失败时不启动 Ansys；
- 不修改许可证配置；
- 不接受任意 exe、Python 文件或 shell 命令；
- 不覆盖已有结果目录；
- 不按进程名批量结束 Ansys；
- 不关闭任务开始前已有的用户 GUI；
- 不让案例代码修改本机策略或进程归属规则。

## 12. 迁移顺序

### 第一阶段：建立平台模块

1. 建立 `local_ansys` 包；
2. 移动配置、启动、Schema、策略、探针、进程、报告、注册表和 Runner；
3. 修改内部导入；
4. 将 `runtime` 变为兼容转发层；
5. 保持测试全绿。

### 第二阶段：拆分 workflow

1. 将 Doctor 和 Meshing smoke 移至 `local_ansys.diagnostics`；
2. 将钢水移至 `cases.steel_filling`；
3. 各模块提供独立 `register_workflows(registry)`；
4. 删除混合职责的 `runtime/builtin_workflows.py` 实现，仅保留必要兼容转发。

### 第三阶段：建立组合入口

1. 新建 `workflow_catalog.py`；
2. 新建 `cli.ansys_job`；
3. 让 PowerShell 和 console entry 使用组合入口；
4. 旧 `runtime.job_runner` 只委托新 CLI。

### 第四阶段：验证与文档

1. 更新导入边界和架构测试；
2. 更新 README 和 Runner 手册；
3. 运行全量测试、Ruff、diff 和 PowerShell 语法检查；
4. 通过唯一入口复验 Solver Doctor；
5. 复验 Meshing round-trip；
6. 复验钢水 0/2/10 步和严格重载审计；
7. 确认用户原 GUI 仍存活且本次残留 PID 为 0。

## 13. 测试设计

### 13.1 单元测试

- 配置读取不污染进程环境；
- Schema、路径策略和参数类型拒绝；
- APPDATA/TEMP/输出目录探针；
- 单实例锁；
- 进程归属、自然退出、终止和残留；
- Registry 精确字段和 validator；
- Doctor、Meshing smoke 和钢水纯函数门禁；
- Runner 成功、阻断、异常和产物路径。

### 13.2 架构测试

- `local_ansys` 源码不得导入 `fluent_automation.cases`；
- `local_ansys` 源码不得导入 `workflow_catalog`；
- `local_ansys.runner` 不得构建默认案例注册表；
- `runtime` 兼容文件不得包含 PyFluent 启动、进程管理或策略实现；
- 只有 `local_ansys.launcher` 可以调用 `pyfluent.launch_fluent()`；
- 只有固定 PowerShell 可以作为 Windows Ansys 入口；
- 案例不能调用 `subprocess`、`os.system` 或直接 `session.exit()`。

### 13.3 本机集成测试

- 受限环境仍在启动前得到 `execution_environment_blocked`；
- 固定入口 Solver Doctor 连接并退出；
- Meshing round-trip 读、查、写成功；
- 钢水第 0 步液相为空，第 2 步出现界面，第 10 步液相体积继续增加；
- 最终 case/data 严格重载满足 VOF、两相、入口和场数据门禁；
- 本次归属残留 PID 为 0；
- 用户启动前已有 Fluent GUI 进程未被关闭。

## 14. 文档更新

需要同步更新：

- 根目录 README 的项目结构和唯一入口说明；
- `docs/guides/ansys-trusted-job-runner.md` 的模块路径和新增 workflow 指南；
- `docs/guides/fluent-local-launch-runbook.md` 的内部架构；
- 钢水 README 的案例模块位置；
- 架构设计中关于未来 SpaceClaim/Workbench 的扩展方式。

历史实施计划保留当时路径，不回写为新结构；新设计和新实施计划记录迁移关系。

## 15. 后续接口收敛

完成本次兼容迁移并稳定一段时间后，可单独执行接口收敛：

1. 统计是否仍有代码使用 `runtime.*`；
2. 为废弃路径增加明确提示；
3. 将文档示例统一改为 `local_ansys` 和 `cli.ansys_job`；
4. 删除无使用者的兼容文件；
5. 保持 PowerShell、job 协议和 workflow 名称不变。

这样最终得到简洁、解耦、语义清晰且可扩展到其他 Ansys 应用的接口，同时避免本次重构
破坏已经真实验证的本机执行链路。
