# `cases`

## 作用

存放工程算例特有的 PyFluent 工作流。每个子目录独立定义输入角色、几何/网格策略、物理
设置、求解顺序、产物和硬验收条件。

## 结构约定

一个算例通常包含：

- `workflow.py` 或按职责拆分的工作流文件；
- `registration.py`：声明 workflow 名称、mode、输入和参数字段；
- `README.md`：说明求解对象、模块结构和防错边界；
- 对应的 `tests/cases/<case_name>/` 测试。

算例可以依赖 `local_ansys`，反向依赖被架构测试禁止。新算例还必须在
`workflow_catalog.py` 中调用自己的注册函数。
