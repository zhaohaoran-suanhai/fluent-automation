# CAE 前处理半自动闭环设计

## 目标

在 `fluent-automation` 中建立一个面向 CAE/CFD 前处理的半自动闭环实验台。第一版以
`Batterie circ Ø400 200ht.stp` 换热器模型为实验对象，目标是让 Agent 生成实验目录、
操作指南、策略文件和质量报告模板；用户在 Ansys/Fluent/SpaceClaim 中按指南手动执行
关键操作，再把网格质量结果填回或导出给 Agent 判断。

第一版要跑通的是流程闭环，而不是一次性实现全自动几何修复或网格优化。

```text
case.yaml
→ 生成 round 目录和 Fluent 操作指南
→ 用户在 Ansys/Fluent 中执行导入、网格和质量检查
→ 填回 mesh_quality.json
→ 质量门判断 pass/fail
→ 生成下一轮策略或最终报告
```

## 背景

项目已有 Fluent journal、CGNS 导入验证、transcript 检查和算例隔离结构。现有架构已经将
`src/fluent_automation` 的通用能力和 `examples/steadytest_001` 的具体算例分开。

新的前处理闭环应延续这个边界：

- 通用前处理能力放在 `src/fluent_automation/preprocess`。
- 具体实验 case 放在 `examples/preprocess_cases`。
- 本地运行结果放在 `examples/results/preprocess`，默认不提交。
- 大模型文件不提交，只通过 `case.yaml` 引用本机路径。

## 范围

### 第一版要做

- 定义半自动前处理 case 配置。
- 为 `batterie_heat_exchanger` 生成可复现实验目录。
- 生成面向用户学习 Fluent 的 `operation_guide.md`。
- 生成 `strategy.json` 和 `mesh_quality_template.json`。
- 支持用户填回质量结果后执行质量门判断。
- 根据失败类型生成下一轮 `remediation.json` 或 `final_report.md`。
- 保留第三方几何检查接口，但不在第一版阻塞流程。

### 第一版不做

- 不自动启动 Fluent Meshing 完整导入 STEP。
- 不自动修复 CAD 或删除特征。
- 不从零实现网格生成器。
- 不引入 OpenCASCADE、CGAL、Gmsh 或 ML 作为必需依赖。
- 不提交 `Batterie circ Ø400 200ht.stp` 本体。
- 不把 Fluent 学习说明写成泛泛教程；只写与本 case 闭环相关的操作步骤。

## 推荐目录

```text
src/fluent_automation/preprocess/
  __init__.py
  case_config.py
  reports.py
  quality_gate.py
  strategy.py
  experiment.py

examples/preprocess_cases/batterie_heat_exchanger/
  README.md
  case.yaml
  rounds/
    round_00_baseline/
      operation_guide.md
      strategy.json
      mesh_quality_template.json

examples/results/preprocess/
  batterie_heat_exchanger/
    round_00_baseline/
    round_01_agent/
    final_report.md

tests/preprocess/
  test_case_config.py
  test_quality_gate.py
  test_strategy.py
  test_experiment.py
```

`examples/preprocess_cases` 保存可提交的实验定义和模板；`examples/results/preprocess`
保存本机运行产物，默认不提交。

## 核心数据模型

### CaseConfig

`case.yaml` 是半自动闭环的入口。它只保存可以复现实验决策的信息，不保存大文件内容。

```yaml
case_id: batterie_heat_exchanger
input:
  type: geometry
  format: step
  path: C:\Users\25335\Downloads\batterie-chaude-froide-circulaire-1 1 STP\Batterie circ Ø400 200ht.stp
  unit: mm

simulation_intent:
  physics: internal_cfd
  goal: learn_fluent_preprocessing_and_run_semi_auto_loop
  qoi:
    - pressure_drop
    - flow_distribution
  protected_regions:
    - inlet
    - outlet
    - tube_walls
  allowed_defeaturing_regions: []

mesh_plan:
  initial_workflow: fluent_meshing_manual
  target_mesh_size: null
  boundary_layer_required: false

quality_gate:
  require_surface_mesh: true
  require_volume_mesh: false
  negative_volume_cells: 0
  min_orthogonal_quality: 0.10
  max_skewness: 0.95
  cell_count_budget: 3000000

retry_policy:
  max_rounds: 3
  stop_if_same_bad_cluster_repeats: true
```

第一版允许 `target_mesh_size` 为 `null`，因为换热器模型的合理尺寸需要用户在 Fluent/Ansys
中观察几何尺度后确定。Agent 需要在操作指南中提醒用户记录所选尺寸。

### Strategy

`strategy.json` 记录本轮建议动作。第一版策略主要是操作指导，不直接执行 Fluent。

```json
{
  "round": 0,
  "mode": "manual_ansys",
  "workflow": "fluent_meshing_or_spaceclaim_manual_import",
  "actions": [
    {
      "step": "import_geometry",
      "tool": "Ansys Fluent Meshing or SpaceClaim",
      "reason": "baseline run should establish whether the STEP can be imported"
    },
    {
      "step": "inspect_geometry",
      "tool": "Ansys/SpaceClaim",
      "record": ["body_count", "surface_count", "obvious_open_edges", "small_features"]
    },
    {
      "step": "generate_initial_mesh",
      "tool": "Fluent Meshing",
      "record": ["workflow", "global_size", "local_size", "cell_count"]
    }
  ]
}
```

### MeshQualityReport

`mesh_quality.json` 是用户手动填回或从 Fluent 报告中整理出来的结构化质量记录。

```json
{
  "round": 0,
  "tool": "manual_ansys",
  "geometry_import": {
    "succeeded": null,
    "notes": ""
  },
  "surface_mesh": {
    "generated": null,
    "max_skewness": null,
    "bad_face_count": null,
    "notes": ""
  },
  "volume_mesh": {
    "generated": null,
    "cell_count": null,
    "negative_volume_cells": null,
    "min_orthogonal_quality": null,
    "max_skewness": null,
    "notes": ""
  },
  "bad_clusters": [],
  "attachments": []
}
```

`null` 表示用户尚未填写或该阶段尚未执行。质量门应区分“失败”和“数据缺失”，不要把缺失值当成通过。

### QualityGateResult

质量门只判断当前证据是否足够通过，不推测未填写结果。

```json
{
  "pass": false,
  "status": "incomplete",
  "failed_gates": [],
  "missing_metrics": [
    "geometry_import.succeeded",
    "surface_mesh.generated"
  ],
  "recommendation": "complete the baseline Fluent operation guide before judging mesh quality"
}
```

## 操作指南设计

每个 round 生成一份 `operation_guide.md`，同时服务两个目的：

1. 指导用户学习 Fluent/Ansys 前处理基本流程。
2. 指导用户收集 Agent 闭环所需的结构化证据。

baseline guide 应覆盖：

- 打开 Ansys/Fluent Meshing 或 SpaceClaim。
- 导入 STEP 几何。
- 观察模型单位、尺度、body 数量和明显小特征。
- 判断先走 Watertight 还是 Fault-tolerant workflow；若不确定，baseline 记录实际选择。
- 设置初始全局尺寸或采用工具默认建议。
- 尝试生成 surface mesh。
- 若 surface mesh 成功，尝试生成 volume mesh。
- 执行 mesh check / mesh quality。
- 把关键指标填入 `mesh_quality.json`。

指南中应避免“你应该知道 Fluent 怎么做”这类跳步说明。每一步都要明确要记录什么。

## 闭环行为

### Round 0：Baseline

目标是建立原始模型在最直接前处理方式下的表现。

输出：

- `operation_guide.md`
- `strategy.json`
- `mesh_quality_template.json`

用户执行后，将模板复制或填写为 `mesh_quality.json`。

### Round 1 到 Round 3：Agent 策略轮

Agent 根据上一轮 `mesh_quality.json` 生成下一轮策略：

| 观察结果 | 下一轮建议 |
| --- | --- |
| 几何无法导入 | 改用 SpaceClaim 检查/修复，记录导入错误 |
| surface mesh 失败 | 优先几何检查、surface wrapper 或 fault-tolerant workflow |
| volume mesh 失败 | 检查 surface mesh 质量、尺寸过渡和薄间隙 |
| min orthogonal quality 低 | 降低增长率、局部加密或处理窄缝 |
| max skewness 高 | 检查小面、短边、sliver face 或局部尺寸 |
| cell count 超预算 | 放宽局部尺寸、减少不必要小特征解析 |
| 同一 bad cluster 重复出现 | 停止盲目重试，生成升级报告 |

### Final Report

最终报告总结：

- 输入模型。
- 每轮操作。
- 每轮关键质量指标。
- 是否通过质量门。
- 质量变化趋势。
- 如果失败，停止原因和人工建议。
- 用户在 Fluent 流程中学到或完成的关键步骤。

## 第三方检查扩展点

方案文档和前期讨论指出，只依赖 Ansys/SpaceClaim 可能不够全面。第一版不引入第三方依赖，
但接口要预留。

```text
GeometryHealthReport
  ├─ ansys_manual_observations
  ├─ step_text_statistics
  ├─ opencascade_report    # future
  ├─ stl_mesh_report       # future
  └─ reference_mesher_report # future
```

增量路线：

1. 第一版：用户手动观察 + STEP 文本统计。
2. 第二版：加入轻量 STEP 统计，例如 `ADVANCED_FACE`、`CLOSED_SHELL`、`EDGE_CURVE`。
3. 第三版：加入 OpenCASCADE/FreeCAD/OCP 几何健康检查。
4. 第四版：加入 Gmsh/Netgen 参考网格或 PyMeshFix/CGAL faceted mesh 检查。

第三方报告只作为交叉证据，不替代 Ansys 网格质量报告。

## 错误处理

- 缺少 `case.yaml`：报告配置文件不存在。
- 输入模型路径不存在：阻止真实 round 初始化，但允许 dry-run 生成示例模板。
- `mesh_quality.json` 缺字段：质量门返回 `status=incomplete`。
- 指标类型错误：报告字段名和期望类型。
- 超过最大轮数：生成 final report，不继续重试。
- 同一 bad cluster 重复失败：生成升级报告。

## 测试策略

第一版测试只覆盖纯 Python 和文件生成行为，不依赖真实 Fluent。

必须覆盖：

- `case.yaml` 解析。
- 本机绝对路径可以保存在 case 配置中，但模型文件本体不提交。
- round 目录生成。
- `mesh_quality_template.json` 包含必填指标。
- 质量门能区分 pass、fail 和 incomplete。
- 策略生成能根据失败指标给出下一轮动作。
- final report 能从多轮记录生成。

真实 Fluent/Ansys 操作作为人工集成验证，记录在 `examples/results/preprocess`。

## 验收标准

第一版完成后，应满足：

- 可以从 `batterie_heat_exchanger/case.yaml` 初始化 baseline round。
- 用户无需读总方案文档，也能按 `operation_guide.md` 完成一次 Fluent 前处理尝试。
- 用户填写 `mesh_quality.json` 后，质量门能给出明确 pass/fail/incomplete。
- 如果失败，系统能生成下一轮策略或停止原因。
- 所有自动化测试和 ruff 检查通过。

## 非目标

本设计不承诺第一轮就能得到可求解网格。它先建立实验闭环和证据链，为后续自动化 Fluent、
第三方几何检查和策略优化提供稳定接口。

