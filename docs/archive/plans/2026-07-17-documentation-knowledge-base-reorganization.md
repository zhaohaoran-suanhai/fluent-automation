# 仓库文档知识库重组实施计划

> **For agentic workers:** 按任务顺序在当前会话内联执行；每个任务完成后检查差异。不得派生第二套
> 文档真相源，不得修改仿真运行时代码。

**Goal:** 将开发过程文档统一归档，建立面向新 Agent 会话的短知识入口，并让当前文档准确反映
钢水、Batterie 换热器和汽车外流场三个已验证闭环。

**Architecture:** `AGENTS.md` 保存强制不变量，`docs/current-capabilities.md` 保存当前能力事实，
`docs/guides/agent-onboarding.md` 负责新会话路由，案例 README 保存案例语义；历史设计和计划统一
移动到 `docs/archive/designs/` 与 `docs/archive/plans/`，默认不参与 Agent 上下文。

**Tech Stack:** Markdown、PowerShell、Git、Python 3.11、pytest。

## Global Constraints

- 不修改 `src/fluent_automation/**/*.py`、`tests/**/*.py`、本机配置或真实仿真结果。
- 保留当前工作树中未提交的汽车算例代码和测试改动。
- 不删除历史设计或实施计划；只进行无覆盖的类型保留迁移。
- 不建立 `docs/superpowers` 或其他工具专属文档层级。
- 当前规范优先级固定为 `AGENTS.md`、当前能力矩阵、现行指南、案例 README、历史归档。
- 不创建或安装 Agent skill；skill 在文档体系稳定后单独设计。
- 不进行 Git 提交、推送、PR、重置或工作树清理。

---

### Task 1: 统一归档历史设计和实施计划

**Files:**
- Create: `docs/archive/README.md`
- Move: `docs/designs/*.md` -> `docs/archive/designs/*.md`
- Move: `docs/plans/*.md` -> `docs/archive/plans/*.md`
- Move: `docs/superpowers/specs/*.md` -> `docs/archive/designs/*.md`
- Move: `docs/superpowers/plans/*.md` -> `docs/archive/plans/*.md`
- Preserve: `docs/archive/designs/2026-07-17-documentation-knowledge-base-reorganization-design.md`
- Preserve: `docs/archive/plans/2026-07-17-documentation-knowledge-base-reorganization.md`

**Interfaces:**
- Consumes: 已确认的类型保留归档设计。
- Produces: 只有 `archive/designs` 与 `archive/plans` 两类历史入口；后续当前文档可稳定链接到
  `docs/archive/README.md`。

- [ ] **Step 1: 统计源文件并检查目标重名**

运行只读 PowerShell，分别列出四个源集合，确认数量为 `18 + 19 + 1 + 1`，并检查目标目录中除
本次设计和计划外没有同名文件。若存在重名，停止迁移，不允许 `-Force` 覆盖。

- [ ] **Step 2: 创建归档说明**

使用 `apply_patch` 创建 `docs/archive/README.md`，写明归档用途、当前真相源、默认不读规则、
历史内容不应直接实施以及设计/计划子目录职责。

- [ ] **Step 3: 执行无覆盖迁移**

先解析并核对源和目标的绝对路径都位于
`C:\Users\25335\Documents\GitHub\fluent-automation\docs`，再使用同一个 PowerShell 会话中的
`Move-Item -LiteralPath` 逐文件移动。不得使用递归删除命令，不得覆盖目标。

- [ ] **Step 4: 验证旧目录已经自然消失或为空**

检查：

```powershell
Test-Path .\docs\superpowers
Test-Path .\docs\designs
Test-Path .\docs\plans
```

如果移动后留下空目录，使用非递归 `Remove-Item -LiteralPath` 删除这三个已确认的空目录。
预期三个路径最终均为 `False`。

- [ ] **Step 5: 核对归档数量**

预期 `docs/archive/designs` 包含原 19 份历史设计和本次设计；`docs/archive/plans` 包含原 20 份
历史计划和本次计划。按文件名比较迁移前后的集合，确认没有丢失。

### Task 2: 建立当前能力矩阵和新会话短入口

**Files:**
- Create: `docs/current-capabilities.md`
- Create: `docs/guides/agent-onboarding.md`

**Interfaces:**
- Consumes: 三个案例 README、注册代码、真实成功 checkpoint/acceptance 和已确认的功能边界。
- Produces: `AGENTS.md`、根 README 和 `docs/README.md` 可以引用的两个稳定入口。

- [ ] **Step 1: 编写当前能力矩阵**

使用 `apply_patch` 创建 `docs/current-capabilities.md`，包含：

- 支持的 SpaceClaim/Fluent Meshing/Fluent Solver 2024 R1 边界；
- 唯一 Runner、workflow 注册、append-only 证据和独立重载能力；
- 钢水 VOF、Batterie 中心线重建内流道、汽车 FTM 外流场三类路线；
- 每个案例的输入、主要阶段、当前结果等级和明确限制；
- 可以直接复用、需要案例开发、尚未验证三档能力；
- `complete`、`coarse_closure_ready`、`production_mesh_ready`、物理收敛和工程有效性的区别；
- 新案例参考路线选择表。

不得把本机忽略结果目录作为唯一事实来源；数值基线同时链接到对应案例 README。

- [ ] **Step 2: 编写 Agent 新会话入口**

使用 `apply_patch` 创建 `docs/guides/agent-onboarding.md`，控制为短指南，只包含：

- 最小必读顺序；
- 工作树和源文件保护；
- 输入/物理/几何分类；
- 对应案例和详细指南路由；
- 静态检查、Doctor、最小文件闭环、物理闭环、独立重载顺序；
- 唯一 Runner 命令模板；
- 失败证据读取顺序；
- 人工几何批准、提交授权和停止条件。

详细 API 和长 job 示例只链接现有指南，不在短入口重复。

- [ ] **Step 3: 自检两份入口的一致性**

确认两份文件都把汽车标记为粗网格自动化最小闭环，不宣称生产网格；Batterie 不宣称换热有效；
钢水保持 VOF 初值和 0/2/10 步门禁。

### Task 3: 更新仓库级当前文档入口

**Files:**
- Modify: `AGENTS.md`
- Modify: `README.md`
- Modify: `docs/README.md`

**Interfaces:**
- Consumes: `docs/current-capabilities.md`、`docs/guides/agent-onboarding.md` 和新归档结构。
- Produces: 新 Agent 从仓库根目录开始即可获得正确阅读优先级和当前 workflow 摘要。

- [ ] **Step 1: 更新 `AGENTS.md`**

使用 `apply_patch`：

- 在开头加入最小必读顺序；
- 声明 `docs/archive` 默认不读、不作为当前实施依据；
- 将新 CAD 规则改成“使用对应案例的审计 workflow”，不把 Batterie 审计当作通用入口；
- 增加汽车 FTM 路线、角色、粗网格和生产网格边界；
- 增加三个闭环共享的独立重载与证据定义；
- 保留所有既有安全和不提交规则。

- [ ] **Step 2: 更新根 `README.md`**

使用 `apply_patch`：

- 把目录树中的 `docs/designs`、`docs/plans` 替换为当前入口和 `docs/archive`；
- 在算例开发边界中链接当前能力矩阵；
- 在 workflow 表加入汽车五个注册项；
- 增加三个闭环的短摘要和限制；
- 把详细运行历史导向案例 README/能力矩阵，避免继续扩大根 README；
- 不改动真实执行命令和版本约束。

- [ ] **Step 3: 重写 `docs/README.md` 导航顺序**

使用 `apply_patch` 将其调整为：当前规范入口、按任务选择指南、案例文档、结果协议、历史归档。
明确历史目录已经移动，`archive` 不是新会话必读项。

### Task 4: 补齐案例级当前事实和结果目录说明

**Files:**
- Modify: `src/fluent_automation/cases/car_external_aero/README.md`
- Modify: `src/fluent_automation/cases/README.md`
- Modify: `examples/results/README.md`

**Interfaces:**
- Consumes: 汽车注册代码、最终 geometry audit、geometry prepare、mesh、solve 和 reload audit 证据。
- Produces: 当前能力矩阵可链接的案例真相源；结果目录不再只描述 Batterie 基线。

- [ ] **Step 1: 扩写汽车案例 README**

使用 `apply_patch` 写明：

- 求解对象和输入批准契约；
- 五个 workflow 的职责与交接；
- `fluent_fault_tolerant_wrap_v1`、role STL、18 个对象、外部 enclosure、material point、
  单一 `external-fluid` 和 hexcore；
- 最终粗网格为 216,595 单元、最小正交质量 0.062、最大偏斜度 0.79885869、无负单元；
- 30 m/s、SST、50+150 步、气动力/质量守恒报告和新会话重载；
- `coarse_closure_ready=true`、`production_mesh_ready=false`、无边界层和不得宣称工程精度；
- 真实任务仍只允许唯一 Runner。

- [ ] **Step 2: 更新案例总览 README**

增加钢水、Batterie、汽车和 CGNS 验证的简短索引，说明每个案例 README 是案例语义真相源，
而 `local_ansys` 不包含这些语义。

- [ ] **Step 3: 平衡结果目录 README**

保留标准产物和 append-only 规则；将底部单一 Batterie 状态扩展为“本机已验证基线索引”，加入
汽车成功阶段和粗网格限制，并链接当前能力矩阵。不得要求提交被 Git 忽略的大型结果。

### Task 5: 验证文档结构、链接和工作树保护

**Files:**
- Verify only: 所有本次修改的 Markdown 文件
- Preserve: `pyproject.toml`、`src/fluent_automation/workflow_catalog.py`、
  `tests/test_workflow_catalog.py`、汽车案例 Python 与测试文件

**Interfaces:**
- Consumes: Tasks 1–4 的完整文档差异。
- Produces: 可确认的结构、链接、注册表一致性和无代码越界证据。

- [ ] **Step 1: 搜索旧目录引用**

运行：

```powershell
rg -n "docs/(superpowers|designs|plans)|docs\\(superpowers|designs|plans)" `
  AGENTS.md README.md docs/README.md docs/guides src examples/results/README.md
```

预期现行文档没有旧目录引用；`docs/archive` 内允许保留历史文字。

- [ ] **Step 2: 验证 Markdown 相对链接**

从每个非归档 Markdown 文件的所在目录解析本地相对链接，忽略 HTTP、锚点和占位符示例，确认
目标存在。发现断链时修正文档，不创建虚假占位文件。

- [ ] **Step 3: 核对 workflow 文档与注册代码**

从 `src/fluent_automation/cases/car_external_aero/registration.py` 读取五个 workflow 名称，确认
根 README 和汽车 README 全部精确出现；同时确认原有钢水和 Batterie workflow 未被删除。

- [ ] **Step 4: 运行静态检查**

运行：

```powershell
git diff --check
python -m pytest tests/test_workflow_catalog.py tests/cases/car_external_aero -q
python -m ruff check .
```

预期全部通过。测试只验证当前已有未提交汽车实现，不触发真实 Ansys。

- [ ] **Step 5: 检查工作树范围**

使用 `git status --short` 和 `git diff --name-status`，确认本次新增变化仅为 Markdown 移动、创建和
修改；原有 Python/测试改动仍存在但内容未被本任务改变。不得提交。

- [ ] **Step 6: 最终人工可读性检查**

按一个新 Agent 的顺序只阅读：

```text
AGENTS.md
docs/current-capabilities.md
docs/guides/agent-onboarding.md
src/fluent_automation/cases/car_external_aero/README.md
```

确认仅凭这四份文件可以回答：唯一运行入口是什么、当前支持什么、如何接入新案例、什么时候必须
停止并请求批准、汽车当前为什么只是粗网格闭环。
