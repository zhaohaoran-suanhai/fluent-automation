# Batterie 等温单相求解最小验证设计

## 目标

在已验收的内部管流体网格上完成 Fluent Solver 设置、初始化和少量迭代，证明
`SpaceClaim → Fluent Meshing → Fluent Solver` 链路可以正常推进。本阶段只验证求解流程，
不要求收敛，不评价压降或换热性能。

## 固定物理基线

- 三维、双精度、压力基、稳态；
- 单相 `water-liquid`；
- 层流模型；
- 能量方程关闭；
- `fluid`：水；
- `inlet`：速度入口，法向速度 `0.05 m/s`；
- `outlet`：压力出口，表压 `0 Pa`；
- `wall`：静止无滑移壁面；
- Hybrid Initialization；
- 默认运行 5 次迭代，job 必须显式给出 `iterations=5`，允许范围为 1–10。

上述参数只用于低成本流程验证，不代表设备真实工况。能量方程、给定壁温/热流、湍流、
边界层网格和网格无关性属于后续独立增量。

## 架构与接口

新增案例专属 workflow：

```text
batterie_heat_exchanger.solve
application=fluent
mode=solver
inputs={mesh}
parameters={iterations}
```

实现放在 `src/fluent_automation/cases/batterie_heat_exchanger/solver.py`，只保存换热器求解语义。
启动、环境配置、退出和进程审计继续复用 `local_ansys`；真实任务只通过
`scripts/windows/run-ansys-job.ps1` 执行，不增加第二个启动入口，不修改许可配置。

## 执行顺序

1. 校验输入为存在且非空的 `.msh.h5`，迭代数在 1–10 内。
2. 通过现有 Fluent launcher 启动 2024 R1 Solver。
3. 读取网格并执行 Mesh Check。
4. 查询单元域和边界域，要求恰好一个 `fluid`，且存在 `inlet/outlet/wall`。
5. 设置稳态压力基、层流、关闭能量方程。
6. 从 Fluent 材料库取得 `water-liquid` 并分配给 `fluid`。
7. 设置速度入口、压力出口和无滑移壁面，并回读关键设置。
8. Hybrid Initialization。
9. 运行指定的 5 次迭代，保留 Fluent 原生 transcript。
10. 查询入口和出口质量流量，写出最终 case/data。
11. 关闭本次会话并由 Runner 完成归属进程审计。

## 产物

新的 append-only 运行目录至少包含：

```text
checkpoint.json
acceptance.json
process_audit.json
evidence/
  launch_report.json
  solver-checkpoint.json
  solver-transcript.trn
  setup-audit.json
  mass-flow-audit.json
solver/
  batterie-isothermal-step-00005.cas.h5
  batterie-isothermal-step-00005.dat.h5
```

不得在仓库根目录写出 transcript、报告 `.out`、case/data 或清理脚本。

## 验收标准

`acceptance.ok=true` 必须同时满足：

- Mesh Check 完成且没有明确错误；
- 单元域仅为 `fluid`；
- `inlet/outlet/wall` 均存在且类型正确；
- `water-liquid`、层流、稳态和能量关闭可由设置 API 回读；
- 入口速度为 `0.05 m/s`，出口表压为 `0 Pa`，壁面为无滑移；
- Hybrid Initialization 完成；
- 实际完成指定的 5 次迭代；
- transcript 不含 divergence、floating-point exception 或 solver error；
- 残差信息和入口/出口质量流量可读取且为有限数；
- case/data 文件存在且非空；
- 本次归属进程 `remaining_pids=[]`。

不以残差达到收敛阈值、入口出口质量流量严格平衡或物理量达到稳定值作为本阶段门禁。

## 测试与版本兼容

先用单元测试定义输入校验、设置审计、transcript 解析、质量流量有限性和 acceptance 逻辑，
确认测试因功能缺失而失败后再实现。真实运行仅使用 Fluent 2024 R1 已验证的 Solver 设置/TUI
接口，避免使用只在后续版本出现的 Meshing Utilities。完成后执行定向测试、完整 pytest、Ruff、
`git diff --check`、PowerShell 语法检查和进程审计。

## 停止条件

完成 5 次迭代并写出有效 case/data 后立即停止，不继续追求收敛。若出现发散或数值异常，保留
失败运行目录，先诊断设置和网格，不自动增加迭代数，也不改变许可、流体域或网格角色来绕过失败。
