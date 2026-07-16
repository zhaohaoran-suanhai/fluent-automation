# SpaceClaim Batterie 中心路径审计设计

## 1. 目标与边界

本阶段从已经验证的盘管外表面测量中心路径，不创建、删除、缝合或组合任何几何。
目标是证明从两个真实端口之间存在一条单一、连续、无分支的有序路径，并为后续直径
20 mm 流体体 Sweep 提供可复核输入。

本阶段始终保持 `ready_for_extraction=false`。即使路径图通过，也只输出
`ready_for_centerline_sweep=true`，它不能授权网格或求解。

## 2. 几何依据

真实审计已经直接测得外径 22 mm、内径 20 mm、壁厚 1 mm。中心路径不依赖截图或
硬编码绝对坐标，而从 SpaceClaim V241 中与外半径 11 mm 相符的管道外表面取得：

- `Cylinder`：读取轴系、半径及截面圆边中心；
- `Torus`：读取轴系、主半径、次半径及截面圆边中心；
- 只接受次半径或圆柱半径与 11 mm 在直接测量容差内一致的面；
- 记录所有原始属性和边界圆，不直接假设每个面一定构成一个有效路径段。

## 3. 两阶段审计

### 3.1 表面清单

`geometry_measure` 新增 `centerline_surface_inventory.json`。每条记录包含稳定签名、几何
类型、面面积、局部轴系、管半径、Torus 主半径以及直径 22 mm 边界圆中心。真实运行后
先检查属性名称、面拆分方式和边界圆数量；不在未知结构上猜测连接规则。

### 3.2 路径图

只有表面清单证明数据充分后，才生成 `centerline_path.json`：

- 将每个可用外表面转换为具有两个端点的路径段；
- 在小于等于 0.01 mm 的空间容差内合并端点；
- 用无向图检查连通分量、节点度数、分支和重复边；
- 两个度数为 1 的端点必须与真实端口中心一致；
- 恰好一个连通分量、两个端点、无度数大于 2 的节点；
- 从入口端开始产生不重复的有序路径段列表，并以出口端结束。

如果真实表面被拆分成无法直接构图的形式，本阶段停在清单证据，不退回人工硬编码
坐标，也不执行 Sweep。

## 4. 产物和门禁

新增产物：

```text
artifacts/centerline_surface_inventory.json
artifacts/centerline_path.json
artifacts/views/review_centerline_surfaces.png
```

验收区分三层语义：

- `centerline_surface_inventory_complete`：原始 SpaceClaim 属性完整；
- `centerline_path_complete`：路径图结构和端口匹配完整；
- `ready_for_centerline_sweep`：只表示可以进入独立 Sweep 设计；
- `ready_for_extraction`：在本工作流中无条件为 `false`。

源 STEP 和副本哈希必须一致，结果目录保持 append-only，SpaceClaim 正常退出且无任务
残留 PID。禁止调用 `Delete`、`Stitch`、`Combine`、`Fill`、`VolumeExtract` 或 Sweep API。

## 5. 停止条件

出现以下任一情况立即停止：API 属性缺失、外管面选择包含翅片/支撑、某路径段端点数
不是 2、多个连通分量、分支、环路、端点不匹配真实端口、源哈希变化或进程残留。
停止后保留清单证据并重新设计识别方法，不修改源几何。

## 6. 真实清单检查点与修订方案

2026-07-16 的真实清单位于
`examples/results/batterie_heat_exchanger/geometry_measure/20260716_113759/`。结果为：

- 915 个半径 11 mm 的面片归属于 15 个载体；
- 2 个端口 `Cylinder`，每个有 2 个边界圆中心；
- 7 个主半径 25 mm 的端部/回弯 `Torus`，每个有 2 个边界圆中心；
- 6 个主半径 200 mm 的主盘管 `Torus`，每个被拆成 151 个面片，并出现 3 个
  边界圆中心；
- 六层主 Torus 的面片中心角度分布完全一致，最大空白角为约 44.434°；
- 两列 cap 中心角为 320° 和 5°，恰好夹住该短空白区，因此实体面片覆盖的是其余
  约 315° 长圆弧；
- 源哈希不变、SpaceClaim 返回 0、`remaining_pids=[]`。

因此原设计中“每个载体直接提供两个端点”的条件不成立，路径图实现必须暂停。建议的
修订方法是：按 `carrier_signature` 合并面片；端口 Cylinder 和 25 mm Torus 继续使用
两边界圆；每层 200 mm Torus 使用相邻 25 mm Torus 在同一载体圆上的端点作为实际连接
节点，并用 cap 位置保留空腔终止证据、用面片中心角度覆盖证明选择长弧而不是短弧。
这里必须区分：右列 cap 位于约 5°，实际回弯连接点位于 0°，不能把 cap 直接当成图节点。

## 7. 正式路径图结果

确认修订方案后，正式 Runner 结果位于
`examples/results/batterie_heat_exchanger/geometry_measure/20260716_124443/`：

- `centerline_path_complete=true`、`ready_for_centerline_sweep=true`；
- 15 个载体转换为 15 条边、16 个节点；
- 恰好 1 个连通分量、2 个端点、0 个分支、0 条重复边；
- 两个图端点与两个真实端口均在 0.01 mm 容差内匹配；
- 6 个主 Torus 均选择 320° 长弧，每层 151/151 个面片中心落在所选弧上，另一弧为 0；
- 中心路径总长度约 7233.303225696 mm；
- 源哈希不变、SpaceClaim 返回码 0、`remaining_pids=[]`；
- `ready_for_extraction=false` 继续保持不变。

这证明路径拓扑可以进入独立的 Sweep 夹具与构造设计，但不证明流体体已经生成。
