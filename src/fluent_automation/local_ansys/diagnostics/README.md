# `local_ansys.diagnostics`

## 作用

提供进入工程算例前的通用诊断与最小闭环，区分环境权限、Fluent 启动连接、文件读取和
求解/网格阶段错误。

## 结构

- `preflight.py`：不启动或按级别执行的静态环境检查。
- `doctor.py`：Solver/Meshing 启动、连接、版本和退出检查。
- `fluent_meshing.py`：已有 `.msh.h5` 的读入、检查、写出闭环。
- `registration.py`：注册 `doctor.solver`、`doctor.meshing` 和
  `fluent_meshing.smoke`。

诊断 workflow 只验证平台能力，不替代工程网格质量或物理正确性验收。
