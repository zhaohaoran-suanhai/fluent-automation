# Batterie 盘管流体域 Sweep 实施计划

1. 扩充中心线证据，为七个 connector arc 补充由源面覆盖判定的方向，并添加半圆方向测试。
2. 为 `geometry_build_fluid` 先编写注册、主机验收与 SpaceClaim 脚本契约测试。
3. 新增 `fluid_domain.py`，读取源 STEP 和两份已测证据，重建有序中心线并生成固定 Sweep 请求。
4. 新增 Batterie 专用 `build_fluid.py`，创建 D20 截面、15 段路径、单次 Sweep、命名、保存、重载和点包含验收。
5. 通过唯一 Runner 真实运行；只有所有硬验收通过才输出 `ready_for_meshing=true`。
6. 通过后更新算例文档和 SpaceClaim 指南，再进入 Fluent Meshing 体网格阶段。
