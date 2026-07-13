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
可复用逻辑必须放在 `src/fluent_automation/`，Windows 包装脚本不得维护平行实现。
仓库不使用含义模糊的根目录 `tools/`。

## 路径约定

- Fluent 可执行文件通过 `.env` 中的 `FLUENT_EXE` 配置，默认值为 `fluent.exe`。
- `steadytest_001` 的 CGNS 输入通过 `--cgns` 或 `STEADYTEST_001_CGNS` 指定。
- 算例的大型几何输入放在对应算例的 `input/` 目录中，该目录默认不提交。
- 仿真输出统一写入 `examples/results/`，该目录默认不提交。

## 通用操作指南

- `guides/fluent-local-launch-runbook.md`：本机 Fluent 唯一推荐启动路线、四级预检、许可证/连接/文件/求解错误分流和证据格式。
- `guides/reusable-fluent-case-workflow.md`：从钢水案例抽象出的通用阶段、运行目录、物理门禁和新案例开发顺序。

在开发新的 Fluent 算例前，先阅读这两份通用指南；不要为每个算例重新实现 Fluent
启动逻辑。Batterie 换热器旧的外部空气域路线已经删除，后续必须从蛇形管内部流体域
重新建立算例。
