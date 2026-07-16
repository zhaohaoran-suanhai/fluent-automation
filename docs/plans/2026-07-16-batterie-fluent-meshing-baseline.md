# Batterie Fluent Meshing 基线实施计划

1. 先为 transcript 质量解析、网格门禁和 workflow 注册编写失败测试。
2. 新增 Batterie 专用 `meshing.py`，复用现有 Fluent launcher 和 Watertight Geometry API，不复制启动逻辑。
3. 固定表面/体网格参数，记录每个任务状态、对象/区域/边界清单和单元数。
4. 写出 `.msh.h5`，执行 Mesh Check，关闭会话后解析自动 transcript，生成 `mesh-quality.json`。
5. 通过唯一 Runner 在本机生成真实网格；若质量或边界门禁失败，保留证据并调整网格，不进入 Solver。
6. 通过后更新算例文档，再建立单相管内流最小求解闭环。
