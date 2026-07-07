# CGNS 最小验证闭环实施计划

## 目标

为 CGNS 网格建立一个最小 Fluent Journal/TUI 验证闭环：导入网格、执行网格检查、
写入 transcript 和 summary，不进行求解迭代。

## 实施范围

- 生成 CGNS mesh import journal。
- 支持 dry-run，便于先检查命令和输出文件。
- 支持真实 Fluent 验证。
- 输出写入 `examples/results/steadytest_001/<timestamp>/`。
- 结果目录不提交。

## 任务 1：建立 journal 生成能力

涉及文件：

- `src/fluent_automation/cgns.py`
- `tests/test_cgns_validation.py`

步骤：

- [x] 编写测试，验证 journal 包含 `/file/import/cgns/mesh`、`/mesh/check`、
  `/mesh/quality` 和 `/exit yes`。
- [x] 实现 `build_cgns_mesh_import_journal(cgns_path, transcript)`。
- [x] 验证 Windows 路径会转换为 Fluent 可识别的正斜杠路径。

## 任务 2：建立运行封装

涉及文件：

- `examples/steadytest_001/steadytest_001.py`
- `scripts/run_cgns_validation.py`
- `tests/test_cgns_validation.py`

步骤：

- [x] 编写 dry-run 测试，确认不会启动 Fluent。
- [x] 写入 `validate_steadytest_001.jou`、`validate_steadytest_001.trn` 和 `summary.json`。
- [x] 真实运行时检查 CGNS 文件是否存在。
- [x] dry-run 时允许输入文件暂时不存在。

## 任务 3：检查 transcript

涉及文件：

- `src/fluent_automation/transcript.py`
- `tests/test_cgns_validation.py`

步骤：

- [x] 检测 journal 执行错误和 Fluent `Error:` 输出。
- [x] 在 `/mesh/check` 和 `/mesh/quality` 完成时接受网格质量警告。
- [x] 将检查结果写入 summary。

## 任务 4：验证

验证命令：

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe .\scripts\run_cgns_validation.py --dry-run
```

真实 Fluent 验证需要本机安装、许可证和 CGNS 文件，不作为自动化测试要求。
