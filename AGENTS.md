# Fluent Automation 代理工作约定

本文件是新 AI 会话进入本仓库后必须首先遵守的规则。详细操作见
[`docs/guides/agent-onboarding.md`](docs/guides/agent-onboarding.md)。

## 0. 新会话最小阅读集

按以下顺序建立当前上下文，不要在开始时递归读取全部文档：

1. 本文件；
2. [`docs/current-capabilities.md`](docs/current-capabilities.md)；
3. [`docs/guides/agent-onboarding.md`](docs/guides/agent-onboarding.md)；
4. 当前目标案例的 `src/fluent_automation/cases/<case_name>/README.md`；
5. 只在对应阶段需要时读取 `docs/guides/` 中的详细手册。

`docs/archive/` 只保存历史设计和实施计划，新会话默认不读。归档中的旧路径、未完成清单、
临时假设和已放弃路线不能覆盖当前指南、案例 README 或代码注册事实。

## 1. 唯一执行路线

- Windows 上的真实 Ansys 任务只允许通过
  `scripts/windows/run-ansys-job.ps1 -Job <job-json>` 执行。
- PowerShell 包装器内部固定调用 `fluent_automation.cli.ansys_job`；不要建立第二个 CLI、
  每算例 PowerShell 或独立 Fluent 启动器。
- 不直接启动 `fluent.exe` 或 `SpaceClaim.exe`，不使用 `subprocess`、`os.system`、
  `Start-Process` 或任意 `powershell -Command` 绕过 Runner。唯一例外是平台内部
  `local_ansys.spaceclaim.launcher` 对仓库固定脚本的受控调用。
- job 只能选择已注册的 workflow，不能包含任意 Python 文件、shell、exe 或命令文本。
- `batterie_heat_exchanger.pipeline` 只负责检查证据并生成“下一阶段”的 job JSON；它本身
  不启动 Ansys。生成的 job 仍必须通过上述唯一 PowerShell Runner 执行。

## 2. 模块边界

依赖方向固定为：

```text
fluent_automation.local_ansys <- fluent_automation.cases
local_ansys + cases <- fluent_automation.workflow_catalog <- fluent_automation.cli
```

- `fluent_automation.local_ansys`：本机 Ansys 配置、启动器、Runner、权限探针、诊断、
  报告和进程审计。这里不放具体工程的几何、网格或物理设置。
- `fluent_automation.cases.<case_name>`：具体算例的输入角色、边界角色、网格策略、
  PyFluent 设置、求解顺序和验收条件。
- `fluent_automation.workflow_catalog`：唯一组合根，只调用平台和案例的注册函数。
- `fluent_automation.cli.ansys_job`：唯一 Python 应用入口，负责把 catalog 注入 Runner。
- 不保留 `fluent_automation.runtime`、`workflow` 或 `workflows` 兼容包；禁止重新引入旧路径。
- 只有 `fluent_automation.local_ansys.launcher` 可以直接调用
  `pyfluent.launch_fluent()` 和 `session.exit()`。
- 只有 `fluent_automation.local_ansys.spaceclaim.launcher` 可以调用 `subprocess.run()` 启动
  `SpaceClaim.exe`，并且只能执行受信脚本根目录内的固定脚本。

## 3. 许可证、权限和进程安全

- 不修改许可证文件、`ansyslmd.ini`、Windows 许可证服务、Licensing Settings 或用户现有
  许可证环境，也不帮助绕过许可证授权。
- 受限 Agent 环境可能无法写 `%APPDATA%\Ansys`。先让 Runner 执行写探针；若结果为
  `execution_environment_blocked`，不要把它误判为 Fluent 安装或许可证损坏。
- 获得真实运行授权后，也只执行固定的 `run-ansys-job.ps1`，不要把通用 PowerShell 或
  Python 解释器作为持久授权入口。
- 不关闭 Agent 启动前已经存在的 Fluent、Cortex、Meshing、SpaceClaim 或 Workbench 进程。
  只允许 Runner 处理本次任务新建且位于策略安装根目录中的归属进程。
- 不修改或删除用户的 `fluenterror.log`。

## 4. 文件和结果规则

- 本机配置读取仓库根目录 `.env`；本机 Runner 策略为
  `config/ansys-runner.local.json`。二者均不得写入许可证正文或秘密。
- job JSON 必须位于 `examples/results/jobs/`。
- 真实输出必须位于策略允许的 `examples/results/` 下，并使用新的、尚不存在的目录。
- 结果目录采用 append-only 语义：不覆盖、不复用、不删除既有成功或失败证据。
- 大型输入和运行结果通常被 Git 忽略；不要为了提交而搬运或缩小真实工程文件。

## 5. 新算例开发顺序

开发前必须阅读 `docs/guides/agent-onboarding.md` 和
`docs/guides/integrating-pyfluent-case.md`，并参考：

- `src/fluent_automation/cases/steel_filling/workflow.py`
- `src/fluent_automation/cases/steel_filling/registration.py`
- `docs/guides/ansys-trusted-job-runner.md`
- `docs/guides/fluent-local-launch-runbook.md`
- `docs/guides/spaceclaim-geometry-audit.md`

顺序不可跳过：

1. 明确求解域、入口、出口、壁面、对称面、材料和单位；
2. 明确可自动判定的硬验收，不以“程序退出码为 0”代替物理验收；
3. 把工程逻辑放入 `cases/<case_name>`，删除脚本自有启动和许可证修改；
4. 编写假会话、输入校验、注册表和架构测试；
5. 运行完整 pytest、Ruff 和 `git diff --check`；
6. 根据目标应用运行 Solver、Meshing 或 SpaceClaim Doctor；
7. 运行最小文件闭环；
8. 运行少量迭代或时间步的物理闭环；
9. 在全新会话中重载关键结果；钢水、Batterie 和汽车均使用各自已注册的
   `reload_audit` workflow；
10. 检查 acceptance、checkpoint、launch report、process audit 和用户进程保护。

## 6. 工程方向防错

- 几何或网格自动化前必须确认真正的流体域，不能凭外观创建 enclosure。
- 钢水案例的规范是唯一 `fluid` 域初始液相 VOF 为 0、入口液相 VOF 为 1，并检查
  第 0/2/10 步液相增长；不得恢复“全域初始为钢水”的错误路线。
- Batterie 换热器的目标流体域是整根相通蛇形盘管的内部体积；两个真实外部端口由
  SpaceClaim 测量和拓扑连通性确认，管道内表面为壁面。不得恢复外部空气 enclosure 路线，
  也不得把轴向各层误判为独立流路。
- 新 CAD、发生内容变化的 CAD，或没有精确批准清单的 CAD，必须先运行对应案例的只读几何
  审计并人工核对证据。Batterie 使用 `geometry_audit`/`geometry_measure`，汽车使用
  `car_external_aero.geometry_audit`；不得把某个案例的几何语义当成通用审计。处于
  `manual_review_required` 或 `truth_status=pending_review` 时禁止构造、网格或求解。
- 已知 Batterie CAD 只有在源文件 SHA-256 与版本化
  `src/fluent_automation/cases/batterie_heat_exchanger/approved_geometry.json` 完全相等时，才允许
  `geometry_build_fluid` 继续。哈希、案例、契约版本、批准路线任一不符都必须硬停止，不能沿用
  旧批准。
- 已批准 Batterie 的规范阶段顺序固定为 `geometry_measure -> geometry_build_fluid -> mesh ->
  solve -> reload_audit`；只有五阶段形成同一上游引用链、退出和进程审计均通过后，控制器才可
  写 `pipeline-complete.json`。`complete` 不表示收敛，也不表示换热有效。
- 汽车外流场的已批准路线是 `fluent_fault_tolerant_wrap_v1`：SpaceClaim 只输出按
  `car_body/wheels` 组织的角色表面，实际 wrapping、外部 enclosure、material point 和单一
  `external-fluid` 由 `car_external_aero.mesh` 完成。不得退回已经证明共形表面网格失败的旧路线，
  也不得在未批准时切换几何路线。
- 汽车当前真实基线是无边界层的 `coarse_closure`。只有
  `coarse_closure_ready=true`、`production_mesh_ready=false`，不能据此宣称生产网格、目标
  `y+`、网格无关性或工程级气动精度。
- 钢水、Batterie 和汽车的“闭环”都必须包含结构化阶段验收、关键文件写出、全新 Fluent 会话
  独立重载、`exit_confirmed=true` 和空 `remaining_pids`。退出码为 0、文件非空或同一会话内
  回读都不能单独代替闭环。
- SpaceClaim 和 Workbench 源文件默认只读。自动化应在结果目录创建副本并记录输出，
  不覆盖用户源几何或源工程。

## 7. 提交与验证

- 不自行提交、推送、创建 PR、重置或清理用户工作树；只有用户明确授权后才提交指定范围。
- 工作树可能包含用户未提交内容。保留不相关改动，尤其是 `fluenterror.log` 和运行结果。
- 完成前必须重新运行与改动范围相称的测试；涉及入口或 Runner 时还要解析唯一 PowerShell
  脚本，涉及真实行为变化时才重新运行相应 Ansys 主机回归。
