# `cases`

## 作用

存放工程算例特有的几何、Meshing 和 PyFluent 工作流。每个子目录独立定义输入角色、
几何/网格策略、物理设置、求解顺序、产物和硬验收条件。

## 结构约定

一个算例通常包含：

- `workflow.py` 或按职责拆分的工作流文件；
- `registration.py`：声明 workflow 名称、mode、输入和参数字段；
- `README.md`：说明求解对象、模块结构和防错边界；
- 对应的 `tests/cases/<case_name>/` 测试。

SpaceClaim 案例脚本放在案例自己的 `geometry/spaceclaim_scripts/`，由通用平台启动器执行；
案例模块不得直接启动进程。

算例可以依赖 `local_ansys`，反向依赖被架构测试禁止。新算例还必须在
`workflow_catalog.py` 中调用自己的注册函数。

## 当前案例索引

| 案例 | 当前路线 | 案例说明 |
| --- | --- | --- |
| `cgns_validation` | 已有 CGNS 导入、mesh check 和写出验收 | [`cgns_validation/README.md`](cgns_validation/README.md) |
| `steel_filling` | 已清洗流体域、Fluent Meshing、瞬态 VOF 和独立重载 | [`steel_filling/README.md`](steel_filling/README.md) |
| `batterie_heat_exchanger` | 只读测量、中心线 Sweep 内流体域、网格、等温求解和五阶段恢复 | [`batterie_heat_exchanger/README.md`](batterie_heat_exchanger/README.md) |
| `car_external_aero` | 几何批准、Fault-tolerant wrap、外部 hexcore、稳态 SST 和独立重载 | [`car_external_aero/README.md`](car_external_aero/README.md) |

每个案例 README 是该案例求解域、边界角色、物理设置、验收和限制的当前入口。通用
`local_ansys` 只提供本机执行能力，不得包含或推断这些案例语义。跨案例选择参考路线时先阅读
[`docs/current-capabilities.md`](../../../docs/current-capabilities.md)。
