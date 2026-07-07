# steadytest_001 算例隔离实施计划

## 目标

将 `ANSYS_steadytest_001.cgns` 验证流程拆成通用自动化能力和独立算例层。

## 架构

`src/fluent_automation` 只保留可复用的 CGNS journal、transcript 检查、配置和
journal 执行能力。`examples/steadytest_001` 保存本算例的输入路径策略、文件命名、
默认单核运行策略和 CLI 入口。`scripts/run_cgns_validation.py` 保持为向后兼容的薄入口。

## 全局约束

- 通用包不得包含 `steadytest_001` 的算例名和默认输出目录。
- 通用包不得包含当前算例的默认单核选择或文件命名。
- 本机 CGNS 路径通过 `--cgns` 或 `STEADYTEST_001_CGNS` 指定。
- 自动化测试只覆盖 dry-run 和纯 Python 行为。
- 真实 Fluent 验证作为本机集成验证。

## 任务 1：拆出通用 CGNS 与 transcript 能力

涉及文件：

- `src/fluent_automation/cgns.py`
- `src/fluent_automation/transcript.py`
- `tests/test_cgns_validation.py`

步骤：

- [x] 将 CGNS journal 构造迁入 `cgns.py`。
- [x] 将 transcript 检查迁入 `transcript.py`。
- [x] 测试通用模块不拥有 `steadytest_001` 的默认值。

## 任务 2：建立 `examples/steadytest_001` 算例层

涉及文件：

- `examples/steadytest_001/steadytest_001.py`
- `examples/steadytest_001/run_validation.py`
- `examples/steadytest_001/README.md`
- `examples/steadytest_001/input/.gitkeep`
- `tests/test_cgns_validation.py`

步骤：

- [x] 建立算例专属 CLI。
- [x] 默认输入使用仓库相对占位路径。
- [x] 支持 `STEADYTEST_001_CGNS` 环境变量覆盖。
- [x] 默认结果目录为 `examples/results/steadytest_001`。
- [x] dry-run 生成 journal 和 summary，不启动 Fluent。

## 任务 3：保留兼容入口

涉及文件：

- `scripts/run_cgns_validation.py`
- `tests/test_cgns_validation.py`

步骤：

- [x] 让旧入口只转发到算例层 `main()`。
- [x] 测试旧入口不再暴露算例默认值和运行实现。

## 任务 4：收敛本机路径

涉及文件：

- `.env.example`
- `.gitignore`
- `README.md`
- `examples/steadytest_001/README.md`
- `examples/journals/*.jou`
- `src/fluent_automation/config.py`

步骤：

- [x] 默认 Fluent 可执行文件改为 `fluent.exe`。
- [x] 本机 Fluent 路径只放在不提交的 `.env` 中。
- [x] CGNS 文件通过参数或环境变量配置。
- [x] 忽略 `examples/steadytest_001/input/*.cgns`。
- [x] 保持 `examples/results/**` 不提交。

## 任务 5：验证

验证命令：

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe .\scripts\run_cgns_validation.py --dry-run
.\.venv\Scripts\python.exe .\examples\steadytest_001\run_validation.py --dry-run
git diff --check
```
