# SpaceClaim 本机适配器

本模块只负责把本机 SpaceClaim 安全接入受信 Ansys Runner：读取非敏感本机配置、校验安装
路径、执行仓库内固定脚本、记录启动报告。它不包含换热器、管道或其他工程几何语义。

外部任务不能传入脚本、可执行文件或命令文本；真实运行仍只能从
`scripts/windows/run-ansys-job.ps1` 进入。

## 架构契约

SpaceClaim 任务固定沿以下单向链路执行：

```text
job JSON
  -> scripts/windows/run-ansys-job.ps1
  -> workflow_catalog
  -> local_ansys Runner
  -> 已注册 handler
  -> 仓库内固定 V241 脚本
  -> SpaceClaim 2024 R1
  -> JSON / SCDOC / launch report / process audit
```

扩展新几何能力时复用这条链路，不新建案例启动器、任意脚本入口或许可证
配置分支。平台层负责可执行文件发现、固定脚本调用、超时、证据和进程审计；
案例层负责“要处理哪个实体、哪些面是端口、什么结果符合工程目标”。

## 基础能力门禁

SpaceClaim 接入分为三级 Doctor：

- `doctor.spaceclaim`：只验证进程启动、V241 脚本执行、版本报告、正常退出和进程审计；
- `doctor.spaceclaim.geometry_ops`：验证几何创建、对象选择、圆和圆柱测量、对象间距离、
  命名选择创建与重命名、SCDOC 保存及独立重载。
- `doctor.spaceclaim.preprocess`：在隔离空心管上验证原生 Stitch 问题探测、逐端口 Fill、
  内体积提取、四类边界命名、SCDOC 保存、递归独立重载，以及管壁/管腔/外部的点包含查询。

需要几何清洗或流体域提取的工程案例必须依次通过三个 Doctor。仅能打开 SpaceClaim、仅通过
启动 Doctor，或只通过基础几何操作 Doctor，都不能表述为“SpaceClaim 前处理能力已接入”。

## 当前成熟度和能力边界

2026-07-16 已在本机 SpaceClaim 2024 R1 上通过唯一 Runner 完成一次
`doctor.spaceclaim.preprocess` 9/9 实机闭环，启动返回码为 0，且本次归属进程无残留。
这证明的是：唯一启动链路、V241 固定脚本、高层操作、结构化验收和重载审计能够
构成可用的基础闭环。

当前结论不包括：

- 任意复杂 STEP 的缝隙、重合面、断面或多实体接口已能自动修复；
- `StitchFaces.Fix` 已在可控缺陷夹具上通过验收；
- 复杂装配体的目标管道、真实端口和连续内壁可以通用自动识别；
- Batterie 换热器已完成流体域提取、网格或求解。

若需将“本机单次闭环”提升为长期回归基线，应在全新输出目录中连续执行三次
前处理 Doctor，并比较九项检查、几何量、命名、点包含结果、重载结果和进程审计。

## 扩展新的 SpaceClaim 能力

1. 先用与工程案例无关的最小夹具观察和确认 SpaceClaim 2024 R1/V241 选择与结果语义。
2. 对新契约先写注册、报告和静态安全性测试，再编写固定 IronPython 2.7/V241 脚本。
3. 可跨案例复用的 API 适配和 Doctor 放在本模块；对象识别、几何角色和工程验收放在
   `fluent_automation.cases.<case_name>`。
4. 新 workflow 只在 `workflow_catalog` 注册，job 只接收有限的输入和参数，不接收任意脚本。
5. 真实运行只通过唯一 Runner，每次使用新输出目录，并同时验收几何、拓扑、命名、
   保存重载和归属进程。
6. 只在两个以上已验证 workflow 出现真实重复后，才抽取共享 `scripts/lib`；不为预测的
   通用性提前建立大型框架。

几何 Doctor 使用一个隔离的实心圆柱测试体，不读取任何工程文件。固定验收证据为：

- 一个实体、一个圆柱面、两个平面端面和两条圆边；
- 拓扑几何值与 `MeasureHelper` 均测得直径 22 mm；
- 两端面最短距离为 50 mm；
- `doctor_body` 能重命名为 `doctor_fluid`；
- 保存后的 SCDOC 非空，独立重载后实体和命名组仍存在；
- `acceptance.json` 显示 `checks_passed=8`、`checks_total=8`、`ok=true`；
- `process_audit.json` 的 `remaining_pids` 为空。

任务 JSON 只使用注册工作流，不传入脚本路径：

```json
{
  "schema_version": 1,
  "application": "spaceclaim",
  "mode": "batch",
  "workflow": "doctor.spaceclaim.geometry_ops",
  "inputs": {},
  "output_root": "<REPO_ROOT>/examples/results/trusted_jobs/<UNIQUE_ID>_doctor_spaceclaim_geometry_ops",
  "parameters": {}
}
```

执行入口：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File `
  .\scripts\windows\run-ansys-job.ps1 `
  -Job .\examples\results\jobs\<UNIQUE_ID>_doctor_spaceclaim_geometry_ops.json
```

前处理 Doctor 的 job 仍不接收脚本路径、输入文件或参数：

```json
{
  "schema_version": 1,
  "application": "spaceclaim",
  "mode": "batch",
  "workflow": "doctor.spaceclaim.preprocess",
  "inputs": {},
  "output_root": "<REPO_ROOT>/examples/results/trusted_jobs/<UNIQUE_ID>_doctor_spaceclaim_preprocess",
  "parameters": {}
}
```

成功门禁是 `acceptance.json` 的 9/9 项通过、报告 `errors={}`、OD 22 mm、ID 20 mm、
长度 50 mm、一个正体积抽取结果、四个 `doctor_*` 命名选择、非空 SCDOC、独立重载后
抽取体积一致、管壁/管腔/外部点包含结果分别为 `true/false/false`，以及
`process_audit.json` 的 `remaining_pids=[]`。V241 的稳定选择契约为：

- `Fill.Execute` 每次只接收一个端口圆边；两个端口分别调用；
- `VolumeExtract.Create` 的第一选择是两个封口圆边，第二选择是管道内壁面；
- Fill 和 Volume Extract 使用独立测试体，Fill 生成的面不作为 Volume Extract 输入；
- 重载验收用 `PartExtensions.GetAllBodies` 递归读取子组件，不能只看根层 `MainPart.Bodies`。
