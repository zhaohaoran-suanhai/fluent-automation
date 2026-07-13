# Fluent Automation 单一有效路线清理设计

## 目标

整理仓库并固定本机 Fluent 自动化的唯一启动路线，删除已经证明物理方向错误、与当前架构重复或只属于一次运行的内容。

## 唯一启动边界

- 所有新的 Solver/Meshing 会话统一通过 `fluent_automation.runtime` 启动。
- 算例脚本复用统一预检、启动报告、超时和退出逻辑，不直接调用 `fluent.exe`。
- Journal/TUI 可以在受控会话中执行求解操作，但不能作为另一套绕过预检的 Fluent 启动入口。
- Journal 通过 `runtime.journal.run_journal_in_session()` 在统一会话内执行，不保留直接 CLI 启动兼容层。

## 删除范围

1. 删除把 Batterie 外部空气域作为求解域的文档、配置和运行产物。
2. 删除专为该错误路线开发、尚无有效算例复用的 `preprocess` 实验框架及测试。
3. 删除直接启动 `fluent.exe` 的 CMD 脚本、`run_journal.py` 和 `journal_command()`。
4. 删除一次性 cavity 探测脚本、根目录 Fluent 临时文件、缓存和旧的重复结果。
5. 钢水结果只保留几何/网格基准与最新统一 runtime 验证结果。

## 保留范围

- `src/fluent_automation/runtime/` 和 `src/fluent_automation/workflow/`。
- 钢水案例的正确脚本、文档、几何/网格基准和最新验证结果。
- `.env`、`.venv`、`.vscode` 和本机安装配置。
- CGNS、steadytest、lid-driven-cavity 冒烟案例及其仍被调用的 Journal 基础能力。
- 与错误 Batterie 路线无关的通用启动和验证测试。

## 文档调整

- README 只描述统一 runtime 启动路线。
- 删除旧 Batterie 外部空气域入口和半自动前处理框架说明。
- 文档索引明确错误路线已废弃，新的换热器案例必须先确认内部蛇形管流体域。
- `.gitignore` 增加 Fluent Meshing 临时目录和一次性输出模式。

## 验收标准

- 仓库中不存在旧 Batterie enclosure/external-air 操作入口。
- 仓库中不存在直接启动 Fluent 的 CMD 脚本。
- 应用级 Python 脚本不直接调用 `pyfluent.launch_fluent`，统一启动模块除外。
- 全量 pytest、ruff 和 `git diff --check` 通过。
- 不产生 commit。
