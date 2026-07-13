# steadytest_001 算例

这个目录封装 `ANSYS_steadytest_001.cgns` 的最小 Fluent 验证流程。它属于具体算例层，
不会把当前 CGNS 的路径、命名和网格质量结论耦合进通用包。

## 输入路径

默认输入占位路径为：

```text
examples\steadytest_001\input\ANSYS_steadytest_001.cgns
```

真实 CGNS 文件不提交到仓库。运行时优先级为：

1. 命令行参数 `--cgns`
2. 环境变量 `STEADYTEST_001_CGNS`
3. 上面的相对占位路径

如果把本地 CGNS 文件临时放到 `examples\steadytest_001\input\`，`.gitignore`
会忽略实际 `.cgns` 文件，只保留目录占位文件。

## dry-run

dry-run 只生成 journal 和 summary，不启动 Fluent，也不要求 CGNS 文件实际存在：

```powershell
.\.venv\Scripts\python.exe .\examples\steadytest_001\run_validation.py --dry-run
```

指定本机 CGNS 路径：

```powershell
.\.venv\Scripts\python.exe .\examples\steadytest_001\run_validation.py --dry-run --cgns "你的 CGNS 文件路径"
```

## 真实验证

真实验证会检查 CGNS 文件是否存在，通过统一 runtime 启动 Fluent 会话，再在会话内
读取 journal、导入网格并执行 `/mesh/check` 和 `/mesh/quality`：

```powershell
.\.venv\Scripts\python.exe .\examples\steadytest_001\run_validation.py --cgns "你的 CGNS 文件路径"
```

该算例默认使用单核导入 CGNS，因为此前验证中单核导入最稳定。需要覆盖时使用：

```powershell
.\.venv\Scripts\python.exe .\examples\steadytest_001\run_validation.py --processors 2 --cgns "你的 CGNS 文件路径"
```

## 输出

每次运行写入：

```text
examples\results\steadytest_001\<timestamp>\
```

其中包含：

- `validate_steadytest_001.jou`
- `validate_steadytest_001.trn`
- `launch_report.json`
- `summary.json`

`examples\results\` 默认不提交。

## 已观察到的网格质量信息

Fluent 可以成功导入网格并完成 `/mesh/check` 与 `/mesh/quality`。此前验证中观察到：

- 节点数：812624
- 单元数：2353312
- 最小 Orthogonal Quality：3.34118e-05
- 最大 Aspect Ratio：4.31422e+02

最小 Orthogonal Quality 低于 0.01，Fluent 会给出质量警告。这个警告属于当前算例的
网格质量信息，不属于通用自动化包的职责。
