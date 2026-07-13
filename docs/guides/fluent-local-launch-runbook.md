# 本机 Fluent 唯一启动与故障分流手册

## 1. 目的

本文解决一个反复出现的问题：具体仿真尚未开始，自动化就因为 Fluent 启动方式、环境变量或许可证来源不一致而失败，随后又被误判为“Ansys 安装损坏”“并行核数不兼容”或“许可证只能人工处理”。

本文只规定启动、预检、证据记录和错误分流，不讨论任何许可证绕过方式。脚本只能使用用户明确配置且有权使用的许可证来源，不得自动切换服务器、修改系统许可配置或推断许可证是否合法。

## 2. 从钢水案例得到的结论

钢水充型案例已经在本机完成以下真实验证：

- Fluent 2024 R1 Solver 可以通过 PyFluent 启动；
- 3D、Double Precision、4 processes 可以运行；
- 可以读取 case、Replace Mesh、初始化、迭代并写出 case/data；
- Fluent Meshing 也可以通过相同的 PyFluent 配置启动；
- 单进程和多进程出现相同启动错误，不能单独证明许可证有问题；
- 直接 `fluent.exe -g -i journal.jou` 与 PyFluent 可能进入不同的许可选择路径。

因此，本机自动化的默认结论应是：**安装和许可证至少存在一条已验证可用路径；新的自动化必须先复用这条路径，不能从另一条启动方式重新猜测。**

### 2026-07-13 受信 Runner 实测

统一 `fluent_automation.local_ansys.launcher`、`fluent_automation.local_ansys.runner` 和
`fluent_automation.cli.ansys_job` 投入使用后，通过唯一固定 PowerShell 入口
完成了以下宿主实测：

- Solver Doctor 和 Meshing Doctor 均连接到 Ansys Fluent 2024 R1；
- Meshing 完成几何导入、表面/体网格生成、网格检查和 4,210,077 字节网格写出；
- 读取模板 case 并 Replace Mesh；
- 第 0、2、10 步物理门禁全部通过；
- 独立新会话重读最终 case/data 成功；
- 所有任务的本次归属残留 PID 均为 0；
- Solver Doctor、Meshing Doctor、完整 Meshing 和 Solver 证据统一位于
  `examples/results/trusted_jobs/`。具体批次是本机数据且默认不提交；目录职责和清理规则见
  [`examples/results/README.md`](../../examples/results/README.md)。

同一个 Doctor job 在 Agent 受限环境中被写探针提前阻断，没有新建 Ansys 进程；在固定宿主
入口中则正常连接。这证明此前反复出现的启动失败来自 `%APPDATA%\Ansys` 运行目录写权限，
不能据此判断许可证失效。

## 3. 启动路线优先级

### 3.1 自动化唯一推荐路线：受信 Job Runner + PyFluent

Agent 或用户只调用 `scripts/windows/run-ansys-job.ps1 -Job <path>`。Runner 先验证结构化
job、本机策略、运行目录写权限和单实例锁，再由工作流通过仓库启动适配层调用
`ansys.fluent.core.launch_fluent()`。详细操作见
[`ansys-trusted-job-runner.md`](ansys-trusted-job-runner.md)。当前已验证参数包括：

需要把已有 PyFluent 求解脚本接入这条路线时，按
[`integrating-pyfluent-case.md`](integrating-pyfluent-case.md) 拆分并注册案例 workflow。

```text
product_version = 24.1.0
fluent_path = .env 中的 FLUENT_EXE
dimension = 3
precision = double
processor_count = 4
mode = solver 或 meshing
ui_mode = no_gui_or_graphics
cwd = 当前运行目录
start_timeout = 60
```

同时应从 `FLUENT_EXE` 推导 `AWP_ROOT241`，并原样传播用户配置的许可证环境。

### 3.2 人工操作路线：Fluent Launcher

需要 GUI 核对模型、边界和许可证状态时，可以通过官方 Fluent Launcher 启动。人工 Launcher 路线可作为独立验收，但自动化脚本不应依赖鼠标点击 Launcher 才能运行。

### 3.3 禁止的平行路线：直接 CLI journal

应用脚本不得使用以下形式启动 Fluent：

```text
fluent.exe 3ddp -g -t4 -i case.jou
```

原因不是 journal 本身不可用，而是该进程会形成另一套环境传播、许可选择、超时和退出
逻辑。Journal 文件需要运行时，由统一 `fluent_automation.local_ansys` 启动层建立会话，再通过
`/file/read-journal` 在会话内执行。

## 4. 配置来源

本地 `.env` 至少包含：

```dotenv
FLUENT_EXE=D:\...\v241\fluent\ntbin\win64\fluent.exe
FLUENT_VERSION=24.1.0
FLUENT_DIMENSION=3ddp
FLUENT_NPROCS=4
FLUENT_GUI=false
```

许可证来源可以来自用户环境、官方 Licensing Settings 或用户有权使用的许可证服务器配置。仓库文档和可提交配置中不得写入账号、口令、令牌或未经用户确认的服务器地址。

启动脚本应遵循：

1. 读取配置；
2. 记录实际使用的配置来源；
3. 不静默覆盖已经存在的许可证环境；
4. 不修改 `ansyslmd.ini`、Windows 服务或官方 Licensing Settings；
5. 不把许可证文本内容上传或写入仓库。

## 5. 启动前四级门禁

### Level 0：静态配置检查，不启动 Fluent

检查：

- `FLUENT_EXE` 是否存在；
- 文件路径是否属于预期的 Ansys 2024 R1 安装；
- `.venv` 中的 `ansys-fluent-core` 版本；
- `AWP_ROOT241` 能否从路径推导；
- 工作目录是否可写；
- 请求的 mode、dimension、precision 和 processors 是否合法。

失败时只报告配置问题，不讨论许可证。

### Level 1：Dry Run，不启动 Fluent

打印并写出最终 PyFluent 参数，但隐藏敏感环境值：

```json
{
  "route": "pyfluent",
  "fluent_exe_found": true,
  "product_version": "24.1.0",
  "mode": "solver",
  "dimension": 3,
  "precision": "double",
  "processor_count": 4,
  "awp_root_found": true
}
```

Dry Run 通过只能证明参数完整，不能证明许可证和 Fluent 连接成功。

### Level 2：连接冒烟检查，启动但不读算例

1. 启动 Fluent；
2. 等待 PyFluent 服务连接；
3. 读取 Fluent 版本；
4. 立即正常退出；
5. 检查是否留下本次启动的残留进程。

通过条件：`connected=true`、版本匹配、退出完成。

### Level 3：最小算例检查

在启动冒烟通过后，读取一个已知小网格或已知模板：

1. 读取文件；
2. Mesh Check；
3. 不修改物理设置；
4. 写出检查报告；
5. 退出。

Level 3 用于区分“Fluent 能启动”和“输入文件能被当前版本读取”。

## 6. 错误分流表

| 失败阶段 | 典型证据 | 首要检查 | 不应立即做的事 |
|---|---|---|---|
| 配置解析 | `FLUENT_EXE` 不存在 | `.env`、路径、版本 | 修改许可证 |
| 进程创建 | 找不到 exe、访问被拒绝 | 安装路径、权限、工作目录 | 改核数 |
| 许可握手 | 明确 Licensing error，journal 尚未读取 | 实际启动路线、环境传播、官方设置 | 猜测 case/journal 有问题 |
| PyFluent 连接 | Fluent 进程存在但没有 server info/gRPC | start timeout、AWP root、进程日志 | 直接声明 Ansys 损坏 |
| 文件读取 | 已 connected，read-case/read-mesh 失败 | 路径、格式、版本、文件完整性 | 切换许可证源 |
| 网格检查 | negative volume、zone 缺失 | 几何和网格 | 重新安装 Fluent |
| 求解设置 | API allowed-values、边界名错误 | Fluent 版本 API、模板、zone names | 归因到许可证 |
| 时间推进 | 发散、浮点异常 | 物理设置、初值、时间步、网格 | 重新排查启动层 |

## 7. 对 AI/自动化代理的强制诊断顺序

遇到“Fluent 不能启动”时必须按以下顺序处理：

1. 读取本仓库已验证启动文档和最近一次成功的 launch report；
2. 确认当前脚本是否调用统一 PyFluent 启动层；
3. 运行 Level 0 和 Level 1；
4. 只有用户授权实际启动时才运行 Level 2；
5. 记录错误发生在 journal/case 读取之前还是之后；
6. 如果推荐路线成功，不再用直接 CLI 失败推翻该结论；
7. 不用单核/多核切换替代启动路线对比；
8. 不评价许可证签发来源，不帮助绕过许可；
9. 需要用户登录或提供单位服务器时，说明具体缺失条件；
10. 不在证据不足时说“这是唯一外部阻塞”。

## 8. 建议的 launch report

每次真实启动写入 `launch_report.json`：

```json
{
  "timestamp": "2026-07-13T00:00:00",
  "route": "pyfluent",
  "mode": "solver",
  "fluent_exe": "<configured path>",
  "product_version_requested": "24.1.0",
  "processor_count": 4,
  "awp_root_found": true,
  "license_environment_present": true,
  "process_started": true,
  "connected": true,
  "fluent_version_reported": "24.1",
  "failure_stage": null,
  "error_type": null,
  "error_message": null,
  "exit_requested": true,
  "exit_confirmed": true
}
```

报告只记录许可证配置是否存在，不记录账号、令牌或许可证文件正文。

## 9. 残留进程处理

PyFluent `session.exit()` 返回后仍可能残留启动包装进程。通用实现应：

- 记录本次启动产生的进程标识；
- 先请求 Fluent 正常退出；
- 仅清理属于本次会话且已确认失去连接的进程树；
- 不按进程名批量结束所有 Fluent；
- 不关闭用户手工打开的 Solver、Meshing 或 SpaceClaim。

## 10. 当前实现状态

当前仓库已经实现：

- `FluentConfig`；
- `fluent_automation.local_ansys.launcher.launch_fluent_session()` 唯一启动适配层；
- `fluent_automation.local_ansys.diagnostics.preflight` Level 0/1；
- `fluent_automation.local_ansys.diagnostics.doctor` 的 Level 0/1 静态 CLI，Level 2 只由注册 workflow 调用；
- 严格 Job Schema、本机路径策略和 workflow 注册表；
- `%APPDATA%\Ansys`、`%TEMP%\.ansys` 和输出目录写探针；
- 单实例锁、启动前后进程快照、归属判断和安全清理；
- `scripts/windows/run-ansys-job.ps1` 唯一宿主入口；
- Solver/Meshing Doctor、Meshing round-trip、CGNS 验证、钢水完整 Meshing、求解和重载审计；
- SpaceClaim 固定批处理适配器、Doctor 和 Batterie 几何审计；
- 标准 `LaunchReport`、checkpoint、acceptance 和 process audit；
- 架构测试会阻止直接 PyFluent 调用、直接进程启动和第二个 Windows Ansys 入口。

尚待实现：

- Workbench 受信适配器；
- Batterie 内流道提取、网格和求解；
- 其他算例经测试后的显式 workflow 注册。

新算例应增加可测试的 workflow 并进入注册表，不应复制钢水案例代码，也不应重新创建直接
CLI 或 PowerShell 启动器。

当前文档以 `fluent_automation.local_ansys` 为规范路径；历史计划中的 `runtime.*` 名称仅记录
当时实现，不是新增代码位置。
