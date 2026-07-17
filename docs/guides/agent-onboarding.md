# 新 Agent 会话接入指南

本指南是新会话进入仓库时的短入口。详细 API、job 和故障处理按链接按需读取，不要在开始时
递归加载全部历史设计和实施计划。

## 1. 最小必读顺序

1. 根目录 [`AGENTS.md`](../../AGENTS.md)：强制安全规则和唯一执行路线；
2. [`current-capabilities.md`](../current-capabilities.md)：当前已验证能力和边界；
3. 本指南：任务分类和执行顺序；
4. 目标案例的 `src/fluent_automation/cases/<case_name>/README.md`；
5. 只有在对应阶段需要时才读取 Runner、SpaceClaim 或 PyFluent 详细指南。

[`docs/archive/`](../archive/README.md) 是历史追溯区，默认不读，也不能覆盖当前规范。

## 2. 开始前检查

- 确认工作区根目录是 `fluent-automation`，读取当前 `AGENTS.md`；
- 执行 `git status --short`，保护用户未提交改动；
- 不覆盖源 CAD、mesh、case、data 或已有结果目录；
- 明确用户是否允许修改代码、真实启动 Ansys、提交或清理；这些授权彼此独立；
- 确认 `.env` 和 `config/ansys-runner.local.json` 存在，但不输出许可证或秘密；
- 真实输出使用 `examples/results/` 下新的 append-only 目录。

## 3. 先定义问题再运行

至少明确以下事实：

- 输入格式、路径、单位和哈希；
- 真正求解域是内部流体、外部流体、固体还是多域；
- 入口、出口、壁面、对称面、运动边界和非物理辅助对象；
- 稳态或瞬态、材料、相态、能量方程、湍流/多相模型和初值；
- 目标输出是压降、流量、阻力、温度、充型率还是其他量；
- 目标等级是最小自动化闭环、数值收敛还是工程级结果；
- 每个阶段可以自动判定的硬验收和必须人工批准的几何语义。

如果这些事实会改变求解域或物理方向，先停下来获取用户确认，不用软件退出码代替工程定义。

## 4. 选择参考路线

| 输入和任务 | 参考入口 |
| --- | --- |
| 已有 mesh/case/CGNS | `cgns_validation` 或对应 Solver/Meshing Doctor |
| 已清洗唯一流体实体、瞬态 VOF 填充 | `steel_filling` |
| 可由中心路径和截面重建的内部流道 | `batterie_heat_exchanger` |
| 复杂多实体外流场、共形网格失败或需要 wrap | `car_external_aero` |
| 新的几何族或物理模型 | 新建案例 package 和真实回归，不假装已有支持 |

几何路线只能在只读审计后选择。SpaceClaim 中 `open_edge_count=0` 或布尔保存成功，不保证
Fluent 表面三角化和体网格一定成功。

复用现有案例时保留其防错边界：钢水域内初始液相 VOF 为 0、入口为 1，并检查第 0、2、10 步；
Batterie 当前关闭能量方程且没有边界层，不表示换热有效；汽车当前必须保持
`coarse_closure_ready=true`、`production_mesh_ready=false`，不表示生产网格或工程级气动精度。

## 5. 开发与执行顺序

1. 将本机配置、启动和进程逻辑留在 `local_ansys`；
2. 将几何角色、网格参数、物理设置和验收放入 `cases/<case_name>`；
3. 严格声明 registration 的 mode、inputs 和 parameters；
4. 只在 `workflow_catalog.py` 组合注册；
5. 先写并运行输入校验、假会话、注册和架构测试；
6. 运行 pytest、Ruff 和 `git diff --check`；
7. 运行对应应用 Doctor；
8. 先完成最小文件闭环；
9. 再完成少量迭代/时间步的物理闭环；
10. 最后在全新会话中独立重载关键产物。

现行详细指南：

- [将 PyFluent 算例接入受信工作流](integrating-pyfluent-case.md)
- [Ansys 受信任务运行器](ansys-trusted-job-runner.md)
- [Fluent 本机启动与故障分流](fluent-local-launch-runbook.md)
- [可复用 Fluent 案例工作流](reusable-fluent-case-workflow.md)
- [SpaceClaim 几何审计](spaceclaim-geometry-audit.md)

## 6. 唯一真实执行入口

job JSON 放在 `examples/results/jobs/`，真实任务只执行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File `
  .\scripts\windows\run-ansys-job.ps1 `
  -Job .\examples\results\jobs\<job-name>.json
```

不要直接启动 `fluent.exe`、`SpaceClaim.exe`，不要新增案例 PowerShell、任意脚本字段或第二套
Runner。只读 pipeline 控制器可以生成下一阶段 job，但它本身不能启动 Ansys。

## 7. 失败时先读什么

按以下顺序定位，不先随机修改网格参数：

1. 根 `checkpoint.json`：失败阶段和结构化错误；
2. `acceptance.json`：哪一项硬门禁未通过；
3. `evidence/*-checkpoint.json`：应用内部最后成功阶段；
4. `evidence/launch_report.json` 或 SpaceClaim launch report；
5. Fluent transcript、SpaceClaim 日志和应用 error log；
6. `process_audit.json`：退出和残留进程；
7. 上游输入哈希、批准契约和产物引用。

失败结果保持 append-only。只修复观察到的根因并使用新输出目录重试，不删除旧证据、不降低门槛。

## 8. 必须停止并请求确认的情况

- 新 CAD 的流体域、轴、端口、组件角色或允许修复不明确；
- 输入哈希、批准契约、单位或上游产物链不一致；
- 需要切换几何路线或改变用户已批准的物理模型；
- 需要覆盖源文件、清理历史结果或影响用户已有 Ansys 进程；
- 需要修改许可证、系统服务或扩大 Runner 权限；
- 需要把最小闭环结果声明为生产网格、数值收敛或工程有效；
- 需要提交、推送、创建 PR 或重置工作树，但用户尚未明确授权。

满足最小闭环、物理验收、独立重载、退出和进程审计后，才能描述为“由 Agent 和仓库脚本跑通”；
工程结论仍需对应案例定义的更高等级验证。
