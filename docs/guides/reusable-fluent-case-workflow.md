# 可复用 Fluent 仿真案例工作流

## 1. 目的

本文把钢水案例中已经验证的方法抽象成适用于其他 CFD/传热案例的流程。它不把钢水的 VOF 参数硬编码到所有案例，而是复用启动、检查点、证据记录和分阶段验收结构。

新案例的目标不是“一次脚本运行到结束”，而是每个关键阶段都有可检查的输入、输出和停止条件。

## 2. 两层架构

### 2.1 仓库通用层

通用层负责：

- Fluent 启动和退出；
- 配置读取；
- 运行目录；
- transcript；
- checkpoint；
- 异常分类；
- 文件存在性与哈希；
- Mesh Check；
- 分阶段运行；
- case/data 保存和重读；
- JSON 验收报告。

通用层不知道“钢水”“换热器”或具体边界名称。

### 2.2 算例层

每个算例自行定义：

- 几何真值和实体角色；
- 命名边界；
- 网格策略和质量阈值；
- 物理模型；
- 材料和工况；
- 初始化方法；
- 短跑步数；
- 物理验收量；
- 最终保存条件。

## 3. 标准阶段

```text
00 source audit
01 geometry gate
02 surface mesh gate
03 volume mesh gate
04 launch gate
05 physics setup gate
06 initialization gate
07 short-run gate
08 extended-run gate
09 save gate
10 reload audit
```

每个阶段只在前一阶段通过后执行。

## 4. 标准运行目录

目录协议的规范来源是 [`examples/results/README.md`](../../examples/results/README.md)。Runner
要求 job 放在 `jobs/`，并为每次任务创建一个全新的 `run_root`：

```text
examples/results/
├─ jobs/
│  ├─ <job-name>.json
│  └─ <job-name>.result.json
├─ trusted_jobs/<unique-run>/
│  ├─ job.json
│  ├─ checkpoint.json
│  ├─ acceptance.json
│  ├─ process_audit.json
│  ├─ logs/
│  ├─ evidence/
│  │  ├─ launch_report.json
│  │  └─ <workflow-specific evidence>
│  ├─ artifacts/
│  ├─ solver/                  可选，保存 case/data
│  └─ postprocess/             可选，保存 CSV 和可视化
└─ <case_id>/                  算例输入副本、阶段基线和正式结果
```

`checkpoint.json`、`acceptance.json` 和 `process_audit.json` 是 Runner 根级产物，不放在
`evidence/`。案例可以在 `evidence/` 下增加阶段 checkpoint、转录和重载审计，但不能改变
Runner 根级协议。大型运行产物默认被 Git 忽略；仓库只提交 README、脚本、文档、配置模板
和小型测试数据。

## 5. 阶段门禁定义

### 5.1 Source Audit

记录：

- 原始路径；
- 文件类型、大小、修改时间；
- SHA-256；
- CAD/mesh/case 版本；
- 原件与工作副本哈希比较。

禁止直接覆盖源文件。

### 5.2 Geometry Gate

明确：

- 哪些 body 是物理流体域；
- 哪些是固体；
- 哪些是 BOI 或辅助体；
- inlet、outlet、wall、symmetry/interface 的位置；
- 单位、方向和包围盒；
- 是否需要 enclosure、subtract 或 internal volume extraction。

实体角色不清楚时停止，不能靠网格失败反推。

### 5.3 Mesh Gate

至少记录：

- cell zone 数量和类型；
- boundary zone 名称和类型；
- negative volume cells；
- minimum orthogonal quality；
- maximum skewness；
- cell count；
- 面网格孔洞、overlap 和 multi-connection 状态。

质量门必须按案例类型设定，不能所有案例共用同一个单元数。

### 5.4 Launch Gate

执行《本机 Fluent 唯一启动与故障分流手册》的 Level 0–2。启动失败时不能进入物理设置。

### 5.5 Physics Setup Gate

在开始初始化前保存机器可读设置摘要：

- solver type；
- steady/transient；
- models；
- materials；
- cell zones；
- boundary conditions；
- operating conditions；
- solution methods；
- monitors。

### 5.6 Initialization Gate

必须检查初始场是否符合物理目标。不同案例使用不同门禁：

- VOF：各相体积分数；
- 传热：温度范围和材料区域；
- 内流：初始速度、压力和湍流量；
- 组分：质量分数和总和；
- 旋转机械：参考系和转速。

### 5.7 Short-Run Gate

只运行少量迭代或时间步，用于确认：

- 流向正确；
- 边界开始影响域内；
- 物理界面/温度/压力产生合理响应；
- 没有发散、负体积或浮点异常；
- 关键守恒量方向正确。

### 5.8 Extended-Run Gate

短跑通过后才运行更长阶段，并比较关键量是否持续向合理方向演化。

### 5.9 Reload Audit

最终 case/data 必须在新会话中重新读取，确认：

- 文件能被当前 Fluent 版本读取；
- 物理模型和边界仍存在；
- 关键场量与保存前一致；
- 最终结果不是只存在于已退出会话内。

## 6. 钢水和内部管流换热器的门禁示例

| 阶段 | 钢水充型 | 换热器内部管流 | 完整共轭传热 |
|---|---|---|---|
| 几何 | `fluid` 唯一求解域，BOI 非物理域 | 提取蛇形管内部体积，两个圆孔为入口/出口 | 内部流体、金属管壁及其他传热域分别明确 |
| 初始化 | 域内 liquid VOF=0，入口=1 | 初始速度/压力合理 | 各区域初温、流体入口温度正确 |
| 短跑 | 入口附近出现 VOF 界面 | 流向正确、压降符号正确 | 热量开始跨固体/接口传递 |
| 延长 | 液相总体积增加 | 压降和质量不平衡趋稳 | 热侧与冷侧换热量接近 |
| 最终 | Flow Time、VOF、液相体积 | 压降、流量分布、质量守恒 | 出口温度、换热量、能量守恒、压降 |

## 7. 当前算例接口与未来阶段协议

当前可用的接入接口是 `WorkflowSpec`、`WorkflowContext`、`WorkflowResult` 和
`WorkflowRegistry`。每个案例在自己的 `registration.py` 中声明严格 mode、输入和参数字段，
handler 再用 `context.run_root` 编排案例阶段：

```python
WorkflowSpec(
    name="example_case.solve",
    application="fluent",
    mode="solver",
    input_fields=frozenset({"input_case"}),
    parameter_fields=frozenset({"iterations"}),
    handler=run_example_workflow,
    validator=validate_example_job,
)
```

Runner 负责 job/policy 校验、运行目录、权限探针、进程审计和根级产物；案例 handler 负责
物理阶段和硬验收。将 geometry/mesh/setup/initialize/short/extended/reload 进一步抽象为统一
`FluentCaseWorkflow` 阶段协议仍是未来工作，当前不得假设该类已经存在。

## 8. 新案例最小配置

下面的 YAML 是需求澄清清单，不是 Runner 接受的配置格式，也不能作为第二套 job schema：

```yaml
case_id: example_case
input:
  type: geometry
  path: input/model.stp
  unit: mm

launch:
  mode: solver
  dimension: 3
  precision: double
  processors: 4

geometry_truth:
  physical_fluid_regions: []
  solid_regions: []
  helper_regions: []
  required_boundaries: []

mesh_gate:
  negative_volume_cells: 0
  min_orthogonal_quality: 0.05
  max_skewness: 0.95

run_plan:
  short_stage: null
  extended_stage: null

acceptance:
  required_metrics: []
```

所有空项必须由案例负责人确认，脚本不能从文件名或预览图自动猜测工况。

## 9. 新案例开发顺序

1. 写清仿真目标和 QoI；
2. 建立几何真值清单；
3. 只读检查输入；
4. 完成几何工作副本；
5. 生成粗网格并通过最低质量门；
6. 运行 Fluent Doctor；
7. 配置最小物理模型；
8. 验证初始化；
9. 短跑并检查方向；
10. 延长运行；
11. 保存和重读；
12. 将成功参数写入文档和配置；
13. 最后才考虑长时间、高分辨率或参数化复算。

## 10. 不应通用化的内容

以下内容必须留在算例层：

- 钢水案例的 `liquid/mp` patch；
- 某个换热器的 inlet/outlet 名称；
- 材料物性；
- 时间步长和迭代数；
- 网格尺寸；
- 具体收敛阈值；
- 物理验收数值。

将这些内容错误地放进通用启动层，会让新案例“自动运行但物理错误”。

## 11. 当前实现状态

当前已经实现：

- `local_ansys.launcher` 唯一 Fluent 会话入口；
- 固定 PowerShell Runner、严格 job/policy、权限探针、单实例锁和进程归属审计；
- `WorkflowRegistry`、`WorkflowSpec`、`WorkflowContext` 和 `WorkflowResult` 注册接口；
- Solver/Meshing Doctor、Meshing round-trip、CGNS 验证；
- 钢水 `.scdoc` 到体网格、0/2/10 步求解和独立重载 workflow；
- Batterie 已批准 CAD 的测量、中心路径 Sweep 流体域、网格、等温求解和五阶段独立重载闭环；
- 汽车已批准 SCDOC 的几何审计、Fault-tolerant wrap 粗网格、稳态 SST 求解和独立重载闭环；
- 根级 checkpoint、acceptance、process audit 和 workflow 专属 evidence。

尚未实现通用 `FluentCaseWorkflow` 阶段编排器和 Workbench 受信适配器。目前各案例仍自行
编排几何与物理阶段；后续抽象不能把钢水 VOF 参数、换热器中心路径或汽车外流域语义上移到
通用层。当前能力等级和限制以 [`../current-capabilities.md`](../current-capabilities.md) 为准。
