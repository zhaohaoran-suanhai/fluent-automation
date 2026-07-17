# 仓库文档知识库重组设计

## 1. 目标

把仓库文档分为“当前规范”和“历史归档”两层，使新的 Agent 会话能够用最小阅读集理解仓库的
当前能力、唯一执行路线和新算例接入方法，同时保留开发过程中的设计与实施记录供追溯。

本次整理不修改仿真代码、算例行为、本机配置或真实运行结果，不进行 Git 提交。

## 2. 当前问题

当前文档存在以下结构性问题：

- `docs/designs/`、`docs/plans/` 和 `docs/superpowers/` 都保存开发过程文档，但层级和命名不一致；
- `docs/superpowers/` 是工具过程产生的特殊目录，不应成为仓库知识结构的一部分；
- 根 `AGENTS.md` 和 `README.md` 尚未完整登记汽车外流场工作流与当前能力；
- 汽车算例的操作真相主要散落在设计和实施计划中，案例 README 不足以指导新会话；
- 新会话需要在多份长指南和历史文档之间自行拼接当前状态，容易浪费上下文或恢复旧路线；
- 历史计划中的旧路径、未完成状态和已放弃方案可能被全文搜索误认为现行规范。

## 3. 文档分层

整理后的文档结构为：

```text
docs/
├─ README.md
├─ current-capabilities.md
├─ guides/
│  ├─ agent-onboarding.md
│  └─ 现有操作指南
└─ archive/
   ├─ README.md
   ├─ designs/
   └─ plans/
```

各层职责固定如下：

| 位置 | 职责 | Agent 阅读优先级 |
| --- | --- | --- |
| `AGENTS.md` | 强制安全规则、模块边界、唯一执行路线 | 最高，进入仓库后首先读取 |
| `README.md` | 项目概览、快速入口、已注册能力摘要 | 高 |
| `docs/current-capabilities.md` | 当前已验证闭环、几何路线、结果等级和功能边界 | 高 |
| `docs/guides/agent-onboarding.md` | 新会话最小阅读集、任务分类和执行顺序 | 高 |
| `docs/guides/` 其他文件 | Runner、SpaceClaim、Meshing、Solver 的详细现行规范 | 按需 |
| `src/fluent_automation/cases/*/README.md` | 单个案例的输入、语义、阶段、基线和限制 | 按案例必读 |
| `docs/archive/` | 历史设计、实施计划和决策追溯 | 默认不读，仅在追溯时使用 |

`AGENTS.md`、现行指南和案例 README 是规范来源。历史归档不能覆盖或替代现行规范。

## 4. 归档迁移

迁移规则为：

```text
docs/designs/*            -> docs/archive/designs/*
docs/plans/*              -> docs/archive/plans/*
docs/superpowers/specs/*  -> docs/archive/designs/*
docs/superpowers/plans/*  -> docs/archive/plans/*
```

迁移后删除空的 `docs/designs/`、`docs/plans/` 和 `docs/superpowers/`。归档文件保留原文件名，
以维持日期、主题和历史检索能力。若出现同名文件，迁移必须停止并显式解决，不允许覆盖。

归档文档不批量改写旧内容。`docs/archive/README.md` 必须明确说明：

- 这些文件描述的是产生时的仓库状态；
- 旧路径、未完成清单和已放弃路线不再是实施依据；
- 新 Agent 默认不应递归阅读归档；
- 只有在追溯某个决策、失败原因或历史 API 发现时才进入归档；
- 当前事实以 `AGENTS.md`、`docs/current-capabilities.md`、`docs/guides/` 和案例 README 为准。

## 5. 当前知识入口

### 5.1 `docs/current-capabilities.md`

该文件集中记录：

- 支持的本机应用和版本边界；
- 唯一 Runner 和标准证据协议；
- 钢水充型、Batterie 换热器、汽车外流场三个真实闭环；
- 已验证的几何和网格路线；
- 最小闭环、生产网格、物理收敛和工程有效性的区别；
- 适合直接复用、需要新案例开发和当前未验证的能力；
- 新案例应参考哪个现有案例。

该文件只保存稳定事实和能力边界，不保存长篇运行过程。

### 5.2 `docs/guides/agent-onboarding.md`

该文件作为新会话的短入口，固定执行顺序为：

1. 读取根 `AGENTS.md`；
2. 检查工作树并保护用户改动；
3. 阅读当前能力矩阵；
4. 明确输入、求解域、单位、边界、材料、模型和验收；
5. 对输入和任务进行路线分类；
6. 阅读对应案例 README 和必要的详细指南；
7. 先静态检查和测试，再 Doctor、最小文件闭环、物理闭环和独立重载；
8. 所有真实 Ansys 任务只使用唯一 Runner；
9. 新 CAD 或语义不确定时停在人工批准门禁；
10. 未经用户明确授权不提交、推送或清理工作树。

该文件不复制长篇 API 示例，只链接到详细指南。

## 6. 现有入口更新

### 6.1 `AGENTS.md`

保留现有安全不变量，并补充：

- 新会话的最小必读顺序；
- 三个已验证案例的共同闭环定义；
- 汽车的 `fluent_fault_tolerant_wrap_v1` 路线；
- `coarse_closure_ready` 与 `production_mesh_ready` 的区别；
- 新 CAD 必须使用对应案例审计，不能把 Batterie 审计误用为通用入口；
- 历史归档默认不读且不能作为当前实施依据。

### 6.2 根 `README.md`

更新项目结构、文档入口和已注册 workflow 表，加入汽车五个 workflow，并把长篇案例状态压缩为
指向当前能力矩阵和案例 README 的摘要，避免根 README 继续累积运行历史。

### 6.3 `docs/README.md`

改为知识库导航页，优先列出：

1. `AGENTS.md`；
2. `current-capabilities.md`；
3. `guides/agent-onboarding.md`；
4. 按任务选择的详细指南；
5. 最后才是 `archive/`。

### 6.4 汽车案例 README

补充以下当前事实：

- 输入 SCDOC 和版本化批准契约的关系；
- 五个 workflow 及阶段输入输出；
- FTM role STL、外部 enclosure、material point 和单一外部流体域；
- 粗网格质量和单元数；
- Solver 基线和独立重载；
- 当前仅为自动化最小闭环，不是生产网格或工程级气动结论。

## 7. 真相源与防漂移

文档不得成为与代码平行的 workflow 注册表。已注册 workflow 的最终事实仍来自
`src/fluent_automation/workflow_catalog.py` 和各案例 `registration.py`。

验证至少包括：

- 现行文档中不再引用 `docs/designs`、`docs/plans` 或 `docs/superpowers`；
- `docs/superpowers` 不存在；
- 根 README 列出的汽车 workflow 与注册代码一致；
- `AGENTS.md` 不把 Batterie 审计描述成所有新 CAD 的通用审计；
- 所有新增或修改的 Markdown 相对链接指向存在文件；
- `git diff --check` 通过；
- 文档整理不修改现有 Python 和测试文件。

如果为了自动验证文档结构需要增加测试，只允许增加静态文档一致性测试，不改变运行时行为。

## 8. 非目标

本次整理不包括：

- 创建或安装 Agent skill；
- 修改 Runner、SpaceClaim、Meshing 或 Solver 实现；
- 重跑任何真实 Ansys 任务；
- 删除历史设计或失败证据；
- 提交、推送或创建 PR；
- 把历史归档转换成当前规范；
- 把案例专属几何和物理语义上移到通用层。

Agent skill 在文档体系稳定后单独设计，并只作为当前文档的流程导航器。

## 9. 验收标准

完成后必须满足：

- `docs/` 顶层只保留当前知识入口、`guides/` 和 `archive/`；
- 三类历史目录已经按类型统一归档，且没有覆盖或丢失文件；
- 新会话只读 `AGENTS.md`、当前能力矩阵、Agent 接入指南和目标案例 README 即可建立正确背景；
- 汽车外流场已出现在当前能力、workflow 列表和案例说明中；
- 历史文档被清楚标记为非现行依据；
- 所有文档链接和静态检查通过；
- 工作树中原有汽车代码及测试改动保持不变；
- 没有 Git 提交。
