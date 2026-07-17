# Batterie 换热器内流道几何自动化设计

## 1. 背景与正确求解对象

本算例的源输入是一套由 Autodesk Inventor 导出的复杂 STEP 装配/零件表示。外观包含大量翅片、
金属管和支撑结构，但第一阶段的 CFD 求解对象不是换热器外部空气，也不需要创建外部 enclosure。

正确的目标域是蛇形管道内部的连续体积：

- 整根盘管的两个真实外部管口分别作为 `inlet` 和 `outlet`；
- 管道内表面作为 `wall`；
- 整根管内连续体积对应一个 `fluid` 单元区域；
- 翅片、铜管实体、支撑结构和外部空气均不进入第一阶段流体网格。

第一次真实 STEP 审计识别出 12 个圆形平面候选面，但人工结合装配视图确认：轴向各层由端部
弯管连接成一根连续蛇形盘管。候选面数量不能解释为外部端口数量，轴向层也不能作为独立流路
提取。后续脚本必须用 SpaceClaim 测量和拓扑连通性区分段间接口与两个真实外部端口。

仓库已经有一条经真实 Fluent Solver 和 Fluent Meshing 验证的受信 Runner 路线。本设计在这条
路线内增加 SpaceClaim 能力，不建立第二个启动器，也不让换热器案例承担本机 Ansys 配置、许可、
进程管理或启动职责。

## 2. 当前输入的已知事实

源文件以只读方式位于本机允许的输入根目录中。设计和文档统一使用占位路径：

```text
<INPUT_ROOT>/batterie-chaude-froide-circulaire-1 1 STP/Batterie circ Ø400 200ht.stp
```

在不导入 SpaceClaim 的前提下，对 STEP 文本结构的初步审计得到：

- 文件约 29.7 MB；
- STEP AP214；
- 长度单位为毫米；
- 由 Autodesk Inventor 2012 导出；
- 包含 `BREP_WITH_VOIDS`、大量 `CLOSED_SHELL`、平面、圆柱面和环面；
- 几何拓扑复杂，不能仅凭外观、对象顺序或“最大体积”自动认定流体域。

这些数字只用于评估复杂度，不作为最终几何验收结论。最终结论必须来自 SpaceClaim 2024 R1
导入后的结构化审计和可视化证据。

## 3. 目标

### 3.1 第一阶段目标

第一阶段聚焦 SpaceClaim 和几何处理能力，完成：

1. 通过唯一 Runner 启动 SpaceClaim 脚本；
2. 在结果目录中复制源 STEP，绝不覆盖源文件；
3. 生成可重复的几何清单、候选开口报告和多视角图片；
4. 由人确认整根盘管、两个真实外部端口和连通关系；
5. 将确认结果固化为案例内的确定性几何契约；
6. 按选定范围提取连续、封闭且可命名的管内流体体；
7. 为后续 Fluent Meshing 输出受控几何副本。

### 3.2 第二阶段目标

几何验收通过后再实现：

1. Fluent Meshing 中的表面网格和体网格；
2. 为整根连续盘管建立一个入口、一个出口、一个壁面族和一个流体域；
3. 质量合适且可写出、可重载的体网格；
4. 纯单相管内流最小求解闭环。

### 3.3 第三阶段目标

管内流闭环稳定后，再增加能量方程和给定管壁温度或热流。第一版不做共轭传热，不把翅片和
固体域重新引入模型。

## 4. 非目标

本设计不包括：

- 创建换热器外部空气 enclosure；
- 第一阶段直接求解外流、自然对流、辐射或共轭传热；
- 未经审计就按 body 序号、面序号或体积大小选择流体域；
- 修改源 STEP、源 SCDOC 或用户的 Workbench 工程；
- 修改许可文件、许可服务、Licensing Settings 或当前许可来源；
- 允许 job JSON 传入任意 SpaceClaim Python 文件、exe 或命令行参数；
- 为 SpaceClaim 新建 PowerShell、CMD 或通用脚本执行入口；
- 在首次几何审计前承诺某一种具体的体积提取算法必然成功。

## 5. 方案比较与决策

### 5.1 方案一：从第一步开始全自动猜测

脚本直接导入 STEP，按几何尺寸、体积或对象顺序选择候选管道并提取体积。执行速度快，但复杂
装配中一旦选错对象，后续网格即使生成也会求解错误的物理域。

### 5.2 方案二：真值优先的混合流程

先执行只读审计，输出结构化报告和多视角图片；只进行一次人工真值确认；再把选择规则固化为
案例代码和几何契约。后续同一源文件可以完全自动重放。

### 5.3 方案三：跳过 SpaceClaim，直接在 Fluent Meshing 中修复

Fluent Meshing 可以处理部分 CAD 问题，但本算例首先需要从复杂实体中识别并提取管内体积。
若流体域真值尚未确定，直接网格化会把几何方向错误延后到更昂贵的阶段。

本算例采用方案二。人工确认是首次建模的真值门禁，不是长期手工路线；确认后的生产流程仍是
注册 workflow 和确定性脚本。

## 6. 总体架构

继续使用现有 Python 包，不在 `src` 下建立第二个顶层包：

```text
src/fluent_automation/
├─ local_ansys/
│  └─ spaceclaim/
│     ├─ __init__.py
│     ├─ config.py
│     ├─ launcher.py
│     ├─ reports.py
│     └─ diagnostics.py
│
├─ cases/
│  └─ batterie_heat_exchanger/
│     ├─ __init__.py
│     ├─ README.md
│     ├─ registration.py
│     ├─ geometry/
│     │  ├─ __init__.py
│     │  ├─ audit.py
│     │  ├─ contract.py
│     │  ├─ extract.py
│     │  └─ spaceclaim_scripts/
│     │     ├─ audit_geometry.py
│     │     └─ extract_internal_volume.py
│     ├─ meshing.py
│     └─ solver.py
│
└─ workflow_catalog.py
```

目录可按实施中的实际代码量适当合并，但依赖边界不变。

## 7. 模块职责与依赖边界

### 7.1 `local_ansys.spaceclaim`

这是与工程场景无关的平台适配器，只负责：

- 从显式配置定位 `SpaceClaim.exe`；
- 验证可执行文件位于策略允许的 Ansys 安装根目录；
- 构造受控的 SpaceClaim 命令行；
- 启动、等待、捕获退出码和脚本输出；
- 接入现有启动前后进程快照、归属判断和残留审计；
- 将启动失败、脚本失败和产物失败映射到统一错误阶段；
- 提供不含工程语义的 `doctor.spaceclaim`。

该模块不知道什么是蛇形管、入口、出口、翅片或流体域，也不得导入 `cases`。

### 7.2 `cases.batterie_heat_exchanger`

案例模块负责：

- 源文件扩展名、指纹和单位要求；
- 管道与外部结构的区分规则；
- 候选圆形开口的几何特征；
- 内流道提取算法；
- `inlet`、`outlet`、`wall` 和 `fluid` 语义；
- 几何、网格和求解的物理验收；
- 注册本案例 workflow。

案例脚本不得直接启动 `SpaceClaim.exe`、Fluent 或任意子进程。

### 7.3 `workflow_catalog`

这是平台能力与案例能力的唯一组合点。它注册 SpaceClaim doctor 和换热器案例 workflow，其他
模块不得同时反向耦合平台与案例。

## 8. SpaceClaim 命令行与安全接口

Ansys 官方文档确认 SpaceClaim 支持以下命令行选项：

```text
/RunScript=<absolute-script-path>
/ScriptArgs=<controlled-arguments>
/ScriptOutput=<absolute-output-path>
/Headless=True
/ExitAfterScript=True
```

参考：

- [SpaceClaim 脚本说明（2024 R2）](https://ansyshelp.ansys.com/public/Views/Secured/corp/v242/en/spaceclaim/Discovery/user_manual/scripting.html)
- [从命令行运行 SpaceClaim](https://ansyshelp.ansys.com/public/Views/Secured/corp/v251/en/spaceclaim/Discovery/user_manual/spaceclaim_command_line_options.html)

实际启动仍只能经过：

```text
scripts/windows/run-ansys-job.ps1 -Job <job-json>
```

job 只选择已注册 workflow。调用者不能提供任意 `RunScript`、`ScriptArgs`、可执行文件、环境变量
或命令文本。注册 handler 在仓库内部将 workflow 绑定到固定脚本，并只把验证后的输入副本路径、
运行目录和有限枚举参数交给脚本。

## 9. Job Schema 扩展

现有七字段协议不变，`schema_version` 仍为 `1`：

```json
{
  "schema_version": 1,
  "application": "spaceclaim",
  "mode": "batch",
  "workflow": "batterie_heat_exchanger.geometry_audit",
  "inputs": {
    "source_geometry": "<INPUT_ROOT>/.../Batterie circ Ø400 200ht.stp"
  },
  "output_root": "<REPO_ROOT>/examples/results/batterie_heat_exchanger/<run-id>",
  "parameters": {}
}
```

Schema 从硬编码 `application == fluent` 改为显式兼容矩阵：

| application | 允许 mode |
|---|---|
| `fluent` | `solver`, `meshing` |
| `spaceclaim` | `batch` |

具体 workflow 仍必须同时匹配 `application` 和 `mode`。该扩展不增加任意执行能力，也不改变现有
Fluent job 的字段或含义。

## 10. 第一批注册 workflow

### 10.1 `doctor.spaceclaim`

作用是验证平台链路，不读取工程几何。固定脚本只写出：

- SpaceClaim/API 版本；
- 脚本开始、结束时间；
- 运行模式；
- 一个无工程语义的 smoke 标记；
- 脚本输出和退出码。

成功要求脚本完成、产物存在、SpaceClaim 正常退出、本次归属残留 PID 为零，且启动前已有的用户
Ansys 进程保持不变。

### 10.2 `batterie_heat_exchanger.geometry_audit`

作用是只读导入输入副本并生成真值证据，不进行体积提取。输出至少包括：

```text
input/source-copy.stp
artifacts/audit.scdoc
artifacts/geometry_manifest.json
artifacts/candidate_openings.json
artifacts/views/trimetric.png
artifacts/views/front.png
artifacts/views/right.png
artifacts/views/top.png
logs/spaceclaim-script.log
acceptance.json
process_audit.json
```

本机 V241 API 已确认 `Window.ZoomExtents()` 和 `Window.Export(..., Png, ...)` 可用于受控视图导出。
如果 Headless 模式下某一视图 API 不可用，workflow 必须明确报告能力缺失，不能用空白图片冒充成功。

### 10.3 `batterie_heat_exchanger.extract_internal_volume`

只有审计结果已经人工确认且几何契约进入案例代码后才注册为可运行 workflow。它负责在输入副本
上提取管内体积、命名边界并保存受控输出。

首次实现前不预设一定使用“已有 void”“Volume Extract”或“封口后 Fill”中的哪一种。审计后按
以下优先级选择最少改动路线：

1. 若 STEP 已包含可验证的连续内腔实体，直接隔离并验证；
2. 若整根盘管完整且仅一对真实外部端口开放，使用已确认端口对和内部种子提取体积；
3. 只有明确发现小间隙或破面时，才增加最小几何修复；
4. 任一步出现多体、零体或候选歧义即失败，不自动扩大修复范围。

## 11. 几何审计数据

`geometry_manifest.json` 至少记录：

- 源文件 SHA-256、大小和修改时间；
- SpaceClaim 与 Script API 版本；
- 导入单位和统一到毫米后的包围盒；
- 组件、body、solid、surface body、face、edge 数量；
- 每个实体的类型、体积、表面积、包围盒和层级路径；
- 连通组件数量；
- 平面、圆柱面、环面等面类型统计；
- 导入警告、修复提示和失败信息。

`candidate_openings.json` 对每个候选平面圆形面记录：

- 稳定的案例内候选标识；
- 面积、等效直径、圆心、法向和包围盒；
- 所属 body/组件；
- 与其他候选的直径差、空间距离和方向关系；
- 为什么被列为候选，而不是直接被认定为入口或出口。

不得把 SpaceClaim 临时面序号单独作为长期选择依据。

## 12. 人工真值门禁与几何契约

首次审计后，人需要同时确认：

1. 可视化中选中的对象确实是蛇形管道，而不是翅片、支撑或外部空间；
2. 轴向各层和端部弯管确实组成一根连续盘管；
3. 两个真实端面之外没有未封闭支路、断裂或第三个外部开口；
4. 源单位、整体尺寸和流向假设合理。

确认结果固化在案例模块的几何契约中。契约包含源文件指纹、允许的尺寸容差、候选几何特征、
连通性预期和命名规则。后续源文件指纹或关键拓扑改变时，提取 workflow 必须退回审计门禁，不能
沿用旧选择。

入口和出口的命名可根据几何位置或预期流向确定，但两者互换不影响“提取正确内流道”的第一阶段
验收。进入求解前必须在案例 README 中明确最终流向。

## 13. 提取产物与验收

提取成功至少生成：

```text
artifacts/internal-fluid.scdoc
artifacts/internal-fluid.<validated-neutral-format>
artifacts/extraction_manifest.json
artifacts/views/fluid-trimetric.png
artifacts/views/inlet.png
artifacts/views/outlet.png
acceptance.json
```

中性格式由本机 2024 R1 smoke test 后选定，不在设计阶段凭经验硬编码。可选范围仅限 SpaceClaim
和 Fluent Meshing 均稳定支持、且能保留或可靠重建边界命名的格式。

几何硬验收为：

- 恰好一个连续三维流体实体；
- 体积为正，包围盒和单位与审计契约一致；
- 恰好两个已确认的开口面；
- 除两个开口外，其余外表面全部属于管内 `wall`；
- `inlet`、`outlet`、`wall` 和 `fluid` 命名不重叠且覆盖完整；
- 不包含翅片实体、铜管材料体、支撑结构或外部空气体；
- 保存后重新打开，body 数、体积、命名和开口仍满足契约；
- 源文件哈希在任务前后完全一致；
- 本次归属 SpaceClaim 进程全部退出，用户已有进程不受影响。

程序退出码为零但任一硬验收失败时，任务仍判定失败。

## 14. Fluent Meshing 阶段边界

只有几何提取验收通过后才开发 `batterie_heat_exchanger.mesh`。该 workflow 复用现有 Fluent
Meshing 启动器、Runner、报告和进程审计，不复制平台代码。

初始网格策略为：

- 只导入单一流体体；
- 先生成可检查的表面网格，再生成体网格；
- 根据管径设置全局尺寸和曲率/邻近控制；
- 在弯头处通过曲率解析保证截面不塌缩；
- 第一版可不加边界层；若纯管流质量和压降需要，再增加受控棱柱层；
- 输出网格前检查最小正交质量、最大 skewness、负体积、区域数量和边界覆盖。

网格尺寸的具体数值必须从审计得到的实际管径推导，不在几何未知时预设。

## 15. 求解阶段边界

`batterie_heat_exchanger.solve` 的第一版只做单相管内流：

- 一个流体材料；
- 一个速度或质量流量入口；
- 一个压力出口；
- 无滑移壁面；
- 先稳态、等温、无能量方程；
- 以质量守恒、残差、压降和速度场合理性作为验收。

能量方程属于下一独立增量。届时可在同一 `wall` 上选择给定温度或给定热流，但不能同时指定。
共轭传热需要重新引入固体域和界面，超出当前路线。

## 16. 结果目录

所有真实产物继续位于：

```text
examples/results/batterie_heat_exchanger/<workflow>/<run-id>/
```

job JSON 继续位于：

```text
examples/results/jobs/
```

运行目录 append-only，不覆盖、复用或自动清理既有证据。源 STEP 只读；脚本只操作运行目录中的
输入副本。

## 17. 错误处理

沿用现有统一错误阶段，并为 SpaceClaim 明确映射：

- 找不到或不允许的 `SpaceClaim.exe`：`process_start`；
- Ansys 运行目录写探针失败：`execution_environment_blocked`；
- 输入导入失败：`file_read`；
- 脚本异常、拓扑歧义或提取失败：`mesh_or_geometry`；
- 输出缺失、图片空白、命名不完整或重载不一致：`artifact_validation`；
- 本次归属进程无法退出：`process_cleanup`。

没有明确证据时，不把几何脚本失败归因于许可证，也不通过修改许可配置尝试修复。

## 18. 测试策略

### 18.1 单元测试

- application/mode 兼容矩阵；
- Fluent 旧 job 完全兼容；
- SpaceClaim workflow 注册和字段拒绝；
- 可执行文件定位和安装根目录策略；
- 命令行参数转义，特别是空格和非 ASCII 路径；
- 任意脚本、任意参数和任意 exe 注入拒绝；
- 审计清单解析、候选开口几何比较和契约容差；
- 源文件哈希保护；
- reload 验收和失败分类。

### 18.2 架构测试

- `local_ansys.spaceclaim` 不导入任何案例；
- 案例不得调用 `subprocess`、`os.system` 或 `Start-Process`；
- 只有平台 SpaceClaim launcher 可以启动 `SpaceClaim.exe`；
- PowerShell 受信入口仍只有一个；
- job 不能指定任意 Python 脚本；
- SpaceClaim 脚本不包含许可修改逻辑。

### 18.3 本机集成测试顺序

1. `doctor.spaceclaim`；
2. 小型无工程语义几何的导入、保存、PNG 导出和重载 smoke；
3. 换热器 `geometry_audit`；
4. 人工真值确认；
5. `extract_internal_volume`；
6. 提取几何的独立重载；
7. Fluent Meshing CAD 导入 smoke；
8. 正式表面/体网格；
9. 纯管内流最小求解。

不得跳过第 3 至第 6 步直接生成正式网格。

## 19. 分阶段完成标准

### 平台里程碑

- 固定 Runner 能运行 `doctor.spaceclaim`；
- 未新增第二启动路线；
- 进程和结果审计完整；
- 不改变许可配置。

### 几何审计里程碑

- 源文件只读保护通过；
- 清单、候选开口和多视图证据完整；
- 人工确认记录明确；
- 不能确认时诚实停止，不自动猜测。

### 几何提取里程碑

- 单一连续管内流体体通过硬验收；
- 两开口和壁面命名完整；
- 保存、重载一致；
- 可被 Fluent Meshing 稳定读取。

### 网格里程碑

- 一个 fluid cell zone；
- inlet/outlet/wall 完整；
- 无负体积；
- 质量指标和尺度记录完整；
- 网格写出、重载成功。

## 20. 实施顺序

1. 扩展 Job Schema 和策略以支持 `spaceclaim/batch`；
2. 建立 `local_ansys.spaceclaim` 配置、启动器和 doctor；
3. 完成单元、架构和本机 doctor 验证；
4. 建立换热器案例包、README 和 `geometry_audit`；
5. 运行真实审计并审阅证据；
6. 固化几何契约和提取算法；
7. 提取并独立重载内流体域；
8. 再设计并实现 Fluent Meshing workflow；
9. 网格通过后实现等温单相管流；
10. 最后单独增加给定壁温或热流。

每个阶段都应在前一阶段硬验收通过后开始。实现和验证期间不自动提交；只有用户明确授权后才
提交指定范围。
