# 新会话 Ansys 使用与 PyFluent 算例接入文档设计

## 1. 目标

让一个没有当前对话上下文的新 AI 会话进入仓库后，能够仅依靠仓库内说明立即确认：

- 本机 Ansys 的唯一受信执行入口；
- `local_ansys`、`cases`、`workflow_catalog` 和 CLI 的依赖边界；
- 如何把已有 PyFluent 求解脚本改造成受信 workflow；
- 如何依次完成静态检查、Doctor、最小文件闭环和物理验收；
- 哪些许可证、进程和用户文件不得修改。

文档同时面向人工开发者，但以“新会话能够自动发现并遵循”为首要验收标准。

## 2. 采用方案

采用“双层文档 + 自动门禁”方案：

1. 根目录 `AGENTS.md` 是短小、强制、自动发现的规则入口；
2. `docs/guides/integrating-pyfluent-case.md` 是完整的逐步接入手册；
3. 根 README 和 `docs/README.md` 只做索引和边界摘要，不复制完整流程；
4. 架构测试防止文档重新指向旧模块或平行启动路线。

不把全部细节塞入 `AGENTS.md`，避免代理规则过长；也不只依赖普通指南，因为新会话不一定主动发现它。

## 3. 文档职责

### 3.1 根目录 `AGENTS.md`

`AGENTS.md` 只保存所有后续任务都必须遵守的仓库规则：

- 真实 Ansys 任务只通过 `scripts/windows/run-ansys-job.ps1 -Job <job-json>` 执行；
- 不直接启动 `fluent.exe`，不新增每算例 PowerShell，不让 job 指向任意 Python 文件；
- 本机配置、启动器、Runner、权限探针、诊断和进程审计属于 `fluent_automation.local_ansys`；
- 几何角色、网格策略、物理设置和验收属于 `fluent_automation.cases.<case_name>`；
- `fluent_automation.workflow_catalog` 是唯一组合根；
- `runtime.*` 和 `workflows.*` 是兼容路径，不接收新实现；
- 不修改许可证文件、许可证服务、Licensing Settings 或用户已有许可环境；
- 不关闭启动前已经存在的 Ansys 进程；
- 输出使用 append-only 新目录，不覆盖既有结果；
- 新算例必须按静态检查、Doctor、最小闭环、物理闭环的顺序推进；
- 开发前必须阅读详细接入指南，钢水算例是当前规范参考实现。

该文件不复制 job schema、Python 样板或故障排查表，只链接到权威指南。

### 3.2 `docs/guides/integrating-pyfluent-case.md`

新指南是“从现有 PyFluent 脚本到受信算例”的唯一详细说明，包含：

1. 接入前判断：脚本输入、求解模式、几何/流体域、边界、物理模型和验收是否明确；
2. 拆分原则：删除脚本自有启动、许可证修改、输出目录和进程清理逻辑；
3. 标准目录结构；
4. `workflow.py` 可调用函数职责与 `WorkflowResult` 验收语义；
5. `registration.py` 的 `WorkflowSpec`、输入字段和参数字段示例；
6. 在唯一 `workflow_catalog.py` 中组合注册函数；
7. 严格 job JSON 示例；
8. Solver 和 Fluent Meshing 的接入差异；
9. 假会话、注册表、架构和物理验收测试；
10. 受限环境权限门禁与宿主 PowerShell 运行；
11. checkpoint、acceptance、launch report 和 process audit 的验收方法；
12. 配置、权限、启动、许可、连接、文件、网格、物理和求解错误的分层；
13. SpaceClaim、Workbench 后续接入的只读源文件、结果副本和显式适配器约束；
14. 一份新会话可以逐项执行的完成清单。

指南中的代码片段使用通用 `example_case` 名称，不复制钢水物理设置。涉及具体实现时链接到钢水 workflow 和 registration。

### 3.3 README 索引

根 README 在模块边界和唯一入口附近增加“新算例接入”索引。`docs/README.md` 将新指南列为开发新算例前必读，并说明：

- 启动故障阅读本机启动手册；
- job、策略和产物阅读 Runner 手册；
- 把 PyFluent 脚本接入仓库阅读新指南；
- 钢水几何、网格和 VOF 流程阅读钢水算例手册。

## 4. 标准接入数据流

新会话和人工开发者统一执行：

```text
读取 AGENTS.md
  -> 阅读 integrating-pyfluent-case.md
  -> 明确求解域、边界、物理模型和硬验收
  -> 将工程逻辑放入 cases/<case_name>/workflow.py
  -> 在 cases/<case_name>/registration.py 注册
  -> 在 workflow_catalog.py 组合注册函数
  -> 创建严格 job JSON
  -> 运行单元测试和架构门禁
  -> 运行 Solver/Meshing Doctor
  -> 运行最小文件闭环
  -> 运行物理闭环并检查 acceptance
  -> 独立重载关键结果
  -> 核对 process audit 和用户进程保护
```

不允许在此数据流中插入直接 `fluent.exe`、任意 `powershell -Command`、未注册 Python 文件或第二个 Runner。

## 5. 错误处理原则

新指南必须要求先确认错误发生层级，再决定处理动作：

- 静态配置和路径错误不归因于许可证；
- 权限探针失败时不启动 Ansys；
- Fluent 已连接后的文件、网格或求解错误不回退到许可证排查；
- 只有明确发生在 journal/case 读取前的许可错误才进入许可层诊断；
- 文档不提供许可证绕过、服务切换或非授权配置修改；
- 任何失败都保留 sidecar/checkpoint，不覆盖既有运行目录。

## 6. 自动验证

新增文档架构测试至少验证：

- 根目录 `AGENTS.md` 存在；
- `AGENTS.md` 指向详细指南和唯一 PowerShell 入口；
- `AGENTS.md` 包含 `local_ansys`、`cases` 和 `workflow_catalog`；
- 详细指南包含 workflow、registration、job JSON、Doctor、最小闭环、物理验收和进程审计；
- 当前指南不把 `runtime.*` 描述为新增代码位置；
- 当前指南不出现已删除的 `fluent-doctor.ps1` 或直接 `fluent.exe -i` 推荐命令；
- 既有完整 pytest、Ruff、`git diff --check` 和 PowerShell 解析继续通过。

文档示例不启动真实 Ansys。真实主机回归只在文档或入口实现发生行为变化时执行；本次纯文档增强不重复运行钢水求解。

## 7. 范围边界

本次只增加和整理文档及其架构测试，不新增算例脚手架命令，不修改 job schema，不改变 PowerShell 外部接口，不修改本机策略和许可证配置，也不提交 Git 变更。

后续若需要自动生成案例骨架，应单独设计 scaffold 命令，不能把模板生成逻辑混入 `local_ansys`。
