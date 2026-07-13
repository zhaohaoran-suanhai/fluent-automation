# `fluent_automation` 包

该包是仓库内所有可复用 Python 实现的根目录。真实 Ansys 任务的调用链固定为：

```text
scripts/windows/run-ansys-job.ps1
  -> cli.ansys_job
  -> workflow_catalog
  -> local_ansys + cases
```

## 结构

- `local_ansys/`：本机 Ansys 配置、受控启动、Runner、诊断和进程审计。
- `cases/`：各工程算例独有的网格、物理设置、求解顺序与验收。
- `cli/`：把 workflow 目录注入 Runner 的内部应用入口。
- `workflow_catalog.py`：唯一 workflow 组合根。
- `cgns.py`、`journal.py`、`transcript.py`：不启动 Ansys 的纯文本/格式工具。

这里不保留旧导入路径兼容包。新增代码必须直接放入实际职责模块。
