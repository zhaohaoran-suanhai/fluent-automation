# Ansys 受信任务运行器设计

## 1. 背景

本机 Ansys Fluent 2024 R1 已通过两条真实链路验证：

- 用户从 Fluent Launcher 启动 Solver 后，可以连接本地许可服务、读取网格并进入求解界面；
- 仓库钢水充型脚本在允许访问用户运行目录的环境中，可以通过 PyFluent 完成启动、Replace Mesh、初始化、10 个时间步和最终 case/data 重载审计。

此前自动化启动失败并不是 Ansys 安装损坏或许可服务失效。失败进程的 Ansys Licensing Client 无法在 `%APPDATA%\Ansys` 写入端口文件，导致许可上下文没有建立，随后 Fluent 日志显示 `<Shared_Web_License_Server>` 并退出。相同脚本在沙箱外运行后立即恢复。

因此，长期方案不能依赖 Agent 临时判断是否需要提高权限，也不能为每个算例建立独立启动方式。仓库需要一个可持久授权、权限边界明确、可审计的唯一 Ansys 执行入口。

## 2. 目标

第一阶段建立 Fluent Solver 和 Fluent Meshing 的最小可靠闭环：

1. Agent 在受限环境中准备输入、任务清单和结果目录；
2. 所有真实 Ansys 进程只能由受信任务运行器在沙箱外启动；
3. 启动前检测 Ansys Licensing 运行目录写权限，避免把权限错误误判为许可故障；
4. Solver 和 Meshing 共用同一个权限、配置、报告和进程生命周期实现；
5. 钢水案例作为 Solver 回归基准，已知 Meshing 输入作为 Meshing 回归基准；
6. 后续 SpaceClaim 和 Workbench 只增加适配器，不改变任务协议和授权入口。

## 3. 非目标

第一阶段不包含：

- 修改 `ansyslmd.ini`、Windows 许可服务或 Licensing Settings；
- 自动切换许可服务器或推断许可是否合法；
- 接受任意可执行文件、Python 文件或 Shell 命令；
- 建立常驻 Windows 服务；
- 自动化 SpaceClaim 或 Workbench；
- 覆盖用户源几何、源工程或已有结果；
- 替代算例级的几何角色、边界条件和物理正确性验收。

## 4. 方案选择

### 4.1 备选方案

方案一：为每个算例脚本分别申请沙箱外权限。实现简单，但权限规则随算例增长，容易产生多条启动路线。

方案二：建立受限 Ansys Job Runner。Agent 只提交结构化任务，固定入口负责校验、启动、审计和回收。首次为固定入口授予持久权限后，后续工作流不再重复设计权限路线。

方案三：建立常驻后台服务和任务队列。自动化程度最高，但引入服务账户、升级、并发和额外攻击面，不适合当前阶段。

### 4.2 决策

采用方案二。Runner 必须保持窄接口和显式注册表，不能成为任意代码的沙箱外执行代理。

## 5. 总体架构

```text
Agent / Codex 沙箱
  ├─ 检查输入
  ├─ 生成参数和 job.json
  ├─ 不直接启动任何 Ansys 进程
  └─ 调用唯一受信入口
             │
             ▼
scripts/windows/run-ansys-job.ps1
  ├─ 固定仓库路径
  ├─ 只接受任务文件路径
  └─ 调用 Python Job Runner
             │
             ▼
fluent_automation.runtime.job_runner
  ├─ Schema 与本机策略校验
  ├─ Ansys 运行目录写权限探针
  ├─ 工作流注册表分派
  ├─ 进程归属与生命周期审计
  └─ 统一报告和错误分类
             │
             ├─ fluent_solver 适配器
             ├─ fluent_meshing 适配器
             ├─ future: spaceclaim 适配器
             └─ future: workbench 适配器
```

## 6. 唯一受信入口

Windows 入口固定为：

```text
scripts/windows/run-ansys-job.ps1
```

该脚本只负责：

1. 解析仓库根目录；
2. 定位仓库 `.venv` 中的 Python；
3. 将唯一参数 `--job <path>` 传给 `fluent_automation.runtime.job_runner`；
4. 原样返回退出码。

PowerShell 包装器不得实现 Fluent 启动、许可选择、日志解析或进程批量清理。持久权限只授予该固定入口，不授予通用 `python.exe`、`powershell.exe -Command` 或任意脚本目录。

## 7. 任务协议

### 7.1 示例

```json
{
  "schema_version": 1,
  "application": "fluent",
  "mode": "solver",
  "workflow": "steel_filling.solve",
  "inputs": {
    "template_case": "C:/allowed/input/template-v241.cas.h5",
    "mesh": "C:/allowed/input/steel-filling-new.msh.h5"
  },
  "output_root": "C:/repo/examples/results/steel_filling_001/full_workflow/run-id",
  "parameters": {
    "time_steps": 10,
    "iterations_per_step": 20
  }
}
```

### 7.2 固定字段

- `schema_version`：第一阶段必须为 `1`；
- `application`：第一阶段只允许 `fluent`；
- `mode`：只允许 `solver` 或 `meshing`；
- `workflow`：必须存在于代码注册表；
- `inputs`：由具体 workflow 的 Schema 定义；
- `output_root`：必须位于允许的结果根目录且尚不存在；
- `parameters`：只接受具体 workflow 声明的字段、类型和范围。

### 7.3 禁止字段与行为

Runner 不接受：

- `command`、`shell`、`exe`、`python_file`；
- 任意环境变量字典；
- 任意工作目录；
- 任意 journal 中的 Shell escape；
- 未注册 workflow；
- 已存在的输出目录；
- 解析后越过允许根目录的路径。

未知字段默认拒绝，不静默忽略。

## 8. 本机策略

本机策略保存在不提交的文件中：

```text
config/ansys-runner.local.json
```

仓库提供：

```text
config/ansys-runner.example.json
```

策略至少包含：

- 允许的 Ansys 安装根目录；
- 允许的输入根目录，例如仓库和用户明确授权的 Downloads 目录；
- 唯一结果根目录 `examples/results`；
- 最大并发数，第一阶段固定为 `1`；
- 允许的应用和 workflow；
- 进程正常退出等待时间；
- 是否允许在退出超时后清理本次任务进程树。

策略不得包含许可证正文、令牌、账号或可提交的敏感信息。

## 9. 执行流程

### 9.1 沙箱内准备

1. Agent 读取算例定义和本机策略的非敏感摘要；
2. 校验输入存在但不启动 Ansys；
3. 在新运行目录的父目录生成任务清单；
4. 调用固定 PowerShell Runner；
5. 等待状态和结果文件。

### 9.2 Runner 门禁

Runner 按以下顺序执行：

1. 解析并验证 JSON Schema；
2. 解析所有绝对路径并验证根目录边界；
3. 获取单实例锁；
4. 检查工作流注册；
5. 检查 Ansys 可执行文件和版本；
6. 在 `%APPDATA%\Ansys`、`%TEMP%\.ansys` 和结果目录创建并删除随机探针文件；
7. 写入初始 `checkpoint.json`；
8. 执行对应适配器；
9. 验证产物；
10. 请求会话正常退出并审计残留进程；
11. 写入最终报告并释放锁。

探针文件名必须包含随机标识，只能删除本次创建的文件。

### 9.3 权限失败处理

任一 Ansys 运行目录写权限探针失败时：

- 不启动 Fluent；
- 错误分类为 `execution_environment_blocked`；
- 报告失败路径和操作类型，不写敏感内容；
- 明确提示通过受信 Runner 在沙箱外执行；
- 不建议修改许可服务器、核数、case 或 journal。

## 10. 工作流注册表

第一阶段注册：

- `doctor.solver`；
- `doctor.meshing`；
- `steel_filling.solve`；
- `steel_filling.reload_audit`；
- 一个已知输入的 `fluent_meshing.smoke`。

注册项必须声明：

- application 和 mode；
- 输入 Schema；
- 参数 Schema；
- 允许的输入扩展名；
- 输出产物清单；
- 成功判据；
- 适配器函数；
- 最大建议运行时间。

新算例不得通过任务清单引用任意 Python 路径。新增 workflow 必须经过代码修改、测试和审查后进入注册表。

## 11. 进程生命周期

### 11.1 归属记录

启动前记录相关 Ansys 进程的 PID、启动时间和可执行路径。启动后记录新增进程，并尽可能记录父子关系。只有同时满足以下条件的进程才可标记为本次任务所有：

- 启动时间晚于任务开始；
- 可执行路径位于允许的 Ansys 安装根目录；
- PID 不在启动前快照中；
- 父进程或任务标识可关联到本次启动。

### 11.2 退出顺序

1. 调用 `session.exit()`；
2. 轮询连接和进程状态；
3. 在配置的宽限时间内等待自然退出；
4. 仅当策略允许且归属校验通过时，按子进程到父进程顺序清理残留；
5. 再次读取进程列表并写入 `process_audit.json`。

不得按进程名称批量结束 Fluent、Cortex、SpaceClaim 或 Workbench。启动前已存在的用户 GUI 进程永远不属于本次任务。

## 12. 错误分类

固定分类为：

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

分类优先使用明确证据。特别规则：

- Ansys Licensing Client 日志出现端口文件或运行目录写入失败时，优先分类为 `execution_environment_blocked`；
- journal/case 尚未读取时，不归因于算例内容；
- `session.exit()` 返回但进程仍存在时，任务计算结果与清理结果分别记录，不能互相覆盖；
- 许可环境仅记录“是否存在”和脱敏来源类型，不记录许可证正文。

## 13. 运行产物

每次任务至少生成：

```text
job.json
checkpoint.json
launch_report.json
acceptance.json
process_audit.json
logs/
artifacts/
```

失败任务也必须保留已经产生的报告和日志。输出目录采用 append-only 语义，Runner 不覆盖或复用已有运行目录。

## 14. 第一阶段测试

### 14.1 单元测试

- 合法和非法 Job Schema；
- 未知字段拒绝；
- workflow 注册和分派；
- 输入、输出路径边界与符号链接/连接点逃逸；
- 参数类型和范围；
- 权限探针成功、失败和清理；
- 错误分类优先级；
- 进程归属和用户进程保护；
- 产物完整性。

### 14.2 安全测试

- 拒绝任意 exe、Python 文件和 Shell 字符串；
- 拒绝仓库外输出；
- 拒绝未允许输入目录；
- 拒绝覆盖已有结果；
- 拒绝未注册 workflow；
- 拒绝路径遍历和解析后逃逸；
- 确认清理逻辑不会结束启动前存在的 GUI Fluent。

### 14.3 本机集成测试

1. 在受限环境直接运行权限探针，必须得到 `execution_environment_blocked`；
2. 通过受信 Runner 运行 `doctor.solver` Level 2，必须连接并退出；
3. 通过受信 Runner 运行 `doctor.meshing` Level 2；
4. 运行钢水 10 步回归并通过既有物理门禁；
5. 重新加载最终 case/data；
6. 运行 Meshing 最小闭环；
7. 确认任务结束后只剩启动前已存在的用户 Ansys 进程。

## 15. 第一阶段完成标准

同时满足以下条件才算完成：

- Agent 不再直接从普通沙箱命令启动 Ansys；
- 沙箱写权限问题在 Fluent 启动前被准确识别；
- 固定 Runner 可获得持久、窄范围的沙箱外授权；
- Solver 和 Meshing 使用相同任务协议和进程审计；
- 钢水案例 `acceptance.ok = true`；
- 最终 case/data 重载成功；
- Meshing 最小闭环通过；
- 不关闭用户预先打开的 GUI Ansys 进程；
- 不产生新的直接 CLI 或每算例启动器；
- 文档说明如何增加注册 workflow，而不是复制启动代码。

## 16. 后续扩展

未来适配器使用同一任务协议、策略、锁、证据和进程审计。

计划中的 workflow：

- `spaceclaim.geometry_audit`；
- `spaceclaim.geometry_prepare`；
- `workbench.project_update`；
- `workbench.system_run`。

每个适配器必须声明输入输出类型、参数 Schema、可执行文件、成功判据、可清理进程范围和源文件保护规则。

SpaceClaim 默认采用“打开输入副本、只读核对、输出清洗副本”，不直接修改源几何。Workbench 默认操作新建或复制的工程，不覆盖用户原工程。只有对应最小集成测试通过后，适配器才能进入受信注册表。

## 17. 实施边界

实施阶段必须保持现有 `fluent_automation.runtime.launcher` 为唯一 PyFluent 会话启动层。Job Runner 是权限和任务编排层，不重复实现 PyFluent 参数、许可环境传播或会话 API。

第一阶段不提交或修改本机许可文件，不重启许可服务，不要求卸载 Ansys。真实 Ansys 集成测试需要用户已授予的沙箱外执行权限；单元测试和静态检查继续在沙箱内运行。
