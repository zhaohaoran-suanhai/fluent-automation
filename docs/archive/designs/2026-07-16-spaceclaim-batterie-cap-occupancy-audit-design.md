# SpaceClaim Batterie 截面占据审计设计

## 1. 已确认问题

真实 SpaceClaim 复核已经确认：两个端口内壁分量都在第一块翅片处停止；12 张直径
20 mm 的平面圆盘按两列、六层分布在直管与弯管的连接截面。当前脚本只把与两个端口
内壁分量相邻的前两张圆盘标为 `review_first_blocking_caps`，因此
`connected_inner_wall_count=2` 只描述端口侧可遍历范围，不能解释为两条物理流路。

尚未确认圆盘另一侧是已有空腔、零厚度隔断还是实心扫掠体。三种情况需要不同处理，
所以禁止直接删除圆盘、缝合或提取体积。

## 2. 方案选择

不采用“直接删除 12 张圆盘”，因为圆盘后方如果是实心，删除面不会生成正确内腔。
不采用“立即按中心线重建流道”，因为已有内腔如果只被隔断，重建会扩大改模范围。

采用 SpaceClaim V241 的只读实体点包含查询。先在无工程语义的空心管 Doctor 中证明
`Modeler.Body.ContainsPoint` 可以区分管壁、管内空腔和外部空间；再对每张候选圆盘沿
法向正负方向布置多个探针，直接记录两侧是否位于实体中。

## 3. 基础能力门禁

`doctor.spaceclaim.preprocess` 新增 `point_containment` 检查。固定空心管夹具应满足：

- 管壁内的探针返回 `true`；
- 管内空腔探针返回 `false`；
- 管外探针返回 `false`；
- 查询不改变 body、面数、体积或命名。

Doctor 的检查总数由 8 增加为 9。真实工程审计只有在新的 9/9 Doctor 通过后才能运行。

## 4. 工程审计产物

继续扩展唯一的 `batterie_heat_exchanger.geometry_measure`，不增加第二个导入或启动路线。
新增：

```text
artifacts/cap_occupancy.json
artifacts/views/review_all_caps.png
```

每张候选圆盘记录：稳定几何签名、中心、法向、SpaceClaim 直接测得直径、面积、相邻面
类型、法向正负两侧的多距离点包含结果和分类。探针距离从直接测得的壁厚派生，不使用
截图尺寸或绝对坐标。

允许的分类为：

- `void_to_solid`：一侧空腔、一侧实体；
- `void_to_void`：两侧均为空腔，圆盘可能是零厚度隔断；
- `solid_to_solid`：两侧均为实体，圆盘不是流道边界；
- `ambiguous`：多距离结果不一致或查询失败。

分类只用于决定后续路线。任何 `ambiguous`、候选数量变化、尺寸不一致或源哈希变化均保持
`ready_for_extraction=false`。

## 5. 验收与停止条件

本阶段成功只表示占据证据完整：

- 源 STEP 和副本哈希一致；
- 恰好 12 张直径与测得内径一致的圆盘均有完整探针；
- 两列六层的位置分布与既有审计一致；
- 每张圆盘有确定分类；
- SpaceClaim 正常退出且无任务残留进程。

无论分类结果为何，本阶段都不删除面、不 Stitch、不 Combine、不 Fill、不 Volume Extract，
并保持 `ready_for_extraction=false`。若全部或大部分为 `void_to_solid`，下一阶段设计从盘管
实体/中心路径构造内腔；若为 `void_to_void`，下一阶段才验证最小隔断移除 API。

## 6. 测试与文档

Python 测试覆盖 Doctor 的精确 9 项契约、cap artifact 请求与门禁、缺失/歧义探针失败和
V241 脚本静态安全约束。真实运行只经过 `scripts/windows/run-ansys-job.ps1`，结果目录
append-only。所有结论更新到 SpaceClaim 几何审计指南和案例 README。本阶段不提交。

## 7. 实机结论

2026-07-16 的真实审计通过唯一 Runner 完成：

- `doctor.spaceclaim.preprocess` 为 9/9，`point_containment` 能区分管壁、管腔和外部；
- 12 张候选圆盘全部稳定分类为 `void_to_solid`；
- 候选面为两列、每列六层，所有相邻曲面类型均为 `Torus`；
- 源 STEP 哈希保持为
  `3185fd0720b4d0e6441530a89ee9e838a2c44b8485480fc9becf928e3997e163`；
- SpaceClaim 正常退出，任务无残留 PID；
- `ready_for_extraction=false` 保持不变。

因此，现有两个端口短内腔在第一块翅片附近终止，12 张圆盘不是可直接删除的
零厚度空腔隔断。后续必须先审计盘管中心路径，再以直径 20 mm 的截面构造单一、
连续的流体体；不得回到删除圆盘或把外部空气作为流体域的旧路线。
