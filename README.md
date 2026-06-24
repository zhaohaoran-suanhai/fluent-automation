# Fluent Automation

这是一个用于 Ansys Fluent 2024 R1 的 Python 自动化项目。

本机已检测到 Fluent：

```text
D:\FIUENT\ANSYS Inc\v241\fluent\ntbin\win64\fluent.exe
```

## 首次使用

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
python .\scripts\check_install.py
```

## 路线一：Journal 批处理

Journal/TUI 方式最稳，适合 Fluent 2024 R1 的批量运行和参数扫描。

生成一个示例 journal：

```powershell
python -m fluent_automation.journal --output examples\journals\smoke_check.jou
```

后台运行 journal：

```powershell
python -m fluent_automation.run_journal --journal examples\journals\smoke_check.jou --dry-run
```

确认命令无误后去掉 `--dry-run`。这个示例 journal 不读取真实 case，只用于检查 Fluent 能否被命令行启动。

## 路线二：PyFluent

PyFluent 是 Ansys 官方 Python 接口。由于本机 Fluent 是 2024 R1，依赖被固定为：

```text
ansys-fluent-core==0.37.0
```

测试 PyFluent 启动：

```powershell
python -m fluent_automation.launch_pyfluent --dry-run
```

确认参数后去掉 `--dry-run`。如果许可证或版本发现失败，先使用 journal 批处理路线开展自动化。

## 已跑通的小仿真

项目中已经下载了一个官方示例网格：

```text
examples\cases\lid_driven_cavity.msh
```

这是一个 2D 顶盖驱动方腔。先检查网格：

```powershell
python -m fluent_automation.journal --kind mesh-check --output examples\journals\lid_driven_cavity_mesh_check.jou
python -m fluent_automation.run_journal --journal examples\journals\lid_driven_cavity_mesh_check.jou --dimension 2ddp
```

运行 25 步小仿真：

```powershell
python .\scripts\run_lid_driven_cavity.py --iterations 25 --lid-speed 1.0
```

结果会写到：

```text
examples\results\lid_driven_cavity\<timestamp>\
```

其中包含 `lid_driven_cavity.cas.h5`、`lid_driven_cavity.dat.h5` 和 `summary.json`。

注意：在 Fluent 2024 R1 + PyFluent 0.37.0 上，Python 脚本退出后偶尔会留下 `fluent.exe`、`cx2410.exe`、`pythonw.exe` 后台进程。运行下一次仿真前可以在任务管理器里确认一下，或让我帮你清理。

## 常用命令

```powershell
python -m pytest
python -m ruff check .
python -m ruff format .
```
