# steel_filling_001：钢水充型算例

这是该算例的唯一入口。流程从 `model-2-symm.scdoc` 开始，经过 SpaceClaim 几何核对、Fluent Meshing 网格生成、Fluent Solver 瞬态 VOF 求解，并用第 0、2、10 步硬性门禁防止“整个域一开始就是钢水”的错误结果。

可复用实现位于 `fluent_automation.cases.steel_filling`。本机启动、权限探针和进程审计位于
`fluent_automation.local_ansys`，其中不包含任何钢水几何或物理设置。

## 从这里开始

请按顺序阅读并操作：

1. [`full_workflow/README.md`](full_workflow/README.md)：从软件启动到最终结果的完整逐步手册。
2. [`full_workflow/geometry/geometry_checklist.md`](full_workflow/geometry/geometry_checklist.md)：SpaceClaim 中如何识别流体域和 BOI。
3. [`full_workflow/meshing/meshing_runbook.md`](full_workflow/meshing/meshing_runbook.md)：Fluent Meshing 的 Watertight Geometry 操作。
4. [`full_workflow/solver/physics_setup.md`](full_workflow/solver/physics_setup.md)：Solver 模型、材料、边界、初始化和分阶段验收。

## 正式 workflow

- `steel_filling.mesh`：从已核对的 SCDOC 生成体网格。
- `steel_filling.solve`：读取模板、Replace Mesh、正确 patch，并执行第 0/2/10 步验收。
- `steel_filling.reload_audit`：在新会话中重读最终 case/data 并独立审计。

仓库不保留案例 Python 直启脚本、`corrected` 分支或旧 case/data 直接续算入口。真实运行时
创建对应 job JSON，并只调用：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File `
  .\scripts\windows\run-ansys-job.ps1 -Job <job-json>
```

job 格式和标准产物见
[`../../docs/guides/ansys-trusted-job-runner.md`](../../docs/guides/ansys-trusted-job-runner.md)。

## 已验证基准

- 几何、网格和模板：`examples/results/steel_filling_001/full_workflow/20260712_212118`。
- 唯一保留且有效的 10 步结果：`examples/results/steel_filling_001/full_workflow/20260713_094213_runtime-validation`。
- 最新受信 Runner 回归结果：`examples/results/trusted_jobs/20260713_run_root_isolation_steel_filling`。
- 第 0、2、10 步液相总体积：`0`、`1.5879534e-6 m³`、`4.3644259e-6 m³`。
- 最终 Flow Time：`0.01 s`。

运行产物位于被 Git 忽略的 `examples/results` 中，不应提交到仓库。
