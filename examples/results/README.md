# 本地仿真结果目录

`examples/results/` 是本仓库唯一的本机仿真结果根目录。真实 Ansys 任务产生的 job 快照、
启动证据、网格、case/data、报告和可视化产物统一写入这里，避免污染仓库根目录或算例源码目录。

除本 README 和 `.gitkeep` 外，本目录默认被 Git 忽略。不要使用 `git add -f` 提交大型网格、
case/data、本机绝对路径、日志或许可证相关内容。

## 目录职责

```text
examples/results/
├── README.md                 本目录约定
├── jobs/                     本机 job JSON 和 Runner 结果指针
├── trusted_jobs/             通过受信 Runner 执行的诊断与回归证据
└── <case_id>/                算例专属输入副本、阶段产物和正式结果
```

- `jobs/`：保存传给唯一 Runner 的结构化 job JSON，以及 Runner 写回的
  `*.result.json` 指针。job 可能包含本机绝对路径，因此默认不提交。
- `trusted_jobs/`：保存 Solver/Meshing/SpaceClaim Doctor、最小闭环和物理回归结果，用于证明
  本机 Ansys、统一启动层和具体 workflow 可以协同工作。它不是源码目录，也不是待执行任务队列。
  `doctor.spaceclaim.preprocess` 的最新成功运行属于有价值的基础能力证据；其 JSON、SCDOC、
  启动报告和进程审计应作为一个整体保留。
- `<case_id>/`：保存某个算例的几何工作副本、网格基线、求解结果、后处理和阶段证据。
  这里的源文件副本只用于复现与审计，不能成为用户原始几何或工程文件的唯一副本。

## 唯一执行入口

Windows 上的真实 Ansys 任务只通过以下入口执行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File `
  .\scripts\windows\run-ansys-job.ps1 `
  -Job .\examples\results\jobs\<job-name>.json
```

job 的 `output_root` 必须满足以下条件：

- 位于本机策略允许的 `examples/results/` 下；
- 使用语义清晰且唯一的新目录名；
- 运行前尚不存在，不能覆盖或复用历史运行目录；
- 不接受任意 Python、Shell、exe、工作目录或环境变量字典。

推荐使用 `<YYYYMMDD_HHMMSS>_<purpose>` 或同等明确的唯一名称。具体算例只选择已注册的
workflow，不得自行实现第二条 Fluent 启动路线。

## 标准运行产物

受信 Runner 创建的运行目录通常包含：

| 路径 | 作用 |
|---|---|
| `job.json` | 本次 job 的规范化快照 |
| `checkpoint.json` | 当前或最终阶段、成功状态和关键产物索引 |
| `acceptance.json` | workflow 的网格或物理验收结果 |
| `process_audit.json` | 本次归属进程、自然退出和残留进程审计 |
| `evidence/launch_report.json` | Fluent 的版本、模式、连接、工作目录和退出状态 |
| `evidence/spaceclaim-launch-report.json` | SpaceClaim 的版本、模式、工作目录和退出状态 |
| `evidence/` | transcript、阶段检查点和详细验收证据 |
| `artifacts/` | 网格、导出文件和通用 workflow 产物 |
| `solver/` | 初始化及关键时间步的 case/data |
| `postprocess/` | CSV、图片和其他可视化结果 |

Fluent 根据模板自动生成的相对路径文件也必须留在本次运行目录中。例如报告 `.out`、自动
transcript 和清理辅助文件不应出现在仓库根目录。报告定义无效时，其文件只能作为诊断证据，
不能代替 `acceptance.json` 中的明确物理验收。

## 验收与保留规则

进程退出码为 0 不能单独证明仿真有效。保留为基准的结果至少应检查：

- `checkpoint.json` 的 `ok` 为 `true` 且阶段为 `complete`；
- `acceptance.json` 中的网格或物理门禁全部通过；
- `process_audit.json` 中本次归属的 `remaining_pids` 为空；
- 关键网格、case/data 或报告实际存在且大小合理；
- 必要时在独立新会话中重新读取最终产物。

本目录默认采用 append-only 语义：不覆盖、不复用，也不由脚本自动删除成功或失败证据。
只有在用户明确授权整理时才能清理，并且必须先完成以下检查：

1. 确认没有正在使用目标文件的 Ansys、Fluent、Meshing、SpaceClaim 或 Workbench 进程；
2. 检查保留的 job、文档和脚本没有引用待删除路径；
3. 保留当前输入基线、最新有效 Meshing/Solver 回归和必要的 Doctor 证据；
4. 优先删除已被新结果取代的重复 case/data、失败路线、过时 smoke 结果和失去对应运行目录的 job；
5. 清理后重新核对 acceptance、引用完整性、目录大小和 Git 状态。

## 禁止存放的内容

- 许可证文件、登录令牌、账号密码或其他密钥；
- 用户原始几何、Workbench 工程或 SpaceClaim 文件的唯一副本；
- 与算例和运行证据无关的人工临时文件；
- 仓库级启动脚本、通用 Python 模块或需要提交的正式文档；
- 为绕过唯一 Runner 而创建的 journal、批处理或第二套启动器。

需要提交的算例代码放在 `src/fluent_automation/cases/<case_name>/`，操作指南放在 `docs/guides/`，
Windows 包装脚本放在 `scripts/windows/`。本目录只保存本机运行输入副本、运行证据和仿真产物。

## 本机已验证基线索引

当前能力等级和跨案例限制以
[`docs/current-capabilities.md`](../../docs/current-capabilities.md) 为准。本目录中的大型结果默认
不提交；以下路径只用于本机追溯，不能成为仓库知识的唯一副本。

### Batterie 换热器

Batterie 几何审计使用
`examples/results/batterie_heat_exchanger/geometry_audit/<run-id>/`。审计完成但尚未人工确认时，
`acceptance.json` 应为 `truth_status=pending_review`、`ready_for_extraction=false`；这不是失败，
也不是允许直接进入提取或网格的信号。

2026-07-16 的当前有效 Batterie 交付基线为：

- `geometry_build_fluid/20260716_133140/`：单一 D20 连续流体实体，`ready_for_meshing=true`；
- `meshing/20260716_140432/`：1,228,205 单元内部管流网格；顶层 checkpoint、acceptance、
  Solver Mesh Check 和进程审计完整通过，结论为 `ready_for_preliminary_flow=true`、
  `ready_for_heat_transfer_accuracy=false`。
- `solve/20260716_162000/`：使用 `water-liquid`、层流、关闭能量方程和固定入口/出口条件的
  5 次稳态流程验证；根级 checkpoint/acceptance 成功且 `remaining_pids=[]`。
  `ready_for_solver_smoke=true` 只表示设置、初始化、迭代和文件写出闭环，不表示收敛、定量
  压降有效或换热性能有效。历史失败/验收失败目录是同一调试链的 append-only 证据，必须保留。

完整闭环另外使用：

- `batterie_heat_exchanger/reload_audit/<run-id>/`：全新 Solver 会话的 case/data、设置、迭代位置、
  压力场、退出和进程审计；
- `batterie_heat_exchanger/pipelines/<run-id>/pipeline-state.json`：可恢复控制器的当前状态；
- `batterie_heat_exchanger/pipelines/<run-id>/pipeline-complete.json`：五阶段一致证据链的最终标记。

### 汽车外流场

2026-07-17 的当前有效汽车交付基线为：

- `car_external_aero/geometry_audit/20260716-11/`：源 SCDOC 的稳定签名、单位、拓扑、坐标候选、
  参考面积和固定视图审计；
- `car_external_aero/geometry_prepare/20260716-21/`：按已批准
  `fluent_fault_tolerant_wrap_v1` 输出 `car_body/wheels` 角色表面和合并 STL；
- `car_external_aero/mesh/20260717-05/`：216,595 单元、单一 `external-fluid`、无负单元、
  最小正交质量 0.062、最大偏斜度 0.79885869，并完成 canonical case 和新会话网格重载；
- `car_external_aero/solve/20260717-09/`：30 m/s、SST、50+150 步稳态流程，质量流量、阻力、
  升力、`Cd/Cl`、残差和 case/data 门禁通过；
- `car_external_aero/reload_audit/20260717-04/`：全新 Solver 会话回读最终设置、六个报告、
  216,595 个压力值和 1–200 步监控历史，退出和进程审计通过。

汽车网格明确为 `coarse_closure_ready=true`、`production_mesh_ready=false`，没有边界层，不能
作为工程级气动或网格无关性结论。详细案例语义见
[`car_external_aero/README.md`](../../src/fluent_automation/cases/car_external_aero/README.md)。

`pipeline-complete.json` 只证明 `geometry_measure -> geometry_build_fluid -> mesh -> solve ->
reload_audit` 的仓库接入闭环；`complete` 不表示收敛，也不表示换热准确性。

2026-07-16 当前有效闭环是 `pipelines/20260716_171008_approved/`，最终 reload 证据是
`reload_audit/20260716_171008_approved-03/`。其中 `ready_for_reload=true`、迭代位置为 5、
1,228,205 个 `SV_P@fluid` 值有限、`exit_confirmed=true` 且 `remaining_pids=[]`。

后续清理时应将 SCDOC、最终 `.msh.h5`、原始 transcript、acceptance 和进程审计作为一个
证据链保留。更早的兼容性排查运行可在用户明确授权整理时按本文件规则处理。
