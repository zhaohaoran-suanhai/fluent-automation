# SpaceClaim Sweep 基础能力实施计划

1. 在 `tests/local_ansys/spaceclaim/test_diagnostics.py` 中先定义 `doctor.spaceclaim.sweep` 的注册、固定请求、精确 8 项检查和脚本安全契约，确认测试先失败。
2. 新增通用 `sweep_doctor.py`，用 V241 API 创建固定圆截面、连续直线-圆弧-直线路径，并执行一次多段 Sweep。
3. 在 `diagnostics.py` 中新增常量、handler、注册与导出；不修改现有 Doctor 的固定检查集合。
4. 更新 SpaceClaim 模块说明，明确 Sweep Doctor 是 Batterie 流体域构造的基础门禁，不是工程算例实现。
5. 运行定向测试、完整 pytest、Ruff 和 `git diff --check`。
6. 生成新的 append-only job，通过唯一 PowerShell Runner 执行真实 `doctor.spaceclaim.sweep`，检查 acceptance、SCDOC、launch report 和进程审计。
7. 若真实运行 8/8 通过，再单独设计 Batterie 流体域构造；若失败，保留证据并按失败项调试，不进入 Fluent Meshing。
