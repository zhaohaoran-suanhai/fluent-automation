# Fluent Automation

这是一个以 Ansys Fluent 2024 R1 为核心、正在扩展 SpaceClaim 几何能力的本机自动化项目。
真实 Ansys 任务只有一个宿主执行入口：
`scripts/windows/run-ansys-job.ps1`。它只接收一个受约束的 job JSON，再由
`fluent_automation.cli.ansys_job` 组合工作流目录，并由
`fluent_automation.local_ansys.runner` 完成权限预检、工作流分派、进程审计和结果验收。
Journal/TUI 只能在受控 PyFluent 会话内执行；应用脚本不得直接启动 `fluent.exe` 或
`SpaceClaim.exe`。

## 项目结构

```text
src/fluent_automation/local_ansys/ 本机 Ansys 配置、启动、Runner、诊断和进程审计
src/fluent_automation/local_ansys/spaceclaim/ 通用 SpaceClaim 批处理适配器
src/fluent_automation/cases/       工程算例的几何、网格、物理语义与验收
src/fluent_automation/workflow_catalog.py 唯一 workflow 组合根
src/fluent_automation/cli/         内部 Python CLI 组合入口
examples/cases/             可提交的小型示例网格
examples/journals/          可提交的示例 journal
examples/steadytest_001/    独立 CGNS 算例封装
examples/steel_filling_001/ 已验证的钢水充型完整流程
examples/results/           本地运行结果，默认不提交
config/                     可提交的策略示例；本机策略默认不提交
scripts/windows/            唯一受信 PowerShell 入口
docs/current-capabilities.md 当前已验证能力与边界
docs/guides/                现行操作指南和防错手册
docs/archive/               历史设计和实施计划，默认不作为当前依据
AGENTS.md                    新 AI 会话自动读取的强制工作约定
```

本机 Ansys 执行能力只放在 `fluent_automation.local_ansys`，工程逻辑只放在
`fluent_automation.cases.<case_name>`；`examples` 保存操作手册和 job 示例。依赖方向固定为：

```text
local_ansys <- cases
local_ansys + cases <- workflow_catalog <- cli
```

仓库不保留旧导入路径兼容包；调用方必须直接使用上述实际职责模块。

### 脚本组织约定

- 可复用的核心逻辑必须放在 `src/fluent_automation/`，不能复制到入口脚本中。
- 跨平台 Python 入口脚本放在 `scripts/`。
- Windows 真实 Ansys 任务只允许使用 `scripts/windows/run-ansys-job.ps1`。
- Windows 包装脚本只负责参数传递、环境检查和调用 Python 入口，不得自行实现或复制
  Fluent 启动、许可证选择、超时及会话退出逻辑。
- 不新建含义模糊的根目录 `tools/`；如果以后增加其他平台的包装脚本，按平台建立
  `scripts/linux/` 等目录。

## 算例开发边界

新算例复用统一启动、运行目录、检查点和证据结构，但几何角色与物理设置必须由算例
独立确认。Batterie 换热器已验证的求解域是蛇形管道内部体积：两个圆孔分别作为
入口和出口，管道内表面作为壁面；不得重新建立外部空气 enclosure。

当前已真实验证钢水瞬态 VOF、Batterie 内部管流和汽车外流场三个 Agent 控制闭环。它们证明
不同几何族和物理阶段可以复用统一平台，不表示任意 CAD 能自动修复，也不表示最小闭环结果已达
工程精度。新会话先阅读 [`AGENTS.md`](AGENTS.md)、
[`docs/current-capabilities.md`](docs/current-capabilities.md) 和
[`docs/guides/agent-onboarding.md`](docs/guides/agent-onboarding.md)。

## 首次使用

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
python .\scripts\check_install.py
```

`.env.example` 不写入本机绝对路径。若 Fluent 不在 `PATH` 中，请在本地 `.env`
里设置：

```text
FLUENT_EXE=你的 Fluent 可执行文件路径
```

`.env` 是本机配置文件，默认不会提交。

## 唯一 Ansys 任务入口

PyFluent 是 Ansys 官方 Python 接口。由于本项目面向 Fluent 2024 R1，依赖固定为：

```text
ansys-fluent-core==0.37.0
```

不启动 Fluent 的静态检查：

```powershell
python -m fluent_automation.local_ansys.diagnostics.preflight --mode solver --level 0
python -m fluent_automation.local_ansys.diagnostics.doctor --mode solver --level 1
```

启动新的真实算例前，先阅读：

- `docs/guides/integrating-pyfluent-case.md`：把已有 PyFluent 脚本接入受信 workflow 的完整流程
- `docs/guides/fluent-local-launch-runbook.md`
- `docs/guides/reusable-fluent-case-workflow.md`

如果许可证、版本发现或 AWP_ROOT 设置不稳定，应先按启动手册完成错误分层，
不要直接切换到另一条启动路线并重新猜测许可证问题。

SpaceClaim 不在 `PATH` 中时，只在本机 `.env` 设置：

```text
SPACECLAIM_EXE=你的 SpaceClaim.exe 绝对路径
SPACECLAIM_SCRIPT_API=V241
SPACECLAIM_TIMEOUT_SECONDS=600
```

这三个字段不改变许可来源；不要为 SpaceClaim workflow 增加许可配置脚本。

真实 Solver、Meshing、SpaceClaim 和算例任务必须写成 job JSON，并只通过固定脚本执行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File `
  .\scripts\windows\run-ansys-job.ps1 `
  -Job .\examples\results\jobs\doctor-solver.json
```

先复制并填写本机策略；该文件已被 Git 忽略：

```powershell
Copy-Item .\config\ansys-runner.example.json .\config\ansys-runner.local.json
```

完整配置、job 范例、错误分类和产物说明见
[`docs/guides/ansys-trusted-job-runner.md`](docs/guides/ansys-trusted-job-runner.md)。
本机结果目录的分区、标准文件、保留和清理规则见
[`examples/results/README.md`](examples/results/README.md)。

固定 PowerShell 脚本内部只调用 `fluent_automation.cli.ansys_job`。这是内部实现目标，
日常使用仍只执行上面的 PowerShell 命令，不直接启动 Fluent 或案例 Python 文件。

## 已注册工作流

| workflow | mode | 用途 |
|---|---|---|
| `doctor.solver` | Solver | 启动、连接、版本和退出检查 |
| `doctor.meshing` | Meshing | Meshing 启动闭环 |
| `doctor.spaceclaim` | SpaceClaim batch | 固定 V241 脚本、版本、退出和进程审计 |
| `doctor.spaceclaim.geometry_ops` | SpaceClaim batch | 创建、测量、命名、保存和独立重载的 8 项基础能力门禁 |
| `doctor.spaceclaim.preprocess` | SpaceClaim batch | Stitch 探测、逐端口 Fill、内体积提取、边界命名和递归重载的 8 项前处理门禁 |
| `doctor.spaceclaim.sweep` | SpaceClaim batch | 圆截面沿连续多段轨迹 Sweep、体积、命名、保存重载和点包含的 8 项门禁 |
| `fluent_meshing.smoke` | Meshing | 网格读入、`check_mesh`、写出 |
| `cgns_validation.validate` | Solver | CGNS 导入、网格检查与 transcript 验收 |
| `steel_filling.mesh` | Meshing | 钢水几何的表面网格和体网格生成 |
| `steel_filling.solve` | Solver | 正确的钢水 0/2/10 步回归 |
| `steel_filling.reload_audit` | Solver | 最终 case/data 独立重载审计 |
| `batterie_heat_exchanger.geometry_audit` | SpaceClaim batch | 只读副本、拓扑清单、候选圆面和四视图；保持人工确认门禁 |
| `batterie_heat_exchanger.geometry_measure` | SpaceClaim batch | 直接测量环形端面、管径、壁厚、端口和内壁连通分量 |
| `batterie_heat_exchanger.geometry_build_fluid` | SpaceClaim batch | 仅在源哈希匹配 `approved_geometry.json` 时，从已验收中心路径构造单一 D20 内流体域 |
| `batterie_heat_exchanger.mesh` | Meshing | 为单一盘管内流体域生成表面网格和四面体体网格并执行质量门禁 |
| `batterie_heat_exchanger.solve` | Solver | 在已验收网格上设置等温水层流、Hybrid Initialization，并运行 1–10 次稳态迭代 |
| `batterie_heat_exchanger.reload_audit` | Solver | 在全新会话中重载最终 case/data，回读设置、迭代位置和有限压力场 |
| `car_external_aero.geometry_audit` | SpaceClaim batch | 只读审计汽车 SCDOC，输出稳定签名、拓扑、尺寸和固定视图 |
| `car_external_aero.geometry_prepare` | SpaceClaim batch | 按批准 FTM 路线输出 `car_body/wheels` 角色表面和 STL |
| `car_external_aero.mesh` | Meshing | 通过 FTM wrap、外部域和 material point 生成单一外部流体体网格 |
| `car_external_aero.solve` | Solver | 设置并运行 30 m/s、SST 的首轮稳态汽车外流场 |
| `car_external_aero.reload_audit` | Solver | 在全新会话中核对最终 case/data、设置、报告和监控历史 |

汽车当前基线是 216,595 单元、无边界层的粗网格自动化闭环，明确记录
`coarse_closure_ready=true`、`production_mesh_ready=false`。详细输入、阶段、求解门禁和独立
重载结果见 [`car_external_aero/README.md`](src/fluent_automation/cases/car_external_aero/README.md)。

2026-07-13 的宿主实测结果：Solver 与 Meshing 均连接到 `Ansys Fluent 2024 R1`；
钢水完整 Meshing 输出 4,210,077 字节网格；钢水第 0 步最大液相 VOF 为 0，
第 2 步有 40 个界面单元，第 10 步液相体积为 `4.364425891e-06 m³`；所有任务残留
进程审计均为 0。

SpaceClaim 三级 Doctor 已实现并注册；其本机实测结论以最新运行目录中的
`acceptance.json`、启动报告和 `process_audit.json` 为准。Batterie 审计即使机械验收成功，
仍应为 `truth_status=pending_review`，不能据此直接进入提取或网格。

2026-07-16 的 Batterie 直接测量已确认两个环形外露端面、外径 22 mm、内径
20 mm 和壁厚 1 mm。SpaceClaim 点包含审计进一步证明两列六层的 12 张直径 20 mm
截面全部为 `void_to_solid`：端口短内腔在第一截面处终止，后续盘管没有现成的贯通内腔。
因此 `ready_for_extraction=false`，不得采用“删除截面后直接 Volume Extract”的路线。

同日完成的只读中心路径审计已把 915 个面片归并为 15 个载体，并证明它们组成
15 边、16 节点、单连通、双端点、无分支的有序链。六个主圆弧均为 320°，总中心路径
长度约 7233.303 mm。随后 `doctor.spaceclaim.sweep` 通过 8/8 基础门禁，案例 workflow
已构造并重载验收单一 D20 连续流体实体：17 个面、2 个端面、15 个壁面，命名选择固定为
`fluid/inlet/outlet/wall`，辅助曲线和基准面均清零，`ready_for_meshing=true`。

同一流体域已由 `batterie_heat_exchanger.mesh` 生成 1,228,205 个四面体单元。Solver 侧独立
网格检查确认单一 `fluid` 单元域以及 `inlet/outlet/wall` 边界，最小正交质量 0.17、表面
最大偏斜度 0.46，因此 `ready_for_preliminary_flow=true`。`batterie_heat_exchanger.solve` 使用
`water-liquid`、层流、关闭能量方程、入口 `0.05 m/s`、出口 `0 Pa` 和静止无滑移壁面完成
5 次稳态流程验证。`ready_for_solver_smoke=true` 只表示设置、初始化、五次迭代及 case/data
写出成功，不表示收敛，也不支持定量压降或换热结论。当前没有边界层网格，不能据此声明
`ready_for_heat_transfer_accuracy=true`。

已知且获批的 Batterie CAD 可以由只读控制器恢复到最长一致证据链，并一次只生成一个待执行
job：

```powershell
python -m fluent_automation.cases.batterie_heat_exchanger.pipeline `
  --source "<known-cad.stp>" `
  --pipeline-root .\examples\results\batterie_heat_exchanger\pipelines\<run-id> `
  --results-root .\examples\results\batterie_heat_exchanger `
  --jobs-root .\examples\results\jobs
```

控制器不会启动 Ansys；将它打印的 job 交给唯一
`scripts/windows/run-ansys-job.ps1`，完成后再次运行同一命令。规范阶段是
`geometry_measure -> geometry_build_fluid -> mesh -> solve -> reload_audit`。新 CAD 或哈希变化会
返回 `manual_review_required`，不能自动继承批准。只有五阶段、独立重载、退出和进程门禁全部
通过才写 `pipeline-complete.json`；`complete` 不表示收敛，也不表示定量压降或换热有效。

2026-07-16 的真实闭环位于
`examples/results/batterie_heat_exchanger/pipelines/20260716_171008_approved/`；它采用
`geometry_measure/20260716_124443`、`geometry_build_fluid/20260716_133140`、
`meshing/20260716_140432`、`solve/20260716_162000` 和
`reload_audit/20260716_171008_approved-03`。独立重载确认第 5 次迭代、精确等温设置、
1,228,205 个有限 `SV_P@fluid` 值、`session.exit()` 确认返回，并在 Runner 清理后零残留进程。

### SpaceClaim 基础能力里程碑

`doctor.spaceclaim.preprocess` 已在 SpaceClaim 2024 R1 上完成一次真实的 9/9 闭环：
空心管创建与测量、Stitch 问题探测、两端 Fill、Volume Extract、边界命名、
SCDOC 保存、独立重载和实体点包含查询，同时本次任务残留进程为 0。因此当前仓库已具备
“可继续扩展的 SpaceClaim 前处理基础链路”，后续能力不需要重建启动器、Runner
或许可证路线。

这一通用 Doctor 结论不等于任意复杂 STEP 已能自动修复；Batterie 后续闭环依赖案例专属的
中心路径真值、批准契约和 Sweep 重建路线，不能从 Doctor 结果直接推导。
每项新的 SpaceClaim 操作都应先在无工程语义的可控夹具上确认 V241 API 契约，
再将通用能力放入 `local_ansys/spaceclaim`，将几何角色和验收放入对应
`cases/<case_name>`。详细扩展规则见
[`src/fluent_automation/local_ansys/spaceclaim/README.md`](src/fluent_automation/local_ansys/spaceclaim/README.md)。

仓库仍包含一个可提交的小型官方示例网格：

```text
examples\cases\lid_driven_cavity.msh
```

它可作为未来注册新 workflow 的测试输入；不要为它新增第二个宿主启动脚本。

## steadytest_001 CGNS 算例

`ANSYS_steadytest_001.cgns` 算例已独立封装在：

```text
examples\steadytest_001\
```

本地真实 CGNS 文件不提交。把路径写入 `cgns_validation.validate` job 的 `inputs.cgns`，
再通过固定入口执行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File `
  .\scripts\windows\run-ansys-job.ps1 `
  -Job .\examples\results\jobs\cgns-validation.json
```

## 常用检查命令

```powershell
python -m pytest
python -m ruff check .
python -m ruff format .
git diff --check
```
