# Fluent Automation

这是一个用于 Ansys Fluent 2024 R1 的 Python 自动化项目。当前优先使用
Journal/TUI 路线做稳妥批处理；PyFluent 路线保留给需要直接操作 Fluent
Python 接口的场景。

## 项目结构

```text
src/fluent_automation/      通用 Fluent 自动化能力
examples/cases/             可提交的小型示例网格
examples/journals/          可提交的示例 journal
examples/steadytest_001/    独立 CGNS 算例封装
examples/results/           本地运行结果，默认不提交
docs/designs/               中文设计文档
docs/plans/                 中文实施计划
```

通用能力放在 `src/fluent_automation`，具体算例放在 `examples`。只有确认可被多个
算例复用的能力才上移到通用包。

## 首次使用

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
python .\scripts\check_install.py
```

`.env.example` 不写入本机绝对路径。若 Fluent 不在 `PATH` 中，请在本地 `.env`
里设置：

```text
FLUENT_EXE=你的 Fluent 可执行文件路径
```

`.env` 是本机配置文件，默认不会提交。

## Journal 批处理

生成一个 smoke-check journal：

```powershell
python -m fluent_automation.journal --output examples\journals\smoke_check.jou
```

后台运行 journal：

```powershell
python -m fluent_automation.run_journal --journal examples\journals\smoke_check.jou --dry-run
```

确认命令无误后去掉 `--dry-run`。

## PyFluent

PyFluent 是 Ansys 官方 Python 接口。由于本项目面向 Fluent 2024 R1，依赖固定为：

```text
ansys-fluent-core==0.37.0
```

测试 PyFluent 启动参数：

```powershell
python -m fluent_automation.launch_pyfluent --dry-run
```

如果许可证、版本发现或 AWP_ROOT 设置不稳定，优先使用 Journal/TUI 路线。

## 已跑通的小仿真

仓库中包含一个可提交的小型官方示例网格：

```text
examples\cases\lid_driven_cavity.msh
```

检查网格：

```powershell
python -m fluent_automation.journal --kind mesh-check --output examples\journals\lid_driven_cavity_mesh_check.jou
python -m fluent_automation.run_journal --journal examples\journals\lid_driven_cavity_mesh_check.jou --dimension 2ddp
```

运行 25 步小仿真：

```powershell
python .\scripts\run_lid_driven_cavity.py --iterations 25 --lid-speed 1.0
```

结果会写到 `examples\results\lid_driven_cavity\<timestamp>\`，不会提交到远程仓库。

## steadytest_001 CGNS 算例

`ANSYS_steadytest_001.cgns` 算例已独立封装在：

```text
examples\steadytest_001\
```

本地真实 CGNS 文件不提交。可以通过命令行传入：

```powershell
python .\examples\steadytest_001\run_validation.py --cgns "你的 CGNS 文件路径"
```

也可以在 `.env` 中设置：

```text
STEADYTEST_001_CGNS=你的 CGNS 文件路径
```

## 常用检查命令

```powershell
python -m pytest
python -m ruff check .
python -m ruff format .
git diff --check
```
