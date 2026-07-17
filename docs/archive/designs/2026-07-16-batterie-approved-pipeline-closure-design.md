# Batterie 已批准几何自动流水线与重载闭环设计

## 1. 目标

把当前已经真实验证的 Batterie 分阶段算例收敛为两个可验收能力：

1. Agent 能从已人工确认的固定 CAD 出发，沿受信 job 分阶段自动推进到 Fluent Solver；
2. 最终 case/data 必须在全新 Solver 会话中独立重载，只有重载审计通过才声明完整闭环。

本设计不把当前等温五步验证扩大解释为收敛、定量压降或换热性能计算，也不支持未经人工
确认的新 CAD 自动进入构造、网格或求解。

## 2. 核心原则

- 真实 Ansys 任务继续只通过 `scripts/windows/run-ansys-job.ps1 -Job <job-json>` 执行；
- 不新增第二套启动器，不建立混合 SpaceClaim、Meshing 和 Solver 的巨型 workflow；
- 流水线控制器只读取证据、判断状态和生成下一阶段 job，不直接启动 Ansys；
- 通用层只实现批准清单、哈希、版本和阶段证据校验；
- 端口、中心路径、D20 流体域和物理设置等工程语义继续归属 Batterie 案例层；
- 每个真实阶段使用新的 append-only 结果目录，失败证据不覆盖、不删除；
- 本轮不创建 commit。

## 3. 受信几何批准机制

### 3.1 通用批准契约

仓库保存一个受版本控制的批准清单。通用字段包括：

- `schema_version`：批准清单结构版本；
- `case_id`：案例标识；
- `approval_status`：必须为 `approved`；
- `source_sha256`：已人工确认 CAD 的 SHA-256；
- `workflow_contract_version`：批准所针对的案例 workflow 契约版本；
- `approved_route`：允许使用的几何处理路线标识；
- `approved_evidence`：案例专属的人工确认结论。

批准清单不保存源 CAD 的本机绝对路径。运行时必须对实际输入文件重新计算 SHA-256，并与
清单精确匹配。源文件变化、状态不是 `approved`、契约版本不一致或字段缺失时，流水线状态
固定为 `manual_review_required`。

### 3.2 Batterie 批准内容

Batterie 当前批准内容固定包括：

- 两个真实外部端口；
- 一根连续蛇形内部流路；
- 15 个有序中心路径载体、16 个节点、两个端点、无分支；
- 内径 20 mm、外径 22 mm；
- 几何路线为在空白 SpaceClaim 文档中沿已验收路径 Sweep D20 圆截面；
- 禁止外部空气 enclosure、12 条独立流路、删除 cap 后 Volume Extract。

`geometry_measure` 继续固定输出 `ready_for_extraction=false`，表示自动测量本身没有人工批准
权限。`geometry_build_fluid` 必须显式接收批准清单，并同时核对批准清单、实际 STEP、
measurement 和 centerline inventory 的源哈希及案例契约。

## 4. 分阶段流水线控制器

### 4.1 职责

案例层新增一个纯 Python 流水线状态机。它负责：

- 读取源 CAD 和批准清单；
- 发现并验证已有阶段结果；
- 判断当前流水线状态；
- 生成下一阶段规范化 job JSON；
- 在全部阶段通过后写出 `pipeline-complete.json`。

它不得导入 PyFluent、调用 SpaceClaim、创建 Ansys 子进程或绕过 Runner。Agent 仍逐个使用
唯一 PowerShell Runner 执行控制器生成的 job。

### 4.2 阶段顺序

固定阶段为：

```text
approved source STEP
  -> geometry_measure
  -> geometry_build_fluid
  -> mesh
  -> solve
  -> reload_audit
  -> complete
```

对于完全相同且已批准的 CAD，不要求每次重新人工打开 SpaceClaim。若不存在有效测量结果，
从 `geometry_measure` 开始；若已有结果满足硬门禁，则从下一个未完成阶段恢复。

### 4.3 阶段证据门禁

一个阶段只有同时满足以下条件才可供下游使用：

- 根 `checkpoint.json` 的 `ok=true`；
- 根 `acceptance.json` 的 `ok=true`；
- 启动报告显示进程已启动并正常退出；Fluent 阶段还必须 `connected=true`；
- `exit_confirmed=true`；
- `process_audit.json` 的 `ownership.remaining_pids=[]`；
- 阶段要求的产物存在且非空；
- 上下游源哈希或输入产物身份一致；
- workflow 专属的 `ready_for_*` 门禁为真。

任何条件失败时不得自动跳过。控制器报告具体阶段和原因，并保持可恢复状态。

## 5. 独立 Solver 重载审计

新增注册 workflow `batterie_heat_exchanger.reload_audit`：

- `application=fluent`；
- `mode=solver`；
- 输入为最终 `.cas.h5`；
- 同目录必须存在同名 `.dat.h5`；
- 在全新 Solver 会话中读取 case/data；
- 回读压力基、稳态、层流、能量关闭、`water-liquid`、单一 `fluid` 单元域、
  `inlet/outlet/wall` 边界及入口/出口关键值；
- 验证至少一个求解字段可读，迭代位置与写出结果一致；
- 正常关闭会话并通过进程审计。

只有该 workflow 的 acceptance、启动退出和进程证据全部通过，流水线才可进入 `complete`。

## 6. Runner 成功与错误语义

Meshing 和 Solver workflow 不再吞掉 `close_fluent_session` 异常。workflow acceptance 必须包含
并要求实际启动报告的正常连接和退出状态。

Runner 应保留已知异常的精确失败阶段：

- 启动前失败：`process_start`、`licensing_checkout` 或 `pyfluent_connection`；
- 输入文件读取失败：`file_read`；
- SpaceClaim/Meshing 几何操作失败：`mesh_or_geometry`；
- Fluent 设置、初始化或迭代失败：`solver_execution`；
- 文件存在性、报告内容或验收失败：`artifact_validation`；
- 进程无法退出：`process_cleanup`。

Fluent 已成功连接后发生的 API、文件和求解错误不得重新标记为 `process_start`。

## 7. 产物与命名

Batterie Fluent workflow 与仓库既有规范统一使用：

```text
evidence/launch_report.json
```

不再同时使用 `launch-report.json`。旧 append-only 结果保持原名，不修改历史证据。

流水线状态目录保存：

```text
pipeline-state.json
jobs/<stage>.json
pipeline-complete.json
```

状态文件只引用现有结果和输入，不复制大型 SCDOC、mesh 或 case/data。

## 8. 淘汰路线与文档更新

当前操作指南和计划不再推荐以下内容：

- Fluent 2024 R1 已否定的旧报告类型；
- 已否定的 Solver/Meshing TUI 或 API 调用；
- 把任一失败的 Solver 结果当作当前基线；
- 外部空气 enclosure；
- 12 条独立流路；
- 删除 cap 后直接 Volume Extract；
- 仅凭退出码、文件存在或有限残差宣布完整成功；
- 跳过独立重载就声明算例已接入并跑通。

真实失败目录继续按 append-only 规则保留，并只作为排障历史引用。操作指南必须提供完整的
阶段顺序、每阶段输入输出、下一 job 生成方式、恢复流程和最终完成标准。

## 9. 测试策略

### 9.1 纯函数

- 批准清单成功解析；
- 未批准、哈希不匹配、契约版本不匹配和字段缺失被拒绝；
- 阶段证据完整时推进；
- checkpoint、acceptance、退出、进程或产物任一失败时停止；
- 下一阶段 job 的 workflow、application、mode、输入和输出目录精确；
- 已完成阶段可恢复且不会重复生成昂贵任务。

### 9.2 Workflow

- `geometry_build_fluid` 缺少或使用无效批准清单时失败；
- reload audit 的假会话证明读取、回读、字段访问、关闭顺序和 acceptance；
- 关闭失败不能产生成功结果；
- 启动后异常具有正确的 `JobStage`。

### 9.3 静态与真实验证

- 完整 pytest；
- Ruff；
- `git diff --check`；
- 唯一 PowerShell Runner 语法解析；
- 通过现有成功阶段证据验证流水线恢复；
- 使用新的 append-only 目录真实执行 reload audit；
- 不重复运行已经通过的 SpaceClaim 和 Meshing 阶段。

## 10. 完成标准

只有同时满足以下条件才可声明本设计完成：

```text
pipeline status = complete
approval source hash = actual CAD hash
all stage checkpoint.ok = true
all stage acceptance.ok = true
all stage exit_confirmed = true
all stage remaining_pids = []
reload_audit.ok = true
full pytest / Ruff / diff check / PowerShell parser = pass
```

`complete` 只表示已批准几何到等温 Solver smoke 的自动化和结果重载闭环完成。由于能量方程
关闭、当前网格无边界层且计算未要求收敛，它仍不表示定量压降或换热计算已经有效。
