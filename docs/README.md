# 文档知识库

本目录把“当前规范”和“历史追溯”分开。新 Agent 会话应使用最小阅读集建立上下文，不要递归
加载所有历史设计和实施计划。

## 1. 新会话入口

按顺序阅读：

1. [`../AGENTS.md`](../AGENTS.md)：唯一执行路线、安全边界和强制规则；
2. [`current-capabilities.md`](current-capabilities.md)：当前真实验证的能力、三类闭环和限制；
3. [`guides/agent-onboarding.md`](guides/agent-onboarding.md)：任务分类、参考路线和执行顺序；
4. 对应的 [`../src/fluent_automation/cases/`](../src/fluent_automation/cases/README.md) 案例 README。

## 2. 现行操作指南

- [`guides/integrating-pyfluent-case.md`](guides/integrating-pyfluent-case.md)：案例 package、注册、
  测试、job、物理验收和独立重载；
- [`guides/ansys-trusted-job-runner.md`](guides/ansys-trusted-job-runner.md)：唯一 Runner、本机策略、
  job 协议、标准产物和错误分类；
- [`guides/fluent-local-launch-runbook.md`](guides/fluent-local-launch-runbook.md)：Fluent 启动门禁、
  许可证/连接/文件/求解故障分流；
- [`guides/reusable-fluent-case-workflow.md`](guides/reusable-fluent-case-workflow.md)：通用阶段、运行
  目录、门禁和新案例开发顺序；
- [`guides/spaceclaim-geometry-audit.md`](guides/spaceclaim-geometry-audit.md)：SpaceClaim Doctor、
  几何审计、批准和前处理扩展规则。

需要查看本机运行证据的目录协议时，阅读
[`../examples/results/README.md`](../examples/results/README.md)。

## 3. 案例文档

- [`steel_filling`](../src/fluent_automation/cases/steel_filling/README.md)：已清洗流体域、Meshing、
  瞬态 VOF 和 0/2/10 步门禁；
- [`batterie_heat_exchanger`](../src/fluent_automation/cases/batterie_heat_exchanger/README.md)：只读
  几何测量、中心线重建内流道、Meshing、等温求解和五阶段恢复；
- [`car_external_aero`](../src/fluent_automation/cases/car_external_aero/README.md)：汽车几何审批、
  Fault-tolerant wrap、外部流体域、稳态 SST 和独立重载；
- [`cgns_validation`](../src/fluent_automation/cases/cgns_validation/README.md)：CGNS 导入和网格验证。

案例 README 是该案例几何和物理语义的当前入口；通用 `local_ansys` 不保存这些语义。

## 4. 历史归档

[`archive/`](archive/README.md) 保存开发过程中产生的历史设计和实施计划：

- `archive/designs/`：历史设计和路线决策；
- `archive/plans/`：历史实施步骤和检查清单。

归档默认不读。其旧路径、阶段状态、未完成项和已放弃路线不作为新增代码的目标位置，也不能
覆盖 `AGENTS.md`、当前能力矩阵、现行指南、案例 README 或代码注册事实。

## 5. 路径与内容约定

- 本机 Fluent/SpaceClaim 路径写入根目录 `.env`，不提交本机绝对路径；
- 本机 Runner 策略是 `config/ansys-runner.local.json`；
- 大型几何输入和运行结果默认不提交；
- 真实输出统一写入 `examples/results/` 下新的 append-only 目录；
- 通用启动、权限和进程能力位于 `src/fluent_automation/local_ansys/`；
- 工程几何、网格和物理语义位于 `src/fluent_automation/cases/<case_name>/`；
- Windows 真实任务只使用 `scripts/windows/run-ansys-job.ps1`。
