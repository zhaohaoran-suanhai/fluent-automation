# Ansys 受信任务运行器操作手册

## 1. 适用范围

本手册是本仓库在 Windows 本机执行真实 Ansys 任务的操作入口。当前已经支持：

- Fluent Solver 启动检查；
- Fluent Meshing 启动检查；
- 已有 `.msh.h5` 的 Meshing 读入、检查和写出；
- `.cgns` 网格的 Solver 导入与质量转录验证；
- 已核对 `.scdoc` 的钢水 Watertight Geometry 表面/体网格生成；
- 钢水充型 0/2/10 步回归；
- 钢水最终 case/data 的独立重载审计；
- SpaceClaim 2024 R1 受控批处理 Doctor；
- Batterie STEP 的只读审计、获批流体域构造、Fluent Meshing、等温 Solver 流程验证；
- Batterie 最终 case/data 的全新 Solver 会话重载审计；
- 已批准 Batterie CAD 的可恢复五阶段 job 生成与完整证据链门禁。

Workbench 尚未注册；未来仍必须复用同一个 job 协议、PowerShell 入口、策略文件、进程归属
规则和产物结构，不能建立平行启动路线。

## 2. 为什么必须使用固定入口

Fluent GUI 和同一套 PyFluent 脚本在宿主环境中能够正常启动，但普通 Agent 沙箱不能写入
`%APPDATA%\Ansys`。Ansys Licensing Client 因此无法创建运行期端口文件，表现出来像是
许可证初始化失败。

这不是 case、网格、并行核数或 Fluent 安装本身的问题。2026-07-13 已完成对照实验：

- 在受限环境直接运行 job：写探针失败，分类为 `execution_environment_blocked`，没有启动
  任何新 Ansys 进程；
- 通过固定宿主入口运行同一个 job：Solver 和 Meshing 均连接到 Ansys Fluent 2024 R1；
- 固定入口没有修改许可证服务、Licensing Settings 或许可证文件。

因此真实任务只允许使用：

```text
scripts/windows/run-ansys-job.ps1
```

禁止新增每算例 PowerShell、直接 `fluent.exe -i`、任意 `powershell -Command` 或独立 Python
启动器。Python 中真正的 PyFluent 会话启动只集中在
`fluent_automation.local_ansys.launcher`；Runner 位于 `fluent_automation.local_ansys.runner`，
固定 PowerShell 入口内部调用 `fluent_automation.cli.ansys_job`。

## 3. 首次本机配置

### 3.1 Python 与 Fluent 配置

确认仓库虚拟环境存在，并在本机 `.env` 中配置 Fluent：

```dotenv
FLUENT_EXE=D:\...\v241\fluent\ntbin\win64\fluent.exe
FLUENT_VERSION=24.1.0
FLUENT_DIMENSION=3ddp
FLUENT_NPROCS=4
FLUENT_GUI=false
```

`.env` 只在本机保存，不提交。`FluentConfig` 读取它时不会再把配置永久注入 Python 进程，
从而避免不同任务之间的环境串扰。

### 3.2 Runner 策略

复制策略示例：

```powershell
Copy-Item .\config\ansys-runner.example.json .\config\ansys-runner.local.json
```

填写绝对路径：

```json
{
  "schema_version": 1,
  "ansys_install_roots": ["D:/path/to/ANSYS Inc"],
  "input_roots": [
    "C:/path/to/fluent-automation",
    "C:/Users/USER/Downloads"
  ],
  "output_root": "C:/path/to/fluent-automation/examples/results",
  "max_concurrent_jobs": 1,
  "process_exit_grace_seconds": 15,
  "allow_owned_process_cleanup": true
}
```

约束如下：

- `ansys_install_roots` 只用于识别本次新建的 Ansys 进程；
- `input_roots` 是允许读取的文件根目录；
- `output_root` 是唯一结果根目录；
- 第一阶段固定单任务运行；
- 清理只作用于“启动后新增、位于安装根目录、启动前不存在”的进程；
- 本机策略不包含许可证正文、账号、令牌或服务器密码，并被 Git 忽略。

Runner 不会修改 `ansyslmd.ini`、Windows 许可证服务或 Licensing Settings。

### 3.3 SpaceClaim 配置

需要运行 SpaceClaim workflow 时，在本机 `.env` 添加：

```dotenv
SPACECLAIM_EXE=<ANSYS_INSTALL_ROOT>/v241/scdm/SpaceClaim.exe
SPACECLAIM_SCRIPT_API=V241
SPACECLAIM_TIMEOUT_SECONDS=600
```

这些字段只定位已安装程序和脚本 API，不设置许可源。SpaceClaim 脚本由注册 workflow 固定，
job 不能传入任意脚本路径。

## 4. 静态检查与真实检查

不启动 Fluent 的检查可以直接在受限环境执行：

```powershell
.\.venv\Scripts\python.exe -m fluent_automation.local_ansys.diagnostics.preflight --mode solver --level 0
.\.venv\Scripts\python.exe -m fluent_automation.local_ansys.diagnostics.doctor --mode solver --level 1
```

真实 Level 2 检查必须写 job。例如 `doctor.solver`：

```json
{
  "schema_version": 1,
  "application": "fluent",
  "mode": "solver",
  "workflow": "doctor.solver",
  "inputs": {},
  "output_root": "C:/path/to/repo/examples/results/trusted_jobs/UNIQUE_doctor_solver",
  "parameters": {"level": 2}
}
```

job 必须放在：

```text
examples/results/jobs/
```

该目录默认被 Git 忽略。每次 `output_root` 必须使用新的、尚不存在的目录；Runner 使用
append-only 语义，不覆盖失败或成功的历史证据。

## 5. 唯一执行命令

在仓库根目录运行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File `
  .\scripts\windows\run-ansys-job.ps1 `
  -Job .\examples\results\jobs\doctor-solver.json
```

固定脚本只有 `-Job` 参数。它不能接收 exe、Python 文件、shell 命令、环境变量字典或工作
目录。Agent 的持久权限也应只授予这个精确脚本前缀，不应授予通用 Python 或
`powershell -Command`。

## 6. Job 协议

所有 job 固定包含七个顶层字段：

| 字段 | 说明 |
|---|---|
| `schema_version` | 第一阶段固定为 `1` |
| `application` | `fluent` 或 `spaceclaim` |
| `mode` | Fluent 使用 `solver`/`meshing`；SpaceClaim 使用 `batch` |
| `workflow` | 必须是代码注册表中的精确名称 |
| `inputs` | 输入字段必须与 workflow 声明完全一致 |
| `output_root` | 必须位于策略结果根目录且尚不存在 |
| `parameters` | 参数字段必须与 workflow 声明完全一致 |

未知字段、缺失字段、额外输入、额外参数、未注册 workflow、越界路径和已有输出目录都会
在 Ansys 启动前被拒绝。job 不能包含 `command`、`shell`、`exe`、`python_file` 或任意代码。

## 7. 已注册工作流

### 7.1 Doctor

```text
doctor.solver:  mode=solver,  inputs={}, parameters={level}
doctor.meshing: mode=meshing, inputs={}, parameters={level}
doctor.spaceclaim: application=spaceclaim, mode=batch, inputs={}, parameters={}
doctor.spaceclaim.sweep: application=spaceclaim, mode=batch, inputs={}, parameters={}
```

Fluent 受信 Doctor 固定要求 `level=2`，成功条件是进程启动、PyFluent 连接、版本可读和退出
完成。SpaceClaim Doctor 执行仓库内固定 V241 脚本，要求版本产物、脚本输出、启动报告和进程
退出审计完整。

### 7.2 Batterie 几何审计、构造与网格

```text
batterie_heat_exchanger.geometry_audit:
  application=spaceclaim
  mode=batch
  inputs={source_geometry}
  parameters={}

batterie_heat_exchanger.geometry_measure:
  application=spaceclaim
  mode=batch
  inputs={source_geometry}
  parameters={}

batterie_heat_exchanger.geometry_build_fluid:
  application=spaceclaim
  mode=batch
  inputs={source_geometry, measurement, centerline_surface_inventory, geometry_approval}
  parameters={}

batterie_heat_exchanger.mesh:
  application=fluent
  mode=meshing
  inputs={geometry}
  parameters={}

batterie_heat_exchanger.solve:
  application=fluent
  mode=solver
  inputs={mesh}
  parameters={iterations}

batterie_heat_exchanger.reload_audit:
  application=fluent
  mode=solver
  inputs={case_data}
  parameters={expected_iterations}
```

输入必须是 `.stp` 或 `.step`。工作流复制源文件并校验前后 SHA-256，再由固定 SpaceClaim
脚本生成 `audit.scdoc`、`geometry_manifest.json`、`candidate_openings.json` 和四个 PNG 视图。
成功只证明证据完整；`truth_status` 固定为 `pending_review`，`ready_for_extraction` 固定为
`false`。人工确认流路数量、两个真实端口和连通性之前，不得进入构造、网格或求解。详细操作见
[`spaceclaim-geometry-audit.md`](spaceclaim-geometry-audit.md)。

`geometry_measure` 通过 SpaceClaim V241 API 直接测量环形端面、内外径、壁厚、端口签名和内壁
连通分量，并生成中心路径和占据证据。它始终保持 `ready_for_extraction=false`，只有独立的
`geometry_build_fluid` 有权在单一 D20 实体、边界命名、辅助几何清零和保存重载全部通过后设置
`ready_for_meshing=true`。

`geometry_build_fluid` 在启动 SpaceClaim 前必须校验 `geometry_approval`。当前批准清单是
`src/fluent_automation/cases/batterie_heat_exchanger/approved_geometry.json`；只有源文件 SHA-256、
案例 ID、契约版本和 `centerline-sweep-d20-v1` 路线全部精确匹配才可继续。新 CAD 或内容变化
返回 `manual_review_required`，不得借用旧批准。通过门禁后，固定 V241 脚本才在空白文档中
重建已验收中心路径并 Sweep，且不修改源 STEP。`batterie_heat_exchanger.mesh` 只接受该 SCDOC，生成表面/四面体体网格，写出
`batterie-internal-fluid.msh.h5`，再切换到 Solver 执行 Mesh Check 和域清单审计。Fluent 2024 R1
不通过 `session.meshing_utilities` 做查询；不要把该版本差异另写成第二条启动路线。

`batterie_heat_exchanger.solve` 只接受存在且非空的 `.msh.h5`，并要求显式给出整数
`iterations=1..10`。固定基线为稳态压力基、`water-liquid`、层流、关闭能量方程、入口
`0.05 m/s`、出口表压 `0 Pa`、静止无滑移壁面和 Hybrid Initialization。2026-07-16 的五次
迭代验证 job 为：

```json
{
  "schema_version": 1,
  "application": "fluent",
  "mode": "solver",
  "workflow": "batterie_heat_exchanger.solve",
  "inputs": {
    "mesh": "C:/Users/25335/Documents/GitHub/fluent-automation/examples/results/batterie_heat_exchanger/meshing/20260716_140432/artifacts/batterie-internal-fluid.msh.h5"
  },
  "output_root": "C:/Users/25335/Documents/GitHub/fluent-automation/examples/results/batterie_heat_exchanger/solve/20260716_162000",
  "parameters": {"iterations": 5}
}
```

该阶段不需要重新运行 SpaceClaim 或 Meshing。`ready_for_solver_smoke=true` 只证明设置、初始化、
五次迭代、有限残差/质量流量和 case/data 写出闭环成功；它不要求收敛，不代表定量压降有效，
也不代表换热计算有效，因为能量方程仍关闭。

最终成功基线位于 `solve/20260716_162000/`。Fluent 2024 R1 的 Solver 侧网格读取和稳态迭代
使用生成的 Settings API；原生 `compute()` 只打印命名报告并返回 `None`，所以质量流量从已归档
transcript 的 `inlet-mass-flow`/`outlet-mass-flow` 段解析。更早的失败目录按 append-only 规则保留，
不得覆盖或删除。

`batterie_heat_exchanger.reload_audit` 必须在另一个全新 Solver 会话中读取成对、非空的
`.cas.h5/.dat.h5`，回读等温设置、预期迭代位置、case/data 有效状态，并在 `fluid` 域读取有限
压力场。它生成 `evidence/reload-audit.json` 和标准 `evidence/launch_report.json`，且退出失败
或 `process_audit.json` 有残留都会使阶段失败。

### 7.3 Batterie 已批准分阶段流水线

控制器只检查 append-only 证据并生成下一份 job，不导入 PyFluent、不启动 SpaceClaim/Fluent：

```powershell
python -m fluent_automation.cases.batterie_heat_exchanger.pipeline `
  --source "<known-cad.stp>" `
  --pipeline-root .\examples\results\batterie_heat_exchanger\pipelines\<run-id> `
  --results-root .\examples\results\batterie_heat_exchanger `
  --jobs-root .\examples\results\jobs `
  --iterations 5
```

每次调用只会出现三类结果：复用同一 `pending` job、报告 `failed` 并要求显式
`--retry-failed`，或在证据齐全时报告 `complete`。打印出的 job 必须仍由唯一命令执行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File `
  .\scripts\windows\run-ansys-job.ps1 -Job <printed-job-json>
```

执行后再次运行原控制器命令。固定顺序为 `geometry_measure -> geometry_build_fluid -> mesh ->
solve -> reload_audit`。控制器采用最长一致上游引用链，不会因一个更新但孤立的结果目录跳过
前置门禁；五阶段全部通过后才写 `pipeline-complete.json`。complete 不表示收敛，不表示定量
压降有效，也不表示换热有效。

同一个 pipeline root 还绑定源哈希、批准清单和 `iterations`。已有 pending/complete 状态后改变
迭代数会返回 `configuration_mismatch`，必须使用新的 pipeline root，不能让新参数复用旧 job。

当前真实完成证据为
`examples/results/batterie_heat_exchanger/pipelines/20260716_171008_approved/pipeline-complete.json`，
其 reload 阶段指向 `reload_audit/20260716_171008_approved-03`。该重载在 Fluent 2024 R1 中
确认迭代位置 5、`data_valid=true`、精确等温设置、1,228,205 个有限 `SV_P@fluid` 值、
`exit_confirmed=true` 和 `remaining_pids=[]`。

### 7.4 Meshing round-trip

```text
fluent_meshing.smoke: mode=meshing, inputs={mesh}, parameters={}
```

输入必须是存在的 `.msh.h5`。工作流执行：

1. 在 Meshing 模式读入网格；
2. 调用 2024 R1 Meshing TUI 的 `mesh.check_mesh()`；
3. 写出 `artifacts/meshing-roundtrip.msh.h5`；
4. 要求输出存在且非空。

注意：Solver 模式的检查 API 是 `mesh.check()`，Meshing 模式是 `mesh.check_mesh()`；两者
不能混用。

### 7.5 CGNS 网格验证

```text
cgns_validation.validate: mode=solver, inputs={cgns}, parameters={}
```

输入必须是存在的 `.cgns`。工作流以单进程 Solver 启动，在 `artifacts/` 生成受控 journal，
读取 CGNS 网格并把 Mesh Check/质量输出写入 `evidence/validate-cgns.trn`。成功条件是转录中
出现网格检查和质量信息，且没有失败标记；它不执行物理求解。

### 7.6 钢水体网格

```text
steel_filling.mesh: mode=meshing, inputs={geometry}, parameters={}
```

输入必须是已核对的 `.scdoc`。当前工作流固定执行：

1. 初始化 Watertight Geometry workflow，并按 `mm` 导入几何和 Named Selections；
2. 删除已确认仅用于 sizing 的 BOI 辅助体，生成表面网格；
3. 按“only fluid regions with no voids”创建区域；
4. 只对流体区生成 tetrahedral 体网格；
5. 写出 `artifacts/steel-filling.msh.h5` 和 Meshing checkpoint。

几何角色、BOI 名称、尺寸和流体域判断属于钢水案例，不得上移到通用 Meshing smoke。

### 7.7 钢水求解

```text
steel_filling.solve:
  mode=solver
  inputs={template_case, mesh}
  parameters={iterations}
```

输入扩展名分别为 `.cas.h5` 和 `.msh.h5`。正确流程固定为：

1. 读取已验证模板 case；
2. Replace Mesh；
3. mesh check；
4. 检查入口 `liquid volume fraction = 1`；
5. Hybrid Initialization；
6. 只对 `fluid` 单元域 patch：相 `liquid`、变量 `mp`、值 `0`；
7. 第 0 步要求域内最大液相 VOF 为 0；
8. 时间步长固定 `0.001 s`，先运行 2 步；
9. 第 2 步要求出现界面单元且液相总体积增加；
10. 再运行 8 步，第 10 步要求液相总体积继续增加；
11. 写出 initialized、step 2 和 step 10 的 case/data。

不得把整个流体域初始化成液相 1，也不得修改流体域角色来“让网格通过”。

### 7.8 钢水重载审计

```text
steel_filling.reload_audit:
  mode=solver
  inputs={case_data}
  parameters={}
```

输入是 `.cas.h5`，同目录必须存在同名 `.dat.h5`。审计要求：

- case/data 能由独立新会话读入；
- 存在 VOF/volume-fraction 相场；
- 场数据可读取；
- 入口液相 VOF 为 1。

模板中的 `l_height` 报告定义引用了不存在的 `height` 表达式，重载时会产生警告。它是模板
遗留报告项，可在后续整理模板时删除或重建，但不影响上述 VOF、入口和场数据验收，也不应
被误判为求解失败。

## 8. 标准产物

结果根目录、子目录职责、保留和清理协议统一见
[`examples/results/README.md`](../../examples/results/README.md)。

成功运行目录至少包含：

```text
job.json
checkpoint.json
acceptance.json
process_audit.json
evidence/
  launch_report.json
artifacts/ 或 solver/
```

- `job.json`：Runner 归一化后的任务；
- `checkpoint.json`：最终状态、失败阶段或成功产物索引；
- `acceptance.json`：workflow 的物理或文件验收；
- `process_audit.json`：启动前后快照、本次归属 PID、自然退出/终止/残留清单；
- `launch_report.json`：启动参数、连接版本和退出状态；
- job 旁的 `*.result.json`：启动前失败报告，或指向运行目录 checkpoint 的指针。

判断成功不能只看“Ansys 窗口打开了”或进程退出码；必须同时检查 checkpoint、acceptance、
目标文件和 `remaining_pids=[]`。

## 9. 错误分类与处理

| `failure_stage` | 含义 | 首要处理 |
|---|---|---|
| `job_validation` | Schema、注册表、路径、已有输出或单实例锁失败 | 修正 job/策略，不启动 Ansys |
| `execution_environment_blocked` | `%APPDATA%\Ansys`、`%TEMP%\.ansys` 或输出父目录不可写 | 使用固定宿主入口，不改许可证 |
| `process_start` | exe 或进程创建失败 | 检查 `.env` 与安装路径 |
| `licensing_checkout` | 已有明确许可证 checkout 证据 | 核对用户已有授权配置 |
| `pyfluent_connection` | 进程存在但 gRPC/server-info 连接失败 | 检查启动报告与超时 |
| `file_read` | 已连接后文件读取失败 | 检查路径、格式、版本和完整性 |
| `mesh_or_geometry` | 网格 API、拓扑或质量检查失败 | 检查 Meshing API 与网格本身 |
| `physics_setup` | 材料、模型、区域或边界设置失败 | 检查算例定义 |
| `solver_execution` | 迭代、发散或数值异常 | 检查初值、时间步、物理和网格 |
| `artifact_validation` | 工作流完成但验收或输出不完整 | 读取 acceptance 与产物索引 |
| `process_cleanup` | 本次归属进程在宽限和清理后仍存在 | 只处理审计列出的归属 PID |

出现 `execution_environment_blocked` 时，Runner 已保证没有启动 Fluent。此时不要改核数、case、
journal 或许可证源；应改用固定宿主入口。Runner 永远不按进程名批量结束 Ansys，也不关闭
任务开始前已有的用户 GUI。

## 10. 钢水案例复现顺序

1. 为 `doctor.solver` 创建唯一输出目录名并运行；
2. 为 `doctor.meshing` 创建唯一输出目录名并运行；
3. 运行 `fluent_meshing.smoke`，确认 Meshing 基础闭环；
4. 对已核对的 SCDOC 运行 `steel_filling.mesh`；
5. 用生成的体网格运行 `steel_filling.solve`；
6. 从求解输出取得 `solver/steel-filling-step-00010.cas.h5`；
7. 为 reload audit 新建 job，输入指向该 case；
8. 运行 `steel_filling.reload_audit`；
9. 汇总各阶段 acceptance 和 process audit。

2026-07-13 本机基准值：

```text
initial maximum liquid VOF = 0
step 2 interface cells      = 40
step 2 liquid volume        = 1.5879534486698571e-06 m³
step 10 liquid volume       = 4.3644258913672075e-06 m³
inlet liquid VOF            = 1
steel_filling.mesh bytes    = 4210077
remaining owned PIDs        = []
```

数值可以因版本、网格或设置的受控变更而变化；物理门禁含义不能降低或删除。

## 11. 新增可复用 workflow

完整的现有 PyFluent 脚本拆分、代码骨架、测试和主机验收步骤见
[`integrating-pyfluent-case.md`](integrating-pyfluent-case.md)。新算例不能通过 job 指向任意
Python 文件。新增 workflow 的顺序是：

1. 本机配置、启动、权限探针、进程审计或通用诊断能力放入
   `src/fluent_automation/local_ansys/`；
2. 几何角色、网格策略、物理设置和案例验收放入
   `src/fluent_automation/cases/<case_name>/`；
3. 在案例自己的 `registration.py` 声明精确 mode、输入字段和参数字段；
4. 只在 `fluent_automation.workflow_catalog` 调用各包的注册函数；
5. 所有会话必须通过 `fluent_automation.local_ansys.launcher`，不得直接调用
   `pyfluent.launch_fluent`；
6. 使用假会话验证 API 顺序、输入角色和验收条件，再通过 Runner 的路径、进程归属和产物测试；
7. 先做 Doctor，再做最小文件闭环，最后做物理闭环；
8. 文档记录输入角色、边界角色和不可接受的错误路线。

依赖方向只有一条：

```text
local_ansys <- cases
local_ansys + cases <- workflow_catalog <- cli
```

仓库不保留旧导入路径兼容层；禁止重新建立第二份启动器、注册表或案例转发包。

SpaceClaim/Workbench 适配器必须遵守：源几何和源工程只读；在结果目录创建副本；明确声明
允许的可执行文件；记录输出几何/工程；不得覆盖用户原文件。Batterie 换热器案例的流体域是
蛇形管道内部体积，两圆孔是入口/出口，管内表面是壁面；外部空气 enclosure 路线不得恢复。

## 12. 开发者验证

修改 Runner 或 workflow 后至少运行：

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check .
git diff --check
```

同时用 PowerShell 解析器检查唯一入口：

```powershell
$errors = $null
[System.Management.Automation.Language.Parser]::ParseFile(
  (Resolve-Path '.\scripts\windows\run-ansys-job.ps1'),
  [ref]$null,
  [ref]$errors
) | Out-Null
if ($errors.Count -ne 0) { $errors; exit 1 }
```

架构测试会阻止新的直接 PyFluent 调用、直接进程启动器、会话自行退出调用和第二个 Windows
Ansys 入口。

本指南描述当前路径；历史设计与实施计划中的旧模块名只反映其编写时的仓库状态。
