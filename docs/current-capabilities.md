# 当前能力与功能边界

本文记录仓库当前已经真实验证的能力、可复用路线和明确限制。新会话先读取根目录
[`AGENTS.md`](../AGENTS.md)，再用本文选择对应案例和详细指南。历史设计与实施计划位于
[`archive/`](archive/README.md)，默认不作为当前实施依据。

## 1. 平台边界

当前宿主基线是 Ansys 2024 R1，已接入：

- SpaceClaim 2024 R1/V241 批处理脚本；
- Fluent Meshing 2024 R1；
- Fluent Solver 2024 R1；
- `ansys-fluent-core==0.37.0`。

Windows 上的真实 Ansys 任务只有一个入口：

```text
scripts/windows/run-ansys-job.ps1 -Job <job-json>
```

Runner 只接受已注册 workflow，负责 job/policy 校验、权限探针、运行目录、应用启动、进程归属、
根级 checkpoint/acceptance 和进程清理。工程几何、网格、材料、边界、求解顺序和物理验收始终
留在 `src/fluent_automation/cases/<case_name>/`。

平台已经通用化的能力包括：

- Solver、Meshing、SpaceClaim Doctor；
- 固定应用发现、版本和并行核数配置；
- append-only 结果目录和输入哈希；
- mesh/case/data 的读写和非空检查；
- 网格质量、区域和边界清单；
- 初始化、迭代/时间步、报告和结构化验收；
- 全新 Fluent 会话中的独立重载；
- 只清理本次 Runner 创建的归属进程。

Workbench、Mechanical、System Coupling 和其他 Ansys 应用尚没有受信适配器。

## 2. 已验证闭环

### 2.1 钢水充型

参考：[钢水充型案例](../src/fluent_automation/cases/steel_filling/README.md)

- 输入为已清洗 SCDOC；唯一物理流体域是 `fluid`，BOI 不是流体域；
- Fluent Meshing 生成表面和体网格；
- Solver 使用瞬态 VOF，域内初始液相体积分数为 0，入口液相体积分数为 1；
- 第 0、2、10 步检查液相增长；
- 最终 case/data 在独立会话中重载审计。

该闭环证明已清洗铸型几何、Meshing、瞬态 VOF 和阶段门禁能够由 Agent 经仓库脚本控制，不能
自动推广为任意自由液面或铸造工艺模型。

### 2.2 Batterie 换热器内部流道

参考：[Batterie 换热器案例](../src/fluent_automation/cases/batterie_heat_exchanger/README.md)

- 对指定 STEP 进行只读测量和人工真值批准；
- 不修复原装配中的虚假内腔，而是在空白文档中按已批准中心路径 Sweep D20 流体体；
- 得到单一 `fluid` 实体及 `inlet/outlet/wall`；
- 生成 1,228,205 个四面体单元并完成 Solver mesh check；
- 等温单相水层流运行 5 次稳态迭代，写出并独立重载 case/data；
- 已批准 CAD 可以通过五阶段只读控制器恢复最长一致证据链。

当前网格没有棱柱边界层，能量方程关闭。`pipeline-complete.json` 只证明几何、网格、求解、重载
和进程证据形成一致闭环，不表示收敛、定量压降有效或换热性能有效。

### 2.3 汽车外流场

参考：[汽车外流场案例](../src/fluent_automation/cases/car_external_aero/README.md)

- 对指定 SCDOC 进行只读审计，用版本化批准契约绑定单位、轴、车身、车轮和参考面积；
- 采用 `fluent_fault_tolerant_wrap_v1`，由 SpaceClaim 输出角色表面，Fluent FTM 创建外部域；
- 使用外部 enclosure、material point 和 hexcore 得到单一 `external-fluid`；
- 粗闭环网格为 216,595 个单元，最小正交质量 0.062，最大偏斜度 0.79885869，无负单元；
- Solver 使用 30 m/s 空气、稳态 SST，先 50 步一阶再 150 步二阶；
- 质量不平衡、阻力/升力、`Cd/Cl`、残差和 case/data 通过最小闭环门禁；
- 全新 Solver 会话独立回读最终设置、报告、数据和 200 步监控历史。

该网格没有边界层，证据明确为 `coarse_closure_ready=true`、
`production_mesh_ready=false`。它证明汽车外流场自动化最小闭环，不支持工程级气动精度、目标
`y+` 或网格无关性结论。

## 3. 已验证的几何路线

| 几何族 | 已验证路线 | 参考案例 |
| --- | --- | --- |
| 已清洗、已明确唯一流体域的实体 | 直接 Fluent Meshing | 钢水充型 |
| 拓扑已知、可由路径和截面重建的内部流道 | SpaceClaim 中心线 Sweep 后 Meshing | Batterie |
| 复杂多实体外部表面、共形三角化不稳定 | SpaceClaim 角色表面 + Fluent FTM wrap | 汽车 |
| 已有 mesh/case/CGNS | 直接读入、mesh check、求解或重载 | CGNS/Doctor/现有案例 |

SpaceClaim 能打开或重载一个实体，不等于 Fluent 一定能生成封闭共形表面网格。新的复杂 CAD
必须先只读审计，再根据证据选择布尔、重建或 FTM 路线，不能默认为任意 CAD 自动修复。

## 4. 新案例可行性

### 可以直接复用基础设施

- 已有 Fluent mesh/case/CGNS 的基本稳态或瞬态检查；
- 干净单流体实体的管道、弯管、方腔、台阶流等；
- 简化圆柱、球体、车辆或建筑外流场；
- 与钢水相近、边界和相态已明确的基础 VOF 填充；
- 给定壁温或热流的单流体传热流程验证。

“直接复用”仍要求建立或扩展案例 package，明确材料、边界、模型和验收；它不表示只修改 job
字段就能获得正确物理结果。

### 需要新的路线开发和真实验证

- 新的复杂装配体语义识别或几何修复；
- 多固体共轭传热；
- 旋转机械、MRF、滑移网格、动网格和重叠网格；
- 可压缩激波、燃烧、化学反应、辐射、DPM；
- 周期边界、复杂多孔介质和双向流固耦合；
- 生产级边界层、目标 `y+` 和网格无关性流程。

### 当前不能自动承诺

- 任意 CAD 的无人监督修复和工程语义识别；
- 自动选择物理模型并证明工程正确；
- 无人工批准地继承另一份 CAD 的几何角色；
- 自动把最小闭环提升为生产网格或实验相关性结论；
- 未经验证的 Ansys/PyFluent 版本兼容。

## 5. 结果等级

| 标记或结论 | 准确含义 |
| --- | --- |
| `complete` | 当前 workflow 的结构化门禁和产物通过 |
| `pipeline-complete.json` | 分阶段输入引用、退出和证据形成同一条闭环链 |
| `coarse_closure_ready=true` | 粗网格足以验证几何到 Solver 的自动化链路 |
| `production_mesh_ready=true` | 只有案例定义的生产网格门禁全部满足时才允许声明 |
| 数值收敛 | 必须由残差、守恒量和目标报告的案例门禁单独证明 |
| 工程有效 | 还需要网格无关性、模型适用性和必要的实验/基准验证 |

文件非空、进程退出码为 0 或能够在 Fluent 中打开，都不能单独替代上述门禁。

## 6. 新案例参考选择

| 新任务特征 | 首选参考 |
| --- | --- |
| 已清洗体网格、瞬态多相填充 | `steel_filling` |
| 已知路径和截面的内部流道 | `batterie_heat_exchanger` |
| 复杂多实体外流场、需要 wrap | `car_external_aero` |
| 已有 CGNS，只需导入和网格验证 | `cgns_validation` |
| 只验证本机应用和文件 API | 对应 Solver/Meshing/SpaceClaim Doctor |

开始实施前按[新 Agent 会话接入指南](guides/agent-onboarding.md)完成任务分类和停止条件检查。
