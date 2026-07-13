# 文档目录

本目录保存可以提交到远程仓库的项目文档，内容统一使用中文。

## 目录约定

- `designs/`：设计文档，说明为什么这样拆分、边界是什么、哪些内容不做。
- `plans/`：实施计划，说明当时按什么步骤落地和验证。
- `guides/`：可重复参考的操作指南和防错手册，用于把人工经验沉淀为稳定流程。
- `../scripts/`：跨平台 Python 入口脚本；Windows 专用 PowerShell/CMD 包装放在
  `../scripts/windows/`。

过程性、一次性、只对本机有效的信息不放入文档正文。涉及本机安装路径、输入文件路径时，
优先写成命令行参数、环境变量或仓库相对路径。

脚本只负责参数解析、环境检查和调用。Fluent 启动、许可证环境传播、超时及会话退出等
可复用逻辑必须放在 `src/fluent_automation/local_ansys/`，工程算例逻辑放在
`src/fluent_automation/cases/<case_name>/`，Windows 包装脚本不得维护平行实现。
仓库不使用含义模糊的根目录 `tools/`。

当前指南描述现行模块边界；`plans/` 和既有设计文档中的旧路径仅记录当时仓库状态，
不作为新增代码的目标位置。

## 路径约定

- Fluent 可执行文件通过 `.env` 中的 `FLUENT_EXE` 配置，默认值为 `fluent.exe`。
- SpaceClaim 可执行文件通过 `.env` 中的 `SPACECLAIM_EXE` 配置，默认值为
  `SpaceClaim.exe`；真实机器通常填写安装目录中的绝对路径。
- `steadytest_001` 的 CGNS 输入通过 `cgns_validation.validate` job 的 `inputs.cgns` 指定。
- 算例的大型几何输入放在对应算例的 `input/` 目录中，该目录默认不提交。
- 仿真输出统一写入 [`examples/results/`](../examples/results/README.md)；除目录 README 和
  `.gitkeep` 外，该目录默认不提交。

## 通用操作指南

- `guides/integrating-pyfluent-case.md`：从已有 PyFluent 脚本到案例 workflow、注册、job、Doctor、最小闭环、物理验收和独立重载的完整接入流程；新 AI 会话和开发者开始新算例前必读。
- `guides/fluent-local-launch-runbook.md`：本机 Fluent 唯一推荐启动路线、四级预检、许可证/连接/文件/求解错误分流和证据格式。
- `guides/ansys-trusted-job-runner.md`：固定 PowerShell 入口、本机策略、job JSON、标准产物、钢水复现和新 workflow 开发说明。
- `guides/reusable-fluent-case-workflow.md`：从钢水案例抽象出的通用阶段、运行目录、物理门禁和新案例开发顺序。
- `guides/spaceclaim-geometry-audit.md`：SpaceClaim 三级 Doctor、可扩展前处理基础链路、只读几何审计、证据审阅和首次人工真值门禁。

在开发新的 Fluent 算例前，先阅读 PyFluent 接入指南和对应的启动/Runner 指南；不要为每个算例重新实现 Fluent
启动逻辑。Batterie 换热器旧的外部空气域路线已经删除，后续必须从蛇形管内部流体域
重新建立算例。
