# 钢水充型算例单一正确入口设计

## 目标

将 `examples/steel_filling_001` 收敛为一套不会误用错误初始化路线的可复现流程。使用者应能从 `model-2-symm.scdoc` 开始，按文档完成几何核对、Fluent Meshing 网格生成、Solver 设置迁移、液相清零初始化、分阶段验收和结果保存。

## 单一入口

- 正式求解脚本固定为 `examples/steel_filling_001/run_solver.py`。
- 正式操作手册固定为 `examples/steel_filling_001/full_workflow/README.md`。
- 几何、网格和求解细节分别保存在同目录的 `geometry`、`meshing`、`solver` 文档中。
- `run_corrected_solver.py` 及其“corrected”过渡命名删除，避免同时存在新旧两套入口。

## 数据保留边界

- 保留 `20260712_212118` 中经过核对的几何副本、几何 manifest、最终网格、网格 manifest、Meshing 成功转录和模板 case。
- 删除该目录中液相体积分数恒为 1 的旧 10 步 case/data、旧求解 checkpoint、旧求解审计和旧求解转录。
- 删除两次 patch 参数错误产生的失败运行目录。
- 保留统一 runtime 重复验证结果 `20260713_094213_runtime-validation`，作为经过第 0、2、10 步门禁和重新读取审计的现行基准。
- 删除旧的快速续算试验目录和 Python 缓存；错误原因只在经验文档中保留文字记录。

## 正确求解不变量

1. Replace Mesh 后入口液相体积分数必须为 1。
2. Hybrid Initialization 后只对唯一物理流体单元区 `fluid` patch 液相体积分数为 0。
3. PyFluent 2024 R1 settings API 的 patch 参数为 `domain="liquid"`、`variable="mp"`、`cell_zones=["fluid"]`、`value=0.0`。
4. 第 0 步 `liquid-vof@fluid` 的最小值和最大值必须均为 0。
5. 第 2 步必须出现 `0 < liquid-vof < 1` 的界面单元，且液相总体积大于 0。
6. 第 10 步液相总体积必须大于第 2 步，Flow Time 必须为 `0.01 s`。

## 错误处理

脚本在每一道门禁后写入 checkpoint。入口相分数、初始化场、界面或体积增长任一条件失败时立即停止，不继续生成可被误认为有效的最终结果。运行转录、验收 JSON 和重新读取审计作为最终结论的证据。

## 验证

- 单元测试覆盖 patch 目标、VOF 统计和旧“全液相”失败模式。
- 全仓 `pytest` 和 `ruff` 必须通过。
- Git 状态中不得出现大体积运行产物。
- 不创建 Git 提交。
