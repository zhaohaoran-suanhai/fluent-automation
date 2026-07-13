# steadytest_001：CGNS 网格验证

该示例使用已注册的 `cgns_validation.validate` workflow 导入一个 CGNS 网格，并执行
`/mesh/check`、`/mesh/quality` 和 transcript 验收。真实 CGNS 文件不提交到仓库。
该 workflow 固定使用单核导入，以保留本案例已经验证过的稳定基线。

## 创建 job

在 `examples/results/jobs/cgns-validation.json` 写入：

```json
{
  "schema_version": 1,
  "application": "fluent",
  "mode": "solver",
  "workflow": "cgns_validation.validate",
  "inputs": {
    "cgns": "<allowed-input-root>/ANSYS_steadytest_001.cgns"
  },
  "output_root": "<results-root>/UNIQUE_cgns_validation",
  "parameters": {}
}
```

输入路径必须位于 `config/ansys-runner.local.json` 允许的 `input_roots` 内；输出路径必须位于
策略 `output_root` 内且尚不存在。

## 执行

在仓库根目录运行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File `
  .\scripts\windows\run-ansys-job.ps1 `
  -Job .\examples\results\jobs\cgns-validation.json
```

禁止直接运行案例 Python 文件或通用 journal 执行器。

## 产物

运行目录包含：

- `artifacts/validate-cgns.jou`：由 workflow 固定生成的 journal；
- `evidence/validate-cgns.trn`：Fluent transcript；
- `evidence/cgns-validation.json`：网格检查验收；
- `evidence/launch_report.json`：启动与退出报告；
- `acceptance.json`、`checkpoint.json`、`process_audit.json`：Runner 标准证据。

质量警告会保留在 transcript 中；是否接受低质量网格仍需按具体工程标准判断。
