# `local_ansys`

## 作用

为本机 Ansys 提供与工程场景无关的统一接入层：读取配置、检查运行目录、启动和关闭
PyFluent、执行受控 SpaceClaim 批处理、校验 job、执行 Runner、审计本次任务创建的进程并
写出结构化报告。

## 结构

- `config.py`：`.env` 和 Fluent 版本、路径、维度、核数配置。
- `launcher.py`：唯一允许调用 `pyfluent.launch_fluent()` 和关闭会话的位置。
- `job_schema.py`、`policy.py`：受信 job 和本机执行策略校验。
- `registry.py`：`WorkflowSpec`、上下文和结果协议。
- `runner.py`：权限探针、workflow 分派、产物门禁和进程审计。
- `environment.py`、`processes.py`：运行目录与进程归属检查。
- `errors.py`、`reports.py`：稳定的错误阶段和 JSON 报告模型。
- `diagnostics/`：Solver、Meshing 和环境诊断。
- `spaceclaim/`：SpaceClaim 配置、固定命令行适配器、Doctor 和通用启动报告；不含案例几何。

## 边界

该模块不得包含具体算例的几何名称、边界条件、材料、网格尺寸或物理验收。工程逻辑放入
`fluent_automation.cases`。外部程序不要直接调用 launcher；真实任务只通过固定 PowerShell
入口提交注册 workflow。

SpaceClaim 通用能力按“可控夹具 → 固定 V241 脚本 → 严格验收 → 独立重载”扩展。
案例所需的几何识别、对象选择和物理语义不得因为使用 SpaceClaim 而上移到本模块。
