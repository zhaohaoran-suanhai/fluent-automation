# Batterie 等温 Solver 流程验证完成记录

**状态：** 2026-07-16 已完成。本文只记录最终有效实现与证据，不再作为待执行计划。

## 目标与边界

目标是在已验收的单一盘管内流体网格上证明 Solver 最小闭环：读取网格、检查网格、配置等温
单相水层流、初始化、运行 5 次稳态迭代、写出成对 case/data，并通过 Runner 的退出和进程
审计。该闭环不要求收敛，不支持定量压降或换热结论。

## 最终实现

- workflow：`batterie_heat_exchanger.solve`；
- 输入：非空 `.msh.h5`；参数：`iterations=1..10`；
- 设置：稳态压力基、`water-liquid`、层流、关闭能量方程、入口 `0.05 m/s`、出口表压
  `0 Pa`、静止无滑移壁面和 Hybrid Initialization；
- Fluent 2024 R1 使用已验证的 Settings API 完成网格读取、检查、初始化、迭代和 case/data
  写出；
- 质量流量使用有效的 `surface-massflowrate` 报告定义，并从归档 transcript 解析数值；
- Fluent 启动证据统一写入 `evidence/launch_report.json`；
- 文件读取、物理设置、求解、产物校验和进程清理使用不同的 Runner 错误阶段；
- `exit_confirmed=true` 和 `process_audit.json` 的 `remaining_pids=[]` 是成功硬门禁。

## 有效证据

最终成功运行：

```text
examples/results/batterie_heat_exchanger/solve/20260716_162000/
```

根级 `checkpoint.json` 与 `acceptance.json` 成功；五行稳态残差有限；入口/出口质量流量分别为
`0.015565039 kg/s` 和 `-0.0029162217 kg/s`；case/data 非空；进程无残留。五次迭代后的质量
不平衡属于本流程验证的已知边界，不能用于工程结论。

## 后续闭环

本阶段之后必须执行独立注册 workflow `batterie_heat_exchanger.reload_audit`，在全新 Solver
会话中重载成对 case/data，回读等温设置和第 5 次迭代位置，并验证 `fluid` 域压力场有限。
仓库级闭环由 `batterie_heat_exchanger.pipeline` 管理；只有
`geometry_measure -> geometry_build_fluid -> mesh -> solve -> reload_audit` 的一致证据链全部通过
才生成 `pipeline-complete.json`。complete 不表示收敛，也不表示换热有效。

所有真实 Ansys 执行仍只允许：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File `
  .\scripts\windows\run-ansys-job.ps1 -Job <job-json>
```

历史失败结果按 append-only 规则保留在忽略目录中，不再把其中的试验性 API 或无效报告类型
记录为推荐路线。

独立重载最终于 `reload_audit/20260716_171008_approved-03` 通过，完整五阶段标记位于
`pipelines/20260716_171008_approved/pipeline-complete.json`。
