# Fluent Meshing：Watertight Geometry 操作手册

## 输入和输出

- 输入：经过几何门禁的 `cleaned_geometry.scdoc`。
- 输出：`steel-filling-new.msh.h5`。
- 目标：1 个物理 fluid cell zone，五个边界类型正确，无负体积，质量满足基准门禁。

## 1. 启动

在 Fluent Launcher 中选择：

- Mode：Meshing；
- Dimension：3D；
- Double Precision：开启；
- Meshing Processes：4；
- Working Directory：当前算例运行目录。

点击 Start 后，在 Workflow 下拉框选择 `Watertight Geometry`。

## 2. Import Geometry

1. Geometry File 选择 `cleaned_geometry.scdoc`。
2. Length Unit 选择 `mm`。
3. Import Named Selections 开启。
4. 执行 Import Geometry。

执行后核对：

- 包围盒约 `940 × 1410 × 413.947 mm`；
- 对象包含 fluid 和 boi1；
- Named Selections 包含 inlet、outlet、wall_in、symmetry1、symmetry2。

如果尺寸变成米量级或微米量级，停止并修正单位，不要继续生成网格。

## 3. 表面尺寸

在 Generate the Surface Mesh 中设置：

| 参数 | 值 |
|---|---:|
| Min Size | 5 mm |
| Max Size | 30 mm |
| Growth Rate | 1.2 |
| Curvature Normal Angle | 18° |
| Cells Per Gap | 3 |

执行表面网格后检查：

- inlet、outlet 等标签仍存在；
- 没有明显孔洞和相交面；
- 表面网格覆盖完整流体边界；
- `BOI1` 没有被误解释为物理边界。

## 4. BOI 处理

本次已验证基准没有实际施加 BOI 局部尺寸，因此在区域识别前将 BOI 对象排除，只允许 `fluid` 创建求解区域。这一步不是把 BOI 改成流体，也不是删除源 CAD 中的 BOI。

若以后进行正式长时间高分辨率复算，应单独验证 BOI local sizing 后再更新基准；不要在本基准流程中随意加入未经验证的 BOI 参数。

## 5. Describe Geometry

选择：

- Geometry consists of：`Only fluid regions with no voids`；
- 不创建 cap；
- 不创建 enclosure；
- 不手工扩大 Number of Flow Volumes。

执行后应只识别出一个流动区域。

## 6. Update Boundaries

执行自动更新后逐项核对：

| 名称 | 类型 |
|---|---|
| inlet | velocity-inlet |
| outlet | pressure-outlet |
| wall_in | wall |
| symmetry1 | symmetry |
| symmetry2 | symmetry |

任何命名选择缺失或类型不匹配都应在这里修正，不能留到 Solver 中猜测。

## 7. Update Regions

1. 执行区域创建/更新。
2. Region 列表必须只有一个物理 fluid 区域。
3. `BOI1` 不得出现在待求解 fluid region 列表中。
4. 如果出现两个 fluid cell zones，停止并回到对象/BOI 处理步骤。

## 8. Generate the Volume Mesh

基准参数：

| 参数 | 值 |
|---|---:|
| Fill With | tetrahedral |
| Max Cell Length | 30 mm |
| Growth Rate | 1.2 |
| Inflation | 首次快速基准不使用 |

注意 2024 R1 的合法值是 `tetrahedral`，不是 `tet`。

## 9. 网格质量门禁

执行 Mesh Check、Orthogonal Quality 和 Skewness 报告。至少满足：

- 负体积单元：0；
- fluid cell zone：1；
- 最小 Orthogonal Quality > 0.05；
- 最大 Skewness < 0.95；
- 边界类型和数量正确。

本次基准实际结果：

- Cells：142,848；
- Cell zones：1；
- Faces：290,950；
- Nodes：28,136；
- Minimum Orthogonal Quality：0.18386958；
- Cells with Orthogonal Quality < 0.05：0；
- Maximum Surface Skewness：0.33468196。

## 10. 保存和重读

1. 写出 `steel-filling-new.msh.h5`。
2. 新开 Meshing 或 Solver 会话重新读取。
3. 再次 Mesh Check。
4. 记录文件大小、网格数量、质量和边界列表。

## 自动化命令

```json
{
  "schema_version": 1,
  "application": "fluent",
  "mode": "meshing",
  "workflow": "steel_filling.mesh",
  "inputs": {"geometry": "<allowed-input-root>/cleaned_geometry.scdoc"},
  "output_root": "<results-root>/UNIQUE_steel_mesh",
  "parameters": {}
}
```

保存到 `examples/results/jobs/` 后执行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File `
  .\scripts\windows\run-ansys-job.ps1 -Job <job-json>
```

基准证据：

- `meshing/mesh_manifest.json`；
- `evidence/meshing_checkpoint.json`；
- `evidence/transcripts/meshing-success.trn`。
