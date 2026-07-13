# `cases.cgns_validation`

## 作用

对已有 CGNS 网格执行受控 Fluent 导入、`/mesh/check` 和 `/mesh/quality`，并把 transcript
解析为机器可判定的验收结果。

## 结构

- `workflow.py`：校验 `.cgns` 输入、生成固定 journal、启动 Solver、解析 transcript。
- `registration.py`：注册 `cgns_validation.validate`，输入字段仅为 `cgns`。
- `__init__.py`：暴露注册函数。

该模块不提供任意 journal 执行能力；journal 内容由代码固定生成，避免绕过 workflow 白名单。
