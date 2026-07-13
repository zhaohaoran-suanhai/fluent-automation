# Fluent Solver：物理设置、初始化与验收

## 1. 输入

```text
设置模板：examples/results/steel_filling_001/full_workflow/20260712_212118/solver/template-v241.cas.h5
新网格：  examples/results/steel_filling_001/full_workflow/20260712_212118/meshing/steel-filling-new.msh.h5
```

模板只提供经过核对的物理设置。必须用 Replace Mesh 替换网格，并重新初始化和 patch。

## 2. 启动和 Replace Mesh

1. Fluent Launcher 选择 Solution、3D、Double Precision、4 Solver Processes。
2. `File → Read → Case...` 读取模板 case。
3. `File → Replace Mesh...` 选择新网格。
4. 在确认对话框中执行替换。
5. `Mesh → Check`，确认无负体积。
6. 在 Cell Zone Conditions 中确认只有一个 fluid cell zone：`fluid`。
7. 在 Boundary Conditions 中确认存在 inlet、outlet、wall_in、symmetry1、symmetry2。

Replace Mesh 后如果边界名丢失，停止并返回 Meshing；不要凭位置重新猜边界。

## 3. General

| 设置 | 值 |
|---|---|
| Solver | Pressure-Based |
| Time | Transient |
| Velocity Formulation | Absolute |
| Gravity X | 0 m/s² |
| Gravity Y | -9.81 m/s² |
| Gravity Z | 0 m/s² |
| Operating Pressure | 101325 Pa |

## 4. Models

### 4.1 Multiphase

- Model：VOF；
- Formulation：Explicit；
- Number of Eulerian Phases：2；
- Primary Phase：air；
- Secondary Phase：liquid/gangye；
- Interface reconstruction：Geo-Reconstruct。

### 4.2 Viscous

- k-omega；
- k-omega Model：SST；
- Production Limiter：开启；
- 其余保持模板已验证设置。

### 4.3 关闭的模型

- Energy：关闭；
- Solidification/Melting：关闭；
- Heat Transfer：本次快速基准不启用。

## 5. Materials 和 Phases

| 材料 | 密度 kg/m³ | 动力黏度 Pa·s | 角色 |
|---|---:|---:|---|
| air | 1.225 | 1.7894e-5 | 主相 |
| gangye/liquid | 7020 | 0.006 | 次相/钢水 |

在 Phases 面板确认 air 为 primary、liquid 为 secondary。相顺序错误会导致 patch 和入口体积分数含义相反。

## 6. Boundary Conditions

### inlet

- Type：velocity-inlet；
- Velocity Specification：Magnitude, Normal to Boundary；
- Velocity Magnitude：`0.74 m/s`；
- Reference Frame：Absolute；
- liquid volume fraction：`1`；
- Turbulence：Intensity `0.01`，Hydraulic Diameter 保持模板值。

入口液相体积分数不是 1 时禁止开始计算。

### outlet

- Type：pressure-outlet；
- Gauge Pressure：`0 Pa`；
- Backflow liquid volume fraction：`0`。

### wall_in

- Type：wall；
- Stationary Wall；
- No Slip。

### symmetry1 / symmetry2

- Type：symmetry。

## 7. 删除无效旧报告

模板中的 `l_height` 引用不存在的表达式 `height`，不能用作充型高度报告。手工操作时：

1. 在 Solution/Report Definitions 中找到 `l_height`；
2. 在 Monitors/Report Files 中找到关联的 `l_height-rfile`；
3. 删除或禁用二者；
4. 后续只使用本手册的 liquid VOF 和 liquid volume 门禁。

该报告警告不改变 VOF 方程，但会产生无意义输出文件。

## 8. 正确初始化

这是本流程最关键的部分。

### 8.1 Hybrid Initialization

1. 打开 `Solution → Initialization`。
2. 选择 Hybrid Initialization。
3. 点击 Initialize，等待完成。

### 8.2 Patch 空气初始域

初始化完成后点击 Patch：

| Patch 项目 | 正确值 |
|---|---|
| Phase/Domain | liquid |
| Variable | Volume Fraction |
| Cell Zones | 仅 `fluid` |
| Registers | 不选 |
| Value | 0 |

点击 Patch。不要选择 BOI、边界面或全部相域。

PyFluent 2024 R1 settings API 的等价参数为：

```python
session.solution.initialization.patch.calculate_patch(
    domain="liquid",
    cell_zones=["fluid"],
    registers=[],
    variable="mp",
    reference_frame="Relative to Cell Zone",
    use_custom_field_function=False,
    custom_field_function_name="",
    value=0.0,
)
```

`mp` 是 API 内部名；GUI 显示 Volume Fraction，结果字段显示 `liquid-vof`。

## 9. 第 0 步门禁

在任何迭代前检查：

1. 打开 `Results/Reports → Volume Integrals`。
2. Report Type 选择 Minimum；Field Variable 选择 liquid volume fraction；Cell Zones 只选 fluid；Compute。
3. 将 Report Type 改为 Maximum，再 Compute。
4. Minimum 和 Maximum 都必须为 0。
5. 可绘制 liquid volume fraction contour；整个域应显示 0。
6. 入口边界条件仍应为 liquid fraction 1；域初值为 0 与入口值为 1 并不矛盾。

如果最大值为 1，说明整个域仍是钢水；立即停止，不得运行时间步。

## 10. 时间推进设置

| 设置 | 值 |
|---|---:|
| Time Step Size | 0.001 s |
| Max Iterations/Time Step | 20 |
| 第一阶段步数 | 2 |
| 第二阶段追加步数 | 8 |
| 最终时间步 | 10 |
| 最终 Flow Time | 0.01 s |

## 11. 第 2 步门禁

运行 2 步后：

1. 确认 Flow Time 为 `0.002 s`。
2. 绘制 liquid volume fraction contour。
3. 入口邻近区域必须出现钢水，并出现 `0 < liquid-vof < 1` 的界面单元。
4. 出口不应整体变成钢水。
5. 对 fluid 计算 liquid volume fraction 的 Volume Integral；必须大于 0。
6. 保存 `step-00002.cas.h5` 和 `step-00002.dat.h5`。

已验证基准：最大 liquid VOF `0.7125343`，界面单元 40，液相总体积 `1.5879534e-6 m³`。

## 12. 第 10 步门禁

继续运行 8 步后：

1. 确认总时间步为 10、Flow Time 为 `0.01 s`。
2. 检查没有 floating-point error、negative volume 或发散。
3. 再计算 liquid volume integral。
4. 第 10 步液相总体积必须大于第 2 步。
5. 保存最终 case/data。

已验证基准：最大 liquid VOF `1`，界面单元 22，液相总体积 `4.3644259e-6 m³`。

## 13. 推荐 job

```json
{
  "schema_version": 1,
  "application": "fluent",
  "mode": "solver",
  "workflow": "steel_filling.solve",
  "inputs": {
    "template_case": "<allowed-input-root>/template-v241.cas.h5",
    "mesh": "<allowed-input-root>/steel-filling.msh.h5"
  },
  "output_root": "<results-root>/UNIQUE_steel_solve",
  "parameters": {"iterations": 20}
}
```

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File `
  .\scripts\windows\run-ansys-job.ps1 -Job <job-json>
```

workflow 在每个阶段更新 `evidence/solver_checkpoint.json`。任一门禁失败时返回非零退出码并停止。

## 14. 重新读取审计

```json
{
  "schema_version": 1,
  "application": "fluent",
  "mode": "solver",
  "workflow": "steel_filling.reload_audit",
  "inputs": {"case_data": "<results-root>/UNIQUE_steel_solve/solver/steel-filling-step-00010.cas.h5"},
  "output_root": "<results-root>/UNIQUE_steel_reload_audit",
  "parameters": {}
}
```

重读结果必须确认：

- VOF 模型和 SST k-omega 仍启用；
- inlet liquid fraction = 1；
- `liquid-vof@fluid` 最小值 0、最大值 1；
- `liquid-vof@outlet` 仍为 0；
- case/data 文件非空且能正常读取。

## 15. 无效结果判定

满足以下任一条件即判为无效：

- 第 0 步 liquid VOF 最大值不为 0；
- 第 2 步没有界面单元；
- 第 2 步液相总体积不大于 0；
- 第 10 步液相总体积不大于第 2 步；
- 入口液相体积分数不为 1；
- 存在两个物理 fluid cell zones；
- 发生负体积、浮点异常或明显发散。
