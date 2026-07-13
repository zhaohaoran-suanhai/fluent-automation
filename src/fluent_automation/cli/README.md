# `cli`

## 作用

提供受信 Ansys Job Runner 的内部 Python 应用入口。`ansys_job.py` 读取固定参数，将
`workflow_catalog` 注入 `local_ansys.runner`，并返回稳定退出码。

## 外部调用约定

日常和 Agent 自动化不要直接执行该模块；Windows 上统一调用：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File `
  .\scripts\windows\run-ansys-job.ps1 -Job <job-json>
```

CLI 不包含工程参数解析、任意 Python 文件执行、许可证切换或第二份 workflow 注册表。
