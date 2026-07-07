# CGNS 最小验证闭环设计

## 目标

建立一个可重复的 Fluent 最小验证闭环，用于确认 CGNS 网格可以被导入，并能完成
`/mesh/check` 与 `/mesh/quality`。第一阶段只验证网格导入和质量检查，不初始化、
不设置边界条件、不进行求解迭代。

## 路径策略

CGNS 输入不提交到仓库。运行时按以下优先级选择输入路径：

1. 命令行参数 `--cgns`
2. 环境变量 `STEADYTEST_001_CGNS`
3. 仓库内相对占位路径 `examples/steadytest_001/input/ANSYS_steadytest_001.cgns`

Fluent 可执行文件通过 `.env` 中的 `FLUENT_EXE` 配置，默认值为 `fluent.exe`。

## 方案

使用现有 Journal/TUI 路线。这个路线对 Fluent 2024 R1 最稳，也最适合先走通批处理
自动化闭环。Python 代码负责生成 journal、创建带时间戳的结果目录、写入 summary，
并在非 dry-run 模式下调用现有的 journal runner。

## 输出

每次运行写入：

```text
examples/results/steadytest_001/<timestamp>/
```

目录内包含：

- `validate_steadytest_001.jou`
- `validate_steadytest_001.trn`
- `summary.json`

`examples/results/` 是本地运行产物，默认不提交。

## 命令形态

dry-run：

```powershell
python .\examples\steadytest_001\run_validation.py --dry-run
```

真实验证：

```powershell
python .\examples\steadytest_001\run_validation.py --cgns "你的 CGNS 文件路径"
```

兼容入口仍可使用：

```powershell
python .\scripts\run_cgns_validation.py --dry-run
```

## Journal 行为

生成的 journal 只做以下动作：

1. 开启 transcript。
2. 使用 `/file/import/cgns/mesh` 导入 CGNS 网格。
3. 执行 `/mesh/check`。
4. 执行 `/mesh/quality`。
5. 停止 transcript。
6. 退出 Fluent。

## 错误处理

真实运行会在调用 Fluent 前检查 CGNS 文件是否存在。运行后会检查 transcript，
避免 Fluent 返回码为 0 但 journal 内部已经报错时被误判为成功。

dry-run 只生成 journal 和 summary，不要求 CGNS 文件实际存在。

## 测试范围

自动化测试覆盖：

- CGNS journal 是否包含导入、检查、质量检查和退出命令。
- Windows 路径是否转换为 Fluent 友好的正斜杠路径。
- dry-run 是否生成预期产物且不启动 Fluent。
- transcript 检查是否能识别 journal 执行错误和可接受的网格质量警告。
