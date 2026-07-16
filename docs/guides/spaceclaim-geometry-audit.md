# SpaceClaim 几何审计操作指南

## 1. 适用范围

本指南说明如何通过仓库唯一 Ansys Runner 使用 SpaceClaim 2024 R1，并对 Batterie 换热器
STEP 做第一次只读几何审计。

这个案例的正确求解对象是蛇形管道内部体积，管道内表面后续作为壁面。禁止恢复“创建换热器
外部空气 enclosure 并给外壳设置入口出口”的错误路线。端口数量和流路数量必须来自几何审计，
不能预设为两个。

当前 workflow 只生成证据，不提取流体域、不划网格、不设置物理模型。机械审计成功后的预期
状态是：

```text
truth_status=pending_review
ready_for_extraction=false
```

这表示需要人工确认，不表示任务失败，也不允许跳过确认直接开发提取脚本。

## 2. 模块边界

通用 SpaceClaim 能力位于：

```text
src/fluent_automation/local_ansys/spaceclaim/
```

它负责本机配置、受信脚本路径、固定命令行、启动报告和 Doctor，不知道什么是换热器或管道。

Batterie 几何语义位于：

```text
src/fluent_automation/cases/batterie_heat_exchanger/geometry/
```

案例负责源文件保护、几何清单、候选圆面和人工真值门禁。案例不能自行启动进程。

## 3. 本机配置

在被 Git 忽略的仓库根目录 `.env` 设置：

```dotenv
SPACECLAIM_EXE=<ANSYS_INSTALL_ROOT>/v241/scdm/SpaceClaim.exe
SPACECLAIM_SCRIPT_API=V241
SPACECLAIM_TIMEOUT_SECONDS=600
```

只填写实际安装路径，不要把占位符原样复制到 `.env`。这些字段不选择或修改许可证来源。
不要修改 `ansyslmd.ini`、Windows 许可证服务或 Licensing Settings。

`config/ansys-runner.local.json` 还必须满足：

- `ansys_install_roots` 覆盖 `SpaceClaim.exe` 所在的 Ansys 安装根；
- `input_roots` 覆盖源 STEP 所在目录；
- `output_root` 指向本仓库 `examples/results`；
- 最大并发为 1；
- 不包含许可证正文、账号或令牌。

## 4. 先运行三级 SpaceClaim Doctor

`doctor.spaceclaim` 只证明启动链路可用。任何依赖几何创建、测量、命名或保存重载的案例，
还必须通过 `doctor.spaceclaim.geometry_ops`。任何依赖几何清洗、端口封闭或内部流体域提取的案例，
还必须继续通过 `doctor.spaceclaim.preprocess`；否则不得进入工程前处理脚本。

### 4.1 启动 Doctor

在 `examples/results/jobs/` 新建具有唯一名称的 job：

```json
{
  "schema_version": 1,
  "application": "spaceclaim",
  "mode": "batch",
  "workflow": "doctor.spaceclaim",
  "inputs": {},
  "output_root": "<REPO_ROOT>/examples/results/trusted_jobs/<UNIQUE_ID>_doctor_spaceclaim",
  "parameters": {}
}
```

将 `<REPO_ROOT>` 和 `<UNIQUE_ID>` 替换为本机值。`output_root` 必须尚不存在。

真实运行只能执行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File `
  .\scripts\windows\run-ansys-job.ps1 `
  -Job .\examples\results\jobs\<UNIQUE_ID>_doctor_spaceclaim.json
```

成功后检查：

- `acceptance.json` 的 `ok` 为 `true`；
- API 为 `V241`；
- `artifacts/spaceclaim-doctor.json` 存在；
- `logs/spaceclaim-script.log` 存在；
- `evidence/spaceclaim-launch-report.json` 的返回码为 0；
- `process_audit.json` 中 `remaining_pids` 为空；
- 运行前已有的用户 Ansys 进程没有被关闭。

若失败，保留结果目录并读取错误阶段。不要通过切换许可源或创建第二个启动脚本重试。

### 4.2 几何操作 Doctor

创建第二个具有唯一名称的 job：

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

仍通过唯一 Runner 执行。必须同时满足：

- `acceptance.json` 为 `ok=true`、`checks_passed=8`、`checks_total=8`；
- `artifacts/spaceclaim-geometry-ops-doctor.json` 的 `errors` 为空；
- 圆边和圆柱面测量值均为 22 mm，端面距离为 50 mm；
- 所有八项 `checks` 都是 `true`；
- `artifacts/spaceclaim-geometry-ops-doctor.scdoc` 非空；
- `process_audit.json` 中没有任务残留进程。

该测试体完全由 Doctor 创建，与 Batterie 或任何其他案例无关。失败时先修复
`local_ansys/spaceclaim` 基础层，不得在案例脚本中增加绕过逻辑。

### 4.3 前处理 Doctor

创建第三个唯一 job：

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

仍只通过 `scripts/windows/run-ansys-job.ps1` 执行。该 Doctor 使用 50 mm 长、外径 22 mm、
内径 20 mm 的隔离空心管，不读取工程 STEP。必须同时满足：

- `acceptance.json` 为 `ok=true`、`checks_passed=9`、`checks_total=9`；
- 九项检查 `create_hollow_tube`、`measure_hollow_tube`、`stitch_problem_probe`、
  `fill_caps`、`volume_extract`、`name_boundaries`、`save_snapshot`、`reload_snapshot`、
  `point_containment` 全为真；
- 报告 `errors={}`，Stitch 问题数为 0，Fill 创建 2 个单面封口体，Volume Extract 创建
  1 个正体积流体体；
- `doctor_fluid`、`doctor_inlet`、`doctor_outlet`、`doctor_wall` 四个命名选择存在；
- `artifacts/spaceclaim-preprocess-doctor.scdoc` 非空，递归独立重载后抽取体积一致；
- 管壁、管腔和管外探针的 `ContainsPoint` 结果分别为 `true`、`false`、`false`；
- 启动报告返回码为 0，`process_audit.json` 的 `remaining_pids` 为空。

V241 的实机契约是：Fill 每次只处理一个端口圆边；Volume Extract 的第一选择是两个端口
圆边，第二选择是内壁面。两者在独立测试体上验收，不能把 Fill 生成的封口面传给
Volume Extract。重载时使用递归 body 枚举，不能只读取根层 `MainPart.Bodies`。

### 4.4 基础链路结论与扩展规则

2026-07-16 的本机实测已证明上述前处理 Doctor 能完成 9/9 检查、保存与独立重载，
并且不留下本次任务进程。可以在这条基础链路上逐项增加 SpaceClaim 能力，不需重建
启动和权限体系。

每项新能力仍必须遵守以下顺序：

1. 在不读取工程文件的最小夹具上确认 V241 API 的选择类型、参数和返回对象；
2. 将可跨案例复用的适配、Doctor 和安全门禁放入 `local_ansys/spaceclaim`；
3. 将目标实体识别、端口/壁面角色和工程验收放入 `cases/<case_name>`；
4. 注册有限 workflow 契约，不允许 job 传入任意脚本、命令或可执行文件；
5. 通过唯一 Runner 在新输出目录中执行，验收几何/拓扑、命名、保存重载和进程审计。

当前证据仅支持“可扩展的前处理基础闭环已验证”。它不支持“任意复杂 STEP 可自动修复”、
“`StitchFaces.Fix` 已经验证”或“Batterie 盘管已提取”。这些结论必须由后续独立门禁产生。

## 5. 创建 Batterie 几何审计 job

确认源文件保持在允许的输入根目录中，不要先移动进源码目录。创建：

```json
{
  "schema_version": 1,
  "application": "spaceclaim",
  "mode": "batch",
  "workflow": "batterie_heat_exchanger.geometry_audit",
  "inputs": {
    "source_geometry": "<INPUT_ROOT>/batterie-chaude-froide-circulaire-1 1 STP/Batterie circ Ø400 200ht.stp"
  },
  "output_root": "<REPO_ROOT>/examples/results/batterie_heat_exchanger/geometry_audit/<UNIQUE_ID>",
  "parameters": {}
}
```

使用同一个 `scripts/windows/run-ansys-job.ps1` 命令执行。job 不能增加 `python_file`、`exe`、
`command`、`shell`、工作目录或环境变量字典。

Runner 创建运行目录后，案例 workflow 执行：

1. 计算源 STEP 的 SHA-256；
2. 复制到运行目录 `input/source-copy.stp`；
3. 校验副本与源哈希相同；
4. SpaceClaim 只打开副本；
5. 写出拓扑清单、候选圆面、SCDOC 快照和四视图；
6. 再次计算用户源文件哈希；
7. 验证源文件未改变并写出 acceptance；
8. 审计并仅处理本次任务新增的归属进程。

## 6. 标准产物

```text
<run-root>/
├─ job.json
├─ checkpoint.json
├─ acceptance.json
├─ process_audit.json
├─ spaceclaim_request.json
├─ input/
│  └─ source-copy.stp
├─ artifacts/
│  ├─ audit.scdoc
│  ├─ geometry_manifest.json
│  ├─ candidate_openings.json
│  └─ views/
│     ├─ trimetric.png
│     ├─ front.png
│     ├─ right.png
│     └─ top.png
├─ evidence/
│  └─ spaceclaim-launch-report.json
└─ logs/
   └─ spaceclaim-script.log
```

`geometry_manifest.json` 记录单位、包围盒、component/body/face/edge 数量、各 body 的体积和
表面积以及平面、圆柱面、环面等面类型统计。

`candidate_openings.json` 只列出满足“平面面片且边界是一条圆”的候选面，包括面积、等效直径、
圆心、法向、圆边半径和所属 body。它不会自动写入 `inlet` 或 `outlet`。

## 7. 机械验收

先检查 `acceptance.json`：

- `ok=true`；
- `source_unchanged=true`；
- `source_sha256` 与 `source_copy_sha256` 相同；
- `source_unit_is_mm=true`；
- `manifest_body_count` 为正整数；
- `required_views_nonempty=true`；
- `required_evidence_complete=true`；
- `truth_status=pending_review`；
- `ready_for_extraction=false`。

候选圆面数量允许为 0。0 表示当前几何判据没有找到可靠候选，需要继续调查；不能把它改成
“默认选择最接近的两个面”。候选多于 2 同样需要人工判断。

## 8. 人工真值审阅

依次查看 `trimetric.png`、`front.png`、`right.png` 和 `top.png`，并结合清单回答：

1. 目标对象是否确实是蛇形管，而非翅片、支撑或装配外部空间；
2. 每对可见圆形端口是否属于同一根连续管道；
3. 管路是否存在第三个端口、支路、断裂或未封闭间隙；
4. STEP 毫米单位和整体尺寸是否合理；
5. 候选圆面的直径、位置和法向是否与画面一致；
6. SpaceClaim 是否报告导入或渲染警告；
7. `audit.scdoc` 重新打开后拓扑和对象数量是否保持一致。

审阅时不能用“最大体积”“第一个 body”“最后两个 face ID”等脆弱规则替代物理确认。临时
SpaceClaim face 序号也不能单独作为生产脚本选择条件。

### 8.1 打开脚本生成的只读复核包

不要直接在源 STEP 上试选、修复或保存。先通过
`batterie_heat_exchanger.geometry_measure` 生成复核包，再打开：

```text
examples/results/batterie_heat_exchanger/geometry_measure/<run-id>/artifacts/manual-review.scdoc
```

具体操作：

1. 启动 SpaceClaim 2024 R1，选择“文件 → 打开”，打开上述
   `manual-review.scdoc`；不要打开同目录的 `source-copy.stp`。
2. 如果软件询问升级、自动修复、缝合或简化，选择取消；本轮只读查看。
3. 在左侧模型树下方切换到“群组”页签。确认以下六个名称全部存在：

   ```text
   review_terminal_1
   review_terminal_2
   review_inner_component_1
   review_inner_component_2
   review_planar_candidates
   review_first_blocking_caps
   ```

4. 一次只单击一个群组。被选成员应在图形窗口高亮；滚轮缩放并按住中键旋转，
   不要用“拉动”“移动”或“删除”调整视图。
5. 查看完毕后直接关闭文档；如出现保存提示，选择“不保存”。

当前脚本导出的 `review_*.png` 是按群组成员缩放的定位视图。批处理导出的 PNG
不保证保留交互式橙色高亮，因此不能代替在 SCDOC 中点击群组确认。

### 8.2 端口和尺寸复核

按以下顺序操作：

1. 单击 `review_terminal_1`，确认它只选择一个外露环形端面；再单击
   `review_terminal_2`，确认另一端同样只选择一个外露环形端面。
2. 对每个端口切换到“测量”选项卡并启动“测量”工具：
   - 单击外圆边，直接读取直径，应为 `22 mm`；
   - 单击内圆边，直接读取直径，应为 `20 mm`；
   - 按住 Ctrl 选择相邻的外圆柱面和内圆柱面，读取最短距离，应为 `1 mm`。
3. 不允许用环形面积和周长反算管径或壁厚；GUI 读数只用于复核脚本的
   SpaceClaim API 直接测量值。
4. 两个端口都必须位于蛇形盘管的真实外露末端，不能是翅片穿管处或段间接口。

尺寸显示允许界面舍入，但应分别与 `22 mm`、`20 mm` 和 `1 mm` 一致。

### 8.3 两个内壁分量和首批阻断面复核

1. 单击 `review_inner_component_1`，确认高亮成员从第一个真实端口内侧开始；记录它
   在哪里停止。当前复核包预期该组有 2 个面。
2. 单击 `review_inner_component_2`，对第二个端口重复操作；当前预期同样有 2 个面。
3. 单击 `review_first_blocking_caps`。当前预期高亮 2 个圆形平面，它们是两组内壁
   从端口向内遍历时首先遇到的阻断面，不表示已经列出全部截面。
4. 单击 `review_planar_candidates`，确认共有 12 个内径为 20 mm 的圆形平面候选；
   对照前一步确认两个首批阻断面只是这 12 个建模截面中的一部分。
5. 对每个首批阻断面放大观察，并回答：
   - 该处是否有实心圆盘真正封堵内腔；
   - 是否存在两张位置重合、法向相反但未合并的面；
   - 圆管两侧几何是否在空间上连续；
   - 该处是段间接口、真实封盖，还是导入造成的断开。

若遮挡严重，可以仅使用“显示”选项卡中的截面显示来查看，不执行几何切割。禁止
Stitch、Combine、Fill、Volume Extract、Pull、Move、Delete 或任何自动修复。无法明确
回答时保持 `ready_for_extraction=false`，不要凭外观猜测并继续。

## 9. 从人工审计进入获批构造的条件

只有以下事实全部明确后，才能批准下一阶段的流体域构造契约：

- 目标管道 body/组件族已经确认；
- 整根蛇形盘管及其两个真实外部端口已经确认；
- 轴向各层与端部弯管的连通性已经确认；
- 段间接口与真实外部开口已经区分；
- 源文件 SHA-256 与关键尺寸容差已经记录；
- 已确定具体且版本化的构造路线，并记录所需中心路径和尺寸证据；
- 不需要凭外观创建 enclosure；
- 提取失败时的硬停止条件已经写清。

未满足时状态必须是 `manual_review_required`，应停止并报告歧义，不要扩大自动修复范围。
批准不是口头状态：必须写入案例包内版本化的 `approved_geometry.json`，其中的源 SHA-256、
案例 ID、契约版本和批准路线都要在启动 SpaceClaim 前精确校验。任何字段变化都使旧批准失效。

## 10. 当前 STEP 的审计结论与人工纠正

2026-07-13 通过受信 Runner 执行的真实审计得到：

- 一个导入 body、一个 component，整体包含 4568 个面和 5512 条边；
- 包围盒约为 `460.07 mm × 460.74 mm × 310 mm`；
- 识别出 12 个圆形平面候选面；
- 这些端面分成两列，每列在轴向 `z=0, 50, 100, 150, 200, 250 mm` 各有一个；
- 四视图和人工复核表明，轴向各层通过端部弯管组成一根连续蛇形盘管；
- 12 个候选面可能包含段间建模接口，不能解释为 12 个外部开口；
- 源 STEP 与运行目录副本 SHA-256 相同，SpaceClaim 无导入错误，任务归属进程已自然退出。

因此当前审计状态仍是 `pending_review`。下一次审计必须让 SpaceClaim 直接测量环形端面、内外
圆、管壁厚度、面邻接和连通关系，区分段间接口与两个真实外部端口。脚本不得从截图尺寸、
候选列表顺序或轴向层数量推导几何契约。

### 10.1 2026-07-15 直接测量结果

使用已注册的 `batterie_heat_exchanger.geometry_measure` 通过唯一 Runner 重新测量后，
SpaceClaim V241 直接报告：

- 环形外露端面恰好 2 个；
- 外径 `22.000000000000011 mm`，内径 `20.000000000000032 mm`；
- 内外圆柱面的最短距离为 `0.9999999999999376 mm`，即壁厚约 1 mm；
- 尺寸离散度为 0，单位来源为 STEP 的 mm 标记；
- 两个端口中心分别在 `z=0 mm` 和 `z=250 mm`；
- `connected_inner_wall_count=2`、`connected_coil_count=2`；
- `true_terminal_count=2`、`unclassified_interface_count=0`；
- 源 STEP 与运行副本 SHA-256 一致，所属进程全部退出。

首次直接测量暴露了一个 V241 API 误用：`Selection` 不提供 `IsCoincident`。
修正后使用 `MeasureHelper.MinDistanceBetweenObjects` 直接测量圆边间距，并要求直径一致；
失败目录保留，修正后使用新目录重跑。

本次结果确认了管径、壁厚和两个真实外部端口，但没有确认单一连续内流道。因此：

```text
evidence_ok=true
ready_for_extraction=false
```

下一阶段必须先定位两个内壁分量之间的断开或建模接口，并在结果副本上做最小修复。
在修复后的连通性、两个端口和重载结果通过新门禁前，禁止 Volume Extract、网格和求解。

### 10.2 2026-07-15 只读人工复核包

最新真实复核包位于：

```text
examples/results/batterie_heat_exchanger/geometry_measure/20260715_122837/
```

受信 Runner 验收结果为：

- `acceptance.json`：`ok=true`、`evidence_ok=true`、
  `review_package_complete=true`、`ready_for_extraction=false`；
- 源文件和运行副本 SHA-256 均为
  `3185fd0720b4d0e6441530a89ee9e838a2c44b8485480fc9becf928e3997e163`；
- 六个群组成员数依次为 `1、1、2、2、12、2`；
- `manual-review.scdoc` 大小约 39.5 MB，四张群组定位视图均非空且内容不同；
- SpaceClaim 返回码为 0，任务所属进程自然退出，`remaining_pids=[]`。

这证明复核材料完整，不证明管道已经连通。人工复核随后确认两个内壁分量都在第一块
翅片处终止，因此继续执行了只读点包含审计。

### 10.3 2026-07-16 截面占据审计

当前有效结果位于：

```text
examples/results/batterie_heat_exchanger/geometry_measure/20260716_111602/
```

先行的 `doctor.spaceclaim.preprocess` 已在
`examples/results/trusted_jobs/20260716_110643_doctor_spaceclaim_preprocess/`
通过 9/9 检查，证明 V241 `Body.ContainsPoint` 能区分管壁、管腔和外部空间。

工程测量对每张直径 20 mm 的圆盘，沿法向正负方向分别使用约 0.25 mm 和 0.5 mm
两个偏移点查询实体占据。结果为：

- `cap_occupancy_complete=true`；
- 12 张圆盘全部为 `void_to_solid`，没有 `void_to_void` 或 `ambiguous`；
- 两列各 6 层，层轴为 z；
- 所有圆盘的相邻曲面类型均为 `Torus`；
- 源文件与副本 SHA-256 均为
  `3185fd0720b4d0e6441530a89ee9e838a2c44b8485480fc9becf928e3997e163`；
- SpaceClaim 返回码为 0，`remaining_pids=[]`。

因此这些圆盘不是两侧均为空腔的零厚度隔断。端口侧已有内腔在圆盘处终止，另一侧是
实体。删除圆盘不能生成整根盘管内腔，既有“最小删除/缝合后 Volume Extract”路线应放弃。
下一阶段必须先从盘管几何路径构造连续的内径 20 mm 流体体，再与两个真实端口连接；
在该构造通过独立保存重载验收前，`ready_for_extraction=false`。
当前 `geometry_measure` 是只读审计工作流：它将基础拓扑门禁另存为
`topology_ready_for_extraction`，并无条件把对外的 `ready_for_extraction` 保持为 `false`，
避免测量证据完整被误解成已获得可交付流体域。

### 10.4 2026-07-16 中心路径表面清单

第一次清单运行保留在 `20260716_113253/`。SpaceClaim 成功输出 915 条记录，但主机端
错误地要求几何载体签名唯一，因此在 `artifact_validation` 阶段失败。这个失败不是启动、
许可证或 V241 API 错误：返回码为 0、源哈希未变且无残留进程。修正后的契约将
`face_key` 与允许重复的 `carrier_signature` 分离。

当前有效清单位于：

```text
examples/results/batterie_heat_exchanger/geometry_measure/20260716_113759/
```

实测分组为：

- 915 个面片、15 个几何载体；
- 2 个半径 11 mm 的端口 Cylinder；
- 7 个次半径 11 mm、主半径 25 mm 的端部/回弯 Torus；
- 6 个次半径 11 mm、主半径 200 mm 的主盘管 Torus；
- 每个主盘管 Torus 有 151 个面片和 3 个边界圆中心，不能直接套用“两端点/载体”；
- 六层主 Torus 的面片中心最大角度空白均约为 44.434°，从约 316.77° 跨零度到
  约 1.204°；两列 cap 中心角为 320° 和 5°，证明应保留其余约 315° 长弧；
- `centerline_surface_inventory_complete=true`、源哈希不变、返回码 0、
  `remaining_pids=[]`。

所以该次清单检查点停止在路径图之前，也不得执行 Sweep。后续正式路径图按 15 个载体
合并面片，使用 Cylinder/25 mm Torus 直接测得的边界圆心作为连接节点；cap 仅保留为
空腔终止证据。结果见下一节。

### 10.5 2026-07-16 正式中心路径图

进一步检查发现右列 cap 位于约 5°，而相邻 R25 回弯与主 Torus 的实际连接点为 0°。
所以 cap 继续作为空腔终止和占据证据，路径节点则使用 R25/Cylinder 直接测得的边界圆心。
有效结果位于：

```text
examples/results/batterie_heat_exchanger/geometry_measure/20260716_124443/
```

验收结果为：

- `centerline_path_complete=true`；
- `ready_for_centerline_sweep=true`；
- 15 个载体、15 条边、16 个节点；
- 1 个连通分量、2 个端点、0 个分支、0 条重复边；
- 两个端点均匹配真实端口；
- 六个主圆弧均为 320°，每层 151 个面片中心全部支持长弧，短弧计数为 0；
- 总中心路径长度约 7233.303225696 mm；
- 源哈希保持
  `3185fd0720b4d0e6441530a89ee9e838a2c44b8485480fc9becf928e3997e163`；
- SpaceClaim 返回码为 0，`remaining_pids=[]`；
- `ready_for_extraction=false`。

这允许进入独立的“圆弧/直线构造 + 直径 20 mm Sweep”基础能力验证，但当前结果本身不是
流体实体，不能直接交付 Fluent Meshing。

### 10.6 2026-07-16 流体域构造

先通过唯一 Runner 执行 `doctor.spaceclaim.sweep`。有效基础运行位于
`examples/results/trusted_jobs/20260716_131100_doctor_spaceclaim_sweep/`，8/8 检查全部通过，
证明 V241 可以稳定完成复合轨迹 Sweep、解析体积比对、命名、保存重载和点包含查询。

工程构造只接受源 STEP、`coil_measurement.json`、`centerline_surface_inventory.json` 和
`approved_geometry.json` 四类输入，并固定执行
`batterie_heat_exchanger.geometry_build_fluid`。当前批准路线为
`centerline-sweep-d20-v1`；批准清单记录并校验源哈希、两个端口、15 个载体、16 个节点、
2 个端点、0 个分支和 20/22 mm 内外径。当前有效运行是：

```text
examples/results/batterie_heat_exchanger/geometry_build_fluid/20260716_133140/
```

硬验收结果：

- 15 段中心路径，总长约 7233.303225696 mm；
- 使用内径 20 mm，而不是外径 22 mm；
- 单一连续正体积实体，17 个面，其中 2 个端面和 15 个壁面；
- 命名选择恰好为 `fluid`、`inlet`、`outlet`、`wall`；
- 16 条构造曲线和临时基准面在保存前全部删除，重载后仍为 0；
- 实测体积与“圆截面积 × 中心路径长度”的相对误差约 `8.81e-14`；
- 保存重载前后实体数、面数、体积和命名一致；
- 源 STEP 哈希不变，`remaining_pids=[]`，`ready_for_meshing=true`。

这一步完全由受信 SpaceClaim 批处理脚本完成，不需要用户打开 GUI。获批的已知 CAD 可由
`batterie_heat_exchanger.pipeline` 自动生成该阶段 job，但真实执行仍只使用
`scripts/windows/run-ansys-job.ps1`。若后续只是复现当前几何，
不要再次手工 Stitch、Fill、Volume Extract 或修改命名；只有几何审计证据发生变化时才重新进入
人工复核。

### 10.7 2026-07-16 Fluent Meshing 基准

`batterie_heat_exchanger.mesh` 只读取上节验收通过的 SCDOC。基准控制为表面最小/最大尺寸
`1/5 mm`、增长率 `1.2`、曲率法向角 `12°`、间隙单元数 `3`，体网格采用最大长度
`5 mm` 的四面体网格。有效网格位于：

```text
examples/results/batterie_heat_exchanger/meshing/20260716_140432/artifacts/
  batterie-internal-fluid.msh.h5
```

Fluent 2024 R1 的真实结果为：1,228,205 个单元、单一 `fluid` 单元域、边界
`inlet/outlet/wall` 齐全、最小正交质量 0.17、表面最大偏斜度 0.46，Solver Mesh Check 完成且
无残留进程，顶层 checkpoint 和 acceptance 均为成功，结论为
`ready_for_preliminary_flow=true`。此前兼容性运行曾因 2024 R1 的 transcript 使用
“with a maximum skewness of”措辞而误判；解析器已增加真实格式回归测试，最终基线不再依赖
追加重评估文件。

PyFluent 0.37 对 Fluent 2024 R1 不暴露 `session.meshing_utilities`，Meshing TUI 也没有
`mesh.check`。正确兼容路线是在 Meshing 完成并写出网格后切换到 Solver，再用 Solver 设置 API
枚举单元域/边界域并执行 Mesh Check。不要把这两个版本差异误判为许可或 Ansys 安装故障。

当前网格没有棱柱边界层，因此 `ready_for_heat_transfer_accuracy=false`。下一阶段可直接进入
单相管内流 + 给定壁温/热流的初步求解；定量换热前需另行设计边界层、y+ 和网格无关性验证。

## 11. 失败运行与重试

结果目录采用 append-only 语义。失败的 SpaceClaim API 调用、空白 PNG、导入错误或残留进程
都必须保留原运行目录。修复脚本后使用新的 `<UNIQUE_ID>` 重跑，不能覆盖失败证据。

常见错误阶段：

| 阶段 | 含义 |
|---|---|
| `job_validation` | workflow、字段、输入根或输出目录不合法 |
| `execution_environment_blocked` | Ansys 运行目录或输出父目录不可写 |
| `process_start` | SpaceClaim 路径、受信脚本或启动超时失败 |
| `mesh_or_geometry` | 固定 SpaceClaim 脚本或几何 API 失败 |
| `artifact_validation` | 脚本退出但证据缺失、为空或单位/哈希门禁失败 |
| `process_cleanup` | 本次归属进程未能退出 |

无明确许可 checkout 证据时，不要把几何 API 或路径错误判断为许可证损坏。
