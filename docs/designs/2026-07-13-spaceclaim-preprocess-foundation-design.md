# SpaceClaim 高级几何前处理基础能力设计

> 状态：已于 2026-07-13 实现，并在本机 SpaceClaim 2024 R1 上通过唯一 Runner
> 完成一次 8/8 实机闭环。本设计证明可扩展的基础链路，不声称任意复杂 STEP、
> `StitchFaces.Fix` 或 Batterie 流体域提取已经完成。

## 1. 目标

在进入任何换热器或其他工程案例之前，为仓库建立与工程场景无关、可重复验收的 SpaceClaim
2024 R1 高级几何前处理能力。基础层必须证明本机脚本链路能够可靠调用 SpaceClaim 原生高层命令，
而不只是启动程序、遍历低层拓扑对象或完成简单测量。

本设计不读取 Batterie、钢水或其他案例输入，不修改许可配置，不进入 Fluent Meshing 或求解。
所有真实运行仍只从 `scripts/windows/run-ansys-job.ps1` 进入。

## 2. 已知基线

现有 `doctor.spaceclaim.geometry_ops` 已在宿主机完成以下 8 项实测：几何创建、选择、圆测量、
圆柱测量、距离测量、命名与重命名、SCDOC 保存、独立重载。固定圆柱的拓扑值和
`MeasureHelper` 均得到直径 22 mm，两端面距离为 50 mm，任务残留进程为 0。

该结果证明基础脚本 API 已接通，但尚未证明空心体构造、封口、修复探测或内部体积提取。

## 3. 方案比较

### 3.1 原生命令测试体（采用）

由固定 V241 脚本创建尺寸已知的简单空心直管，在隔离文档内调用 SpaceClaim 原生命令并保存
逐项结果。测试体小、可重复、不依赖外部 CAD，也不会把工程语义带入平台层。

风险是 `Fill` 和 `VolumeExtract` 的选择语义必须与 SpaceClaim 2024 R1 完全一致。为避免猜测，
正式脚本之前先使用同版本 SpaceClaim 脚本录制器取得标准命令序列，再将录制结果收敛为固定脚本。

### 3.2 提交二进制 SCDOC 测试夹具（不采用）

预制空心管 SCDOC 可以减少构造步骤，但二进制文件难以审查、容易与版本绑定，也不能证明脚本
具备构造能力。

### 3.3 直接使用真实工程 STEP 验证（禁止）

工程文件能覆盖更多复杂拓扑，但失败时无法区分基础接口错误与 CAD 质量问题，并会重新造成平台
代码和案例代码耦合。

## 4. 分层工作流

新增固定 workflow：

```text
doctor.spaceclaim.preprocess
```

契约为：

- `application=spaceclaim`；
- `mode=batch`；
- `inputs={}`；
- `parameters={}`；
- 不接受脚本路径、可执行文件、命令文本、环境变量或工作目录；
- 只执行仓库内固定的 V241 脚本；
- 输出目录必须是 Runner 新建的唯一目录。

它位于 `fluent_automation.local_ansys.spaceclaim`，不得导入 `fluent_automation.cases`。

## 5. 测试体与操作顺序

### 5.1 空心直管

固定脚本创建长度 50 mm、外径 22 mm、内径 20 mm 的直管：

1. 用已经实测厘清参数语义的 `CylinderBody.Create(..., ExtrudeType.Add)` 创建外圆柱；
2. 用同轴 `CylinderBody.Create(..., ExtrudeType.Cut)` 切除内圆柱；
3. 由 SpaceClaim 拓扑与 `MeasureHelper` 双重验证尺寸；
4. 验证恰好一个实体、两个圆柱面、两个环形端面和四条圆边；
5. 失败时停止后续变更型操作，但仍写出本阶段证据。

尺寸值只属于通用测试夹具，不代表任何工程案例的尺寸。

### 5.2 高层命令探针

在空心直管通过后按以下顺序验证：

1. `StitchFaces.FindProblemAreas`：验证命令可构造并返回结构化问题列表；无缺陷测试体允许返回 0，
   不把“人为制造修复缺陷”耦合进本轮；
2. `Fill.Execute`：使用脚本录制器确认的选择对象封闭两个端口，并记录创建对象；
3. `VolumeExtract.Create`：使用脚本录制器确认的主选择、次选择和种子设置提取管内体积；
4. 验证 `VolumeExtractResult.CreatedVolumes` 恰好包含一个正体积实体；
5. 将提取体命名为 `doctor_fluid`，边界命名只使用 `doctor_inlet`、`doctor_outlet` 和
   `doctor_wall`；
6. 保存 SCDOC，并在新文档中独立重载。

如果录制结果表明 `VolumeExtract` 自己完成临时封口，则 `Fill.Execute` 仍在独立夹具步骤中验证，
不能为了凑命令顺序改变 Volume Extract 的正确选择语义。

## 6. 验收门禁

结构化报告必须逐项包含布尔结果、原始返回数量、测量值和异常，不允许一个异常吞掉后续报告。
至少包含以下检查：

```text
create_hollow_tube
measure_hollow_tube
stitch_problem_probe
fill_caps
volume_extract
name_boundaries
save_snapshot
reload_snapshot
```

通过条件：

- 八项检查全部为 `true`；
- 外径 22 mm、内径 20 mm、长度 50 mm，允许绝对误差不超过 `1e-7 mm`；
- 提取流体体数量恰好为 1，体积大于 0；
- 提取体不与原管壁实体混淆；
- 保存的 SCDOC 非空；
- 独立重载后体数量、体积和四个命名保持一致；
- `acceptance.json` 为 `ok=true`；
- `process_audit.json` 的 `remaining_pids` 为空；
- 不修改任何用户已有 Ansys 进程或许可配置。

只有该 workflow 通过，工程案例才允许使用 `Fill`、`StitchFaces` 或 `VolumeExtract`。其中
`StitchFaces.Fix` 的实际修复能力不在本轮通过范围；未来若案例确实需要修复，必须先增加一个
可控缺陷夹具并建立独立修复门禁。

## 7. 错误处理与证据

- 每项能力独立捕获异常并写入 `errors.<check_name>`；
- 报告始终使用 ASCII 安全 JSON；
- 脚本兼容 SpaceClaim 2024 R1 的 IronPython 2.7，不允许 Python 3 专用语法；
- 每次实机重试使用新的 job 和结果目录，失败证据不覆盖；
- Runner 的返回码、脚本报告、SCDOC、接受报告和进程审计共同构成结论；
- 仅凭 SpaceClaim 进程返回 0 不判定成功。

## 8. 测试策略

1. Python 单元测试验证 workflow 注册、输入契约、固定脚本路径和严格接受门禁；
2. 静态契约测试禁止案例名称、外部脚本、系统命令、许可变量和 Python 3 专用语法；
3. 先观察新增测试因 workflow 或检查缺失而失败，再写最小实现；
4. 通过唯一 Runner 执行真实 SpaceClaim；
5. 独立读取产物验证八项检查、几何数值、SCDOC 和进程审计；
6. 最后运行全库 pytest、Ruff 和 `git diff --check`。

## 9. 文档与仓库边界

完成后更新：

- `src/fluent_automation/local_ansys/spaceclaim/README.md`：三级 Doctor 的语义和使用顺序；
- `docs/guides/spaceclaim-geometry-audit.md`：工程案例必须先通过高级前处理门禁；
- 根 `README.md`：登记新 workflow；
- `examples/results/README.md`：说明 Doctor 结果的保留价值。

本阶段不修改 `fluent_automation.cases.batterie_heat_exchanger` 的算法，也不运行该案例。
