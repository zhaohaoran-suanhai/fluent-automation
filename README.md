# Fluent Automation

这是一个用于 Ansys Fluent 2024 R1 的 Python 自动化项目。本机 Solver/Meshing
自动化只有一个启动入口：`fluent_automation.runtime` 通过 PyFluent 启动并管理
会话。Journal/TUI 只能在该受控会话内执行操作；应用脚本不得直接启动 `fluent.exe`。

## 项目结构

```text
src/fluent_automation/      通用 Fluent 自动化能力
examples/cases/             可提交的小型示例网格
examples/journals/          可提交的示例 journal
examples/steadytest_001/    独立 CGNS 算例封装
examples/steel_filling_001/ 已验证的钢水充型完整流程
examples/results/           本地运行结果，默认不提交
docs/designs/               中文设计文档
docs/guides/                中文操作指南和防错手册
docs/plans/                 中文实施计划
```

通用能力放在 `src/fluent_automation`，具体算例放在 `examples`。只有确认可被多个
算例复用的能力才上移到通用包。

### 脚本组织约定

- 可复用的核心逻辑必须放在 `src/fluent_automation/`，不能复制到入口脚本中。
- 跨平台 Python 入口脚本放在 `scripts/`。
- PowerShell、CMD 等 Windows 专用包装脚本放在 `scripts/windows/`。
- Windows 包装脚本只负责参数传递、环境检查和调用 Python 入口，不得自行实现或复制
  Fluent 启动、许可证选择、超时及会话退出逻辑。
- 不新建含义模糊的根目录 `tools/`；如果以后增加其他平台的包装脚本，按平台建立
  `scripts/linux/` 等目录。

## 算例开发边界

新算例复用统一启动、运行目录、检查点和证据结构，但几何角色与物理设置必须由算例
独立确认。Batterie 换热器下一轮工作的求解域是蛇形管道内部体积：两个圆孔分别作为
入口和出口，管道内表面作为壁面；不得重新建立外部空气 enclosure。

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

## 唯一 Fluent 启动入口

PyFluent 是 Ansys 官方 Python 接口。由于本项目面向 Fluent 2024 R1，依赖固定为：

```text
ansys-fluent-core==0.37.0
```

检查统一启动参数：

```powershell
python -m fluent_automation.launch_pyfluent --dry-run
```

启动新的真实算例前，先阅读：

- `docs/guides/fluent-local-launch-runbook.md`
- `docs/guides/reusable-fluent-case-workflow.md`

如果许可证、版本发现或 AWP_ROOT 设置不稳定，应先按启动手册完成错误分层，
不要直接切换到另一条启动路线并重新猜测许可证问题。

不启动 Fluent 的静态检查：

```powershell
python -m fluent_automation.runtime.preflight --mode solver --level 0
python -m fluent_automation.runtime.doctor --mode solver --level 1
.\scripts\windows\fluent-doctor.ps1 -Mode meshing -Level 1
```

Level 2 会真实启动并立即退出 Fluent，只有在明确需要冒烟验证时使用：

```powershell
python -m fluent_automation.runtime.doctor --mode solver --level 2 `
  --launch-report examples\results\doctor\launch_report.json
```

## 已跑通的小仿真

仓库中包含一个可提交的小型官方示例网格：

```text
examples\cases\lid_driven_cavity.msh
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
