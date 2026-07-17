# SpaceClaim Sweep 基础能力设计

## 目标

在不依赖任何工程算例的空白 SpaceClaim 文档中，验证仓库可以通过受信 Runner 稳定完成“圆形截面沿连续多段轨迹扫掠”的完整闭环。该能力是 Batterie 盘管内流体域构造的前置条件，但实现归属于 `local_ansys.spaceclaim`，不包含换热器尺寸、边界或文件路径。

## 边界

- 真实 Ansys 任务只通过 `scripts/windows/run-ansys-job.ps1 -Job <json>` 启动。
- 新增独立 workflow `doctor.spaceclaim.sweep`；不改变现有 `doctor.spaceclaim.preprocess` 的 9 项契约。
- Doctor 在新建空白文档中工作，不打开或修改用户 STEP、SCDOC 或 Workbench 工程。
- 脚本固定使用 SpaceClaim V241 API，不接受任意代码、命令或几何参数。
- 结果写入新的 append-only `examples/results/trusted_jobs/<run>` 目录。

## 固定测试几何

测试中心线由三段首尾相接的轨迹组成：一段直线、一个相切的 90° 圆弧、第二段直线。圆形截面直径固定为 20 mm，并位于起点处、法向与第一段轨迹相切方向一致。

轨迹的解析长度为：

```text
40 mm + 20 mm * pi / 2 + 40 mm
```

理论实体体积为截面积乘以中心线长度。该解析值用于硬验收，不能仅以 SpaceClaim 返回成功或进程退出码为依据。

## 工作流与模块边界

`sweep_doctor.py` 只负责 SpaceClaim 内部操作和证据输出；`diagnostics.py` 负责固定请求、Runner 调用、结果文件存在性与精确检查集合验证；workflow catalog 继续通过现有注册函数获得入口。

固定检查项为：

1. `create_profile`：创建一个直径 20 mm 的闭合圆形截面。
2. `create_trajectory`：创建三段连续、无分支的轨迹，并核对解析长度。
3. `sweep_composite_path`：一次 Sweep 使用全部相连轨迹，得到恰好一个正体积实体。
4. `measure_swept_body`：实体体积与解析体积在明确相对容差内一致，且拓扑具有两个平面端面。
5. `name_boundaries`：创建 `doctor_fluid`、`doctor_inlet`、`doctor_outlet`、`doctor_wall`。
6. `save_snapshot`：保存非空 SCDOC。
7. `reload_snapshot`：重载后仍为一个实体，命名集合和体积保持一致。
8. `point_containment`：至少一个管内点属于实体，明确外部点不属于实体。

## 失败策略

每项检查独立记录异常，最终结果必须包含精确的 8 项检查。任何额外、缺失或失败检查、错误 API 版本、空 SCDOC、体积不一致或重载不一致都会使 workflow 失败。失败证据保留，不覆盖后续重试。

如果一次多段 Sweep 在本机 V241 中不稳定，先根据脚本日志和几何证据修正 API 调用；只有确认 V241 本身不支持该用法时，才单独设计“分段 Sweep + Combine”后备方案，不能在同一入口中悄悄混用两条路线。

## 对 Batterie 算例的解锁条件

只有本 Doctor 的真实本机运行 8/8 通过，才允许新增 Batterie 专用流体域构造 workflow。该 workflow 将读取已验收的 `centerline_path.json`，在独立结果文档中构造 D20 流体实体，并用约 2.272409 L 的理论体积、一个实体、两个端口、无分支和保存重载一致性进行验收。
