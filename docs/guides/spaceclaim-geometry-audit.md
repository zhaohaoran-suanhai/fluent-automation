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

- `acceptance.json` 为 `ok=true`、`checks_passed=8`、`checks_total=8`；
- 八项检查 `create_hollow_tube`、`measure_hollow_tube`、`stitch_problem_probe`、
  `fill_caps`、`volume_extract`、`name_boundaries`、`save_snapshot`、`reload_snapshot` 全为真；
- 报告 `errors={}`，Stitch 问题数为 0，Fill 创建 2 个单面封口体，Volume Extract 创建
  1 个正体积流体体；
- `doctor_fluid`、`doctor_inlet`、`doctor_outlet`、`doctor_wall` 四个命名选择存在；
- `artifacts/spaceclaim-preprocess-doctor.scdoc` 非空，递归独立重载后抽取体积一致；
- 启动报告返回码为 0，`process_audit.json` 的 `remaining_pids` 为空。

V241 的实机契约是：Fill 每次只处理一个端口圆边；Volume Extract 的第一选择是两个端口
圆边，第二选择是内壁面。两者在独立测试体上验收，不能把 Fill 生成的封口面传给
Volume Extract。重载时使用递归 body 枚举，不能只读取根层 `MainPart.Bodies`。

### 4.4 基础链路结论与扩展规则

2026-07-13 的本机实测已证明上述前处理 Doctor 能完成 8/8 检查、保存与独立重载，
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

## 9. 进入提取阶段的条件

只有以下事实全部明确后，才能为下一阶段编写几何契约和
`extract_internal_volume` workflow：

- 目标管道 body/组件族已经确认；
- 整根蛇形盘管及其两个真实外部端口已经确认；
- 轴向各层与端部弯管的连通性已经确认；
- 段间接口与真实外部开口已经区分；
- 源文件 SHA-256 与关键尺寸容差已经记录；
- 已决定采用已有内腔、Volume Extract 或最小封口提取中的哪一条路线；
- 不需要凭外观创建 enclosure；
- 提取失败时的硬停止条件已经写清。

未满足时应停止并报告歧义，不要扩大自动修复范围。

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
