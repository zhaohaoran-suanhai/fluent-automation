# steel_filling_001：钢水充型算例

这是该算例的唯一入口。流程从 `model-2-symm.scdoc` 开始，经过 SpaceClaim 几何核对、Fluent Meshing 网格生成、Fluent Solver 瞬态 VOF 求解，并用第 0、2、10 步硬性门禁防止“整个域一开始就是钢水”的错误结果。

## 从这里开始

请按顺序阅读并操作：

1. [`full_workflow/README.md`](full_workflow/README.md)：从软件启动到最终结果的完整逐步手册。
2. [`full_workflow/geometry/geometry_checklist.md`](full_workflow/geometry/geometry_checklist.md)：SpaceClaim 中如何识别流体域和 BOI。
3. [`full_workflow/meshing/meshing_runbook.md`](full_workflow/meshing/meshing_runbook.md)：Fluent Meshing 的 Watertight Geometry 操作。
4. [`full_workflow/solver/physics_setup.md`](full_workflow/solver/physics_setup.md)：Solver 模型、材料、边界、初始化和分阶段验收。

## 正式脚本

- `run_meshing.py`：从已核对的 SCDOC 生成基准网格。
- `run_solver.py`：读取模板设置、Replace Mesh、正确 patch、运行第 0/2/10 步并生成验收证据。
- `inspect_solver_result.py`：重新读取最终 case/data，独立检查模型、入口和 VOF 字段。
- `inspect_meshing_workflow.py`：诊断 Meshing 工作流对象，不是另一套求解入口。

不存在第二套 `corrected` 求解脚本，也不再保留旧 case/data 的直接续算入口。

## 已验证基准

- 几何、网格和模板：`examples/results/steel_filling_001/full_workflow/20260712_212118`。
- 唯一保留且有效的 10 步结果：`examples/results/steel_filling_001/full_workflow/20260713_094213_runtime-validation`。
- 第 0、2、10 步液相总体积：`0`、`1.5879534e-6 m³`、`4.3644259e-6 m³`。
- 最终 Flow Time：`0.01 s`。

运行产物位于被 Git 忽略的 `examples/results` 中，不应提交到仓库。
