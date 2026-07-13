# 钢水充型完整操作手册

本手册适用于 Ansys 2024 R1，目标是从本机提供的钢水几何开始，得到可验证的
10 步钢水充型结果。源文件通过 `steel_filling.mesh` job 的 `inputs.geometry` 显式传入：

```json
{
  "schema_version": 1,
  "application": "fluent",
  "mode": "meshing",
  "workflow": "steel_filling.mesh",
  "inputs": {"geometry": "<allowed-input-root>/model-2-symm.scdoc"},
  "output_root": "<results-root>/UNIQUE_steel_mesh",
  "parameters": {}
}
```

不要跳过第 0、2、10 步验收。Fluent 能正常迭代并不等于充型物理正确；本案例曾出现整个流体域液相体积分数恒为 1、但仍完成 10 步的错误结果。

## 1. 正确流程总览

```text
源 SCDOC
  → SpaceClaim 只读核对并保存工作副本
  → Fluent Meshing / Watertight Geometry
  → 只保留 fluid 作为物理求解区域
  → 写出 steel-filling-new.msh.h5
  → Fluent Solver 读取 template-v241.cas.h5
  → Replace Mesh
  → 核对模型、材料、边界
  → Hybrid Initialization
  → 对 fluid patch：liquid volume fraction = 0
  → 第 0 步门禁
  → 运行 2 步并检查界面
  → 再运行 8 步并检查液相体积增长
  → 写出 case/data 并重新读取审计
```

## 2. 前置检查

### 2.1 软件和许可证

确认已安装并能从 Launcher 启动：

- SpaceClaim 2024 R1；
- Fluent Meshing 2024 R1；
- Fluent Solver 2024 R1；
- Premium 许可证；
- 3D、Double Precision、4 processes。

仓库 `.env` 应至少包含：

```dotenv
FLUENT_EXE=<Fluent 2024 R1 可执行文件绝对路径>
FLUENT_VERSION=24.1.0
FLUENT_DIMENSION=3ddp
FLUENT_NPROCS=4
FLUENT_GUI=false
FLUENT_LICENSE_SERVER=<可选：你有权使用的许可证来源>
```

许可证来源只在本机 `.env` 或受控环境变量中配置，不写入脚本和仓库文档。正式脚本
复用仓库统一启动实现，不另建启动器。

### 2.2 基准文件

以下文件必须存在：

```text
examples/results/steel_filling_001/full_workflow/20260712_212118/
├─ geometry/cleaned_geometry.scdoc
├─ meshing/steel-filling-new.msh.h5
└─ solver/template-v241.cas.h5
```

`template-v241.cas.h5` 只作为已核对物理设置的来源；网格必须通过 Replace Mesh 换成 `steel-filling-new.msh.h5`。

## 3. SpaceClaim：几何核对

详细清单见 [`geometry/geometry_checklist.md`](geometry/geometry_checklist.md)。操作原则是“核对，不重做”。

1. 启动 SpaceClaim 2024 R1。
2. 打开 `model-2-symm.scdoc`。
3. 在结构树中确认只有两个实体：`fluid`、`BOI1`。
4. 在 Groups/命名选择中确认：`inlet`、`outlet`、`wall_in`、`symmetry1`、`symmetry2`。
5. 将 `BOI1` 临时隐藏，检查 `fluid` 是连续、封闭的实际流动体积。
6. 将 `fluid` 临时隐藏，只显示 `BOI1`，确认它只是内部局部尺寸控制体，不是要被求解的第二流体区域。
7. 核对单位为 mm，包围盒约为 `940 × 1410 × 413.947 mm`。
8. 不执行移动、旋转、缩放、布尔减法、合并、重新抽取流体域或创建 enclosure。
9. 如果实体、命名选择、方向和包围盒均正确，直接另存工作副本 `cleaned_geometry.scdoc`；不做几何修改也是正确的清洗结果。

任一实体角色无法确定时停止，不要靠试画网格猜测流体域。

## 4. Fluent Meshing：生成网格

详细参数和 GUI 检查点见 [`meshing/meshing_runbook.md`](meshing/meshing_runbook.md)。

### 4.1 GUI 路线

1. 打开 Fluent Launcher，选择 **Meshing**。
2. 选择 3D、Double Precision、4 Meshing Processes，启动。
3. 在 Workflow 中选择 **Watertight Geometry**。
4. 在 **Import Geometry** 中选择 `cleaned_geometry.scdoc`：
   - Length Unit：`mm`；
   - Import Named Selections：开启；
   - 执行 Import Geometry。
5. 导入后必须看到 `fluid` 和 `BOI1` 两个对象以及五个命名选择。
6. 在 **Add Local Sizing / Generate the Surface Mesh** 阶段设置基准表面参数：
   - Min Size：`5 mm`；
   - Max Size：`30 mm`；
   - Growth Rate：`1.2`；
   - Curvature Normal Angle：`18°`；
   - Cells Per Gap：`3`。
7. 生成表面网格并检查孔洞、交叉面和命名丢失。
8. 经过验证的快速基准没有应用 BOI 局部加密；在区域识别前排除 `BOI1`，只允许 `fluid` 进入物理区域创建。不要把 BOI 创建成第二个 fluid region。
9. **Describe Geometry** 选择 `Only fluid regions with no voids`，不封盖，不创建 enclosure。
10. **Update Boundaries** 后核对：
    - inlet → velocity-inlet；
    - outlet → pressure-outlet；
    - wall_in → wall；
    - symmetry1、symmetry2 → symmetry。
11. **Update Regions** 后必须只有一个物理 fluid cell zone。
12. **Generate the Volume Mesh**：
    - Fill With：`tetrahedral`；
    - Max Cell Length：`30 mm`；
    - Growth Rate：`1.2`。
13. 运行 Mesh Check 和质量报告。
14. 通过后写出 `steel-filling-new.msh.h5`。

### 4.2 自动化路线

在仓库根目录运行：

```json
{
  "schema_version": 1,
  "application": "fluent",
  "mode": "meshing",
  "workflow": "steel_filling.mesh",
  "inputs": {
    "geometry": "<repo-root>/examples/results/steel_filling_001/full_workflow/20260712_212118/geometry/cleaned_geometry.scdoc"
  },
  "output_root": "<results-root>/UNIQUE_steel_mesh",
  "parameters": {}
}
```

将 JSON 保存到 `examples/results/jobs/steel-mesh.json`，然后运行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File `
  .\scripts\windows\run-ansys-job.ps1 -Job .\examples\results\jobs\steel-mesh.json
```

基准网格验收值：142,848 cells、1 cell zone、最小 Orthogonal Quality `0.18386958`、最大表面 Skewness `0.33468196`、无负体积。

## 5. Fluent Solver：正确初始化和求解

完整设置表见 [`solver/physics_setup.md`](solver/physics_setup.md)。

### 5.1 GUI 路线

1. 从 Launcher 启动 **Solution**：3D、Double Precision、4 Solver Processes。
2. `File → Read → Case...`，读取 `template-v241.cas.h5`。
3. `File → Replace Mesh...`，选择 `steel-filling-new.msh.h5`。
4. 执行 `Mesh → Check`，确认无负体积且只有一个 fluid cell zone。
5. 逐项核对：
   - General：Pressure-Based、Transient、Gravity `(0,-9.81,0) m/s²`；
   - Models：Explicit VOF，air 主相、liquid 次相；SST k-ω；
   - Materials：air 和 gangye/liquid 参数；
   - inlet：法向速度 `0.74 m/s`，liquid volume fraction `1`；
   - outlet：Gauge Pressure `0 Pa`，回流 liquid fraction `0`；
   - wall_in：stationary no-slip；
   - symmetry1、symmetry2：symmetry。
6. 在 `Solution → Initialization` 选择 **Hybrid Initialization**，点击 Initialize。
7. 初始化完成后点击 **Patch...**：
   - Phase/Domain：`liquid`；
   - Variable：`Volume Fraction`；
   - Cell Zones：只勾选 `fluid`；
   - Value：`0`；
   - 点击 Patch。
8. 立即做第 0 步检查：`Results/Reports → Volume Integrals`，分别求 `liquid volume fraction` 在 `fluid` 上的 Minimum 和 Maximum；两者都必须为 0。
9. 设置 Time Step Size `0.001 s`、Number of Time Steps `2`、Max Iterations/Time Step `20`，运行 2 步。
10. 第 2 步检查：
    - 绘制 liquid volume fraction contour；
    - 入口邻近区域应出现 `0 < liquid-vof < 1` 的界面；
    - 液相总体积必须大于 0。
11. 将 Number of Time Steps 改为 `8`，继续运行到总计 10 步。
12. 第 10 步检查：液相总体积必须大于第 2 步，Flow Time 必须为 `0.01 s`。
13. 写出最终 case/data，再重新读取检查入口、出口和域内 VOF。

如果第 0 步最大液相体积分数不是 0，立即停止；这表示 patch 目标或相选择错误。

### 5.2 推荐自动化路线

创建新的运行目录，不覆盖基准：

```json
{
  "schema_version": 1,
  "application": "fluent",
  "mode": "solver",
  "workflow": "steel_filling.solve",
  "inputs": {
    "template_case": "<allowed-input-root>/template-v241.cas.h5",
    "mesh": "<results-root>/UNIQUE_steel_mesh/artifacts/steel-filling.msh.h5"
  },
  "output_root": "<results-root>/UNIQUE_steel_solve",
  "parameters": {"iterations": 20}
}
```

保存 job 后通过固定入口执行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File `
  .\scripts\windows\run-ansys-job.ps1 -Job <job-json>
```

workflow 会自动：读取模板、Replace Mesh、Mesh Check、核对入口相分数、Hybrid Initialization、只 patch `fluid`、写第 0 步快照、运行 2 步、检查界面、再运行 8 步、检查体积增长并写最终文件。

PyFluent 2024 R1 内部 patch 参数为：

```text
domain="liquid"
variable="mp"
cell_zones=["fluid"]
value=0.0
```

GUI 中的对应变量名称仍显示为 Volume Fraction；结果字段名称为 `liquid-vof`。

## 6. 如何判断成功

运行目录至少应包含：

```text
evidence/
├─ solver_checkpoint.json
├─ acceptance.json
└─ transcripts/solver-*.trn
solver/
├─ steel-filling-initialized.cas.h5
├─ steel-filling-initialized.dat.h5
├─ steel-filling-step-00002.cas.h5
├─ steel-filling-step-00002.dat.h5
├─ steel-filling-step-00010.cas.h5
└─ steel-filling-step-00010.dat.h5
```

`acceptance.json` 中以下字段必须全部为 true：

```json
{
  "initial_domain_empty": true,
  "interface_after_2_steps": true,
  "liquid_volume_increased_after_2_steps": true,
  "liquid_volume_increased_by_10_steps": true,
  "ok": true
}
```

现行基准 `20260713_094213_runtime-validation` 的数值为：

| 状态 | liquid-vof 最小值 | 最大值 | 界面单元数 | 液相总体积 m³ |
|---|---:|---:|---:|---:|
| 第 0 步 | 0 | 0 | 0 | 0 |
| 第 2 步 | 0 | 0.7125343 | 40 | 1.5879534e-6 |
| 第 10 步 | 0 | 1 | 22 | 4.3644259e-6 |

## 7. 已知非阻塞问题

模板 case 带有旧报告 `l_height`，其表达式 `height` 不存在。它会产生报告警告，但不是本次 VOF 物理错误的原因。手工操作时可在 Report Definitions/Report Files 中删除 `l_height` 及其旧输出；不要用它判断充型高度。正式验收只使用本手册规定的 VOF 和液相总体积门禁。

## 8. 禁止事项

- 不要交换 `fluid` 和 `BOI1`。
- 不要为这个模型重新创建 enclosure 或重新抽取流体域。
- 不要把 BOI 当成第二个求解区域。
- 不要只看残差或“计算完成”就宣布成功。
- 不要在 Hybrid Initialization 后省略液相清零 patch。
- 不要使用已删除的旧直接续算脚本或旧 10 步结果。
- 不要覆盖下载目录中的源文件。
