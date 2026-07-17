# Batterie Fluent Meshing 基线设计

## 目标

把已由 SpaceClaim 硬验收的单一盘管流体域 SCDOC 转换为可供 Fluent Solver 读取的三维体网格。该阶段只处理内部流体体，不导入原换热器装配体，不创建外部空气 enclosure，也不恢复任何 BOI 路线。

## 唯一入口

新增 `batterie_heat_exchanger.mesh`，运行模式固定为 `fluent/meshing`，仍由 `run-ansys-job.ps1` 调用现有 `local_ansys` Fluent launcher。输入只有经过 `ready_for_meshing=true` 验收的 `.scdoc`，输出写入新的 append-only 结果目录。

## 第一版网格策略

Watertight Geometry 工作流固定为：

1. 以 mm 导入 SCDOC，并导入 Named Selections。
2. 表面网格：最小尺寸 1 mm，最大尺寸 5 mm，增长率 1.2，曲率法向角 12°，每间隙 3 个单元。
3. 几何描述：只有流体区域、无 void、不封口、不创建 enclosure。
4. 更新边界、创建区域并更新区域。
5. 体网格：tetrahedral，最大单元长度 5 mm，增长率 1.2，只划分流体区域。
6. 写出 `.msh.h5`，执行 Mesh Check，并记录区域、边界、单元数和质量证据。

第一版不添加棱柱边界层。它的目标是生成拓扑正确、质量合格、可用于单相管内流最小闭环的基线网格；在进行壁温/热流的定量传热计算前，必须再增加近壁层并进行网格无关性与 y+ 设计。因此验收区分 `ready_for_preliminary_flow` 与 `ready_for_heat_transfer_accuracy`。

## 硬验收

- 输入文件存在且扩展名为 `.scdoc`；
- Watertight Workflow 的关键任务均为 `Up-to-date`；
- 恰好一个体网格 cell zone；
- 边界名称至少完整包含 `inlet`、`outlet`、`wall`；
- 单元数大于 0，输出 `.msh.h5` 非空；
- Transcript 可解析出最小 Orthogonal Quality，且大于 0.05；
- Transcript 可解析出最大表面 Skewness，且小于 0.95；
- Mesh Check 完成且没有归属 Fluent/Cortex 进程残留。

这些条件通过后设置 `ready_for_preliminary_flow=true`，但固定设置 `ready_for_heat_transfer_accuracy=false`，直到边界层网格和网格无关性验证完成。
