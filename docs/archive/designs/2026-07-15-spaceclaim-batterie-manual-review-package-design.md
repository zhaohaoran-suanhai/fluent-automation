# SpaceClaim Batterie 手工审阅包设计

## 1. 背景与目标

2026-07-15 的 `batterie_heat_exchanger.geometry_measure` 已用 SpaceClaim V241 直接确认
两个外露环形端面、外径 22 mm、内径 20 mm 和壁厚 1 mm，但两个端口对应的
内壁拓扑仍是两个连通分量。该结果不允许进入 Volume Extract、网格或求解。

本设计的目标是让现有测量 workflow 产生可由用户在 SpaceClaim 2024 R1 中只读审阅的
`manual-review.scdoc`，用命名组和独立视图明确标记两个端口、两个内壁分量、圆形平面
候选面和与已知内壁相邻的疑似断面。

## 2. 采用方案

扩展现有 `batterie_heat_exchanger.geometry_measure`，不新建第二个拓扑遍历脚本。一次 STEP
导入同时产生测量报告、原始测量 SCDOC、审阅组、审阅清单、分组视图和最终审阅 SCDOC。

不采用单独 `geometry_review` workflow，因为它需要复制管径测量、环形端面识别和内壁连通
算法。不采用纯 GUI 选择，因为手工操作无法从原 STEP 稳定复现。

## 3. 命名组契约

`manual-review.scdoc` 必须包含：

```text
review_terminal_1
review_terminal_2
review_inner_component_1
review_inner_component_2
review_planar_candidates
review_first_blocking_caps
```

- `review_terminal_1/2`：两个直接测量得到的环形外露端面，按稳定几何签名排序。
- `review_inner_component_1/2`：从两个端口内圆柱面出发，沿共享边遍历得到的非平面内壁分量。
- `review_planar_candidates`：单圆边平面中，圆直径与 SpaceClaim 测得内径一致的面。
- `review_first_blocking_caps`：上述平面候选中，与端口侧已知内壁分量相邻、首先阻断遍历的子集。

命名组仅用于审阅，不命名为 `inlet/outlet/wall/fluid`，不能被 Fluent Meshing 当成已确认边界。

## 4. 产物与验收

新增产物：

```text
artifacts/manual-review.scdoc
artifacts/manual_review_manifest.json
artifacts/views/review_terminals.png
artifacts/views/review_inner_component_1.png
artifacts/views/review_inner_component_2.png
artifacts/views/review_first_blocking_caps.png
```

manifest 记录六个组的成员数、测量报告路径、源 SHA-256、审阅顺序和禁止操作。
任意命名组缺失或为空、manifest 与实际成员数不一致、SCDOC/视图为空，都使
`review_package_complete=false`。该字段只证明包可审阅，不改变
`ready_for_extraction=false`。

四张 `review_*.png` 采用活动选择的包围范围定位相机，是群组定位视图。SpaceClaim
批处理 PNG 不承诺保留交互式选择高亮，因此几何成员的最终确认必须在
`manual-review.scdoc` 中点击命名组完成。

## 5. 错误处理与边界

- 源 STEP 和既有运行证据只读，每次在新 append-only 目录中生成副本。
- 命名或视图失败必须写入测量 JSON，不允许只有 SpaceClaim 返回码 0。
- 不调用 Stitch/Combine/Fill/Volume Extract，不删除或移动任何几何。
- GUI 只读审阅后退出时选择“不保存”；人工截图不取代 manifest 和 SpaceClaim 测量报告。
- 本阶段不提交、不推送，除非用户后续明确授权。

## 6. 测试

Python 测试覆盖 request/产物契约、manifest 门禁和固定 V241 脚本安全性。真实验收只通过
`scripts/windows/run-ansys-job.ps1`，并检查六个命名组、视图、SCDOC、源哈希和残留进程。
