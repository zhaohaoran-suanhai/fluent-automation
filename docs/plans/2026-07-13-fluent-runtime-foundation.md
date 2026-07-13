# Fluent 通用运行基础实施计划

**目标：** 将钢水案例验证过的 PyFluent 启动方式沉淀为仓库级唯一启动适配层，并提供不依赖具体算例的预检、Doctor、启动报告、标准产物和 checkpoint。

**约束：** 不硬编码或自动切换许可证来源；不实际启动 Fluent 作为默认测试；不把钢水 VOF 设置上移到通用层；不提交代码。

## 任务 1：Runtime 数据模型和预检

- [x] 新建 `runtime/errors.py`，定义失败阶段和错误分类。
- [x] 新建 `runtime/reports.py`，定义可序列化启动报告。
- [x] 新建 `runtime/preflight.py`，实现 Level 0/1 静态检查和 CLI。
- [x] 测试 executable、AWP root、许可证环境存在性和错误分类。

## 任务 2：统一 PyFluent Launcher

- [x] 新建 `runtime/launcher.py`。
- [x] 统一 mode、dimension、precision、processors、cwd、timeout 和环境传播。
- [x] 支持注入假的 launch function，单元测试不启动 Fluent。
- [x] 启动成功和失败都生成标准 `LaunchReport`。
- [x] 保留 `launch_pyfluent.py` 作为兼容入口。

## 任务 3：Doctor CLI 和 Windows 包装

- [x] 新建 `runtime/doctor.py`，支持 Level 0、1、2。
- [x] 在 `pyproject.toml` 注册 `fluent-doctor`、`fluent-preflight`。
- [x] 新建 `scripts/windows/fluent-doctor.ps1`，只包装 Python CLI。
- [x] 更新 `.env.example`，增加可选许可证配置键但不写真实来源。

## 任务 4：Workflow 基础

- [x] 新建 `workflow/artifacts.py`，固定标准运行目录和产物名。
- [x] 新建 `workflow/checkpoint.py`，原子写入阶段证据。
- [x] 测试路径和 JSON 内容。

## 任务 5：钢水案例迁移

- [x] 将 Solver、Meshing 和审计脚本迁移到统一 launcher。
- [x] 删除算例内重复的环境、签名过滤和 `start_timeout` 逻辑。
- [x] 保持钢水物理门禁和产物格式不变。

## 任务 6：验证

- [x] 运行 runtime/workflow 目标测试。
- [x] 运行全仓 pytest。
- [x] 运行全仓 ruff。
- [x] 运行 Doctor Level 0/1，不启动真实 Fluent。
- [x] 检查文档、CLI 和代码入口一致。
