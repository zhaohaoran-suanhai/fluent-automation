# Car External Aerodynamics Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将 `C:\Users\25335\Downloads\car_model_final.scdoc` 接入仓库正式 workflow，并真实跑通 30 m/s 汽车外流场的几何审计、外流域准备、网格、稳态求解和全新会话重载闭环。

**Architecture:** 新增独立 `car_external_aero` 算例包，复用统一 Runner、SpaceClaim 适配器、Fluent 启动器和 append-only 证据结构。几何审计先形成不可变证据，人工批准契约再锁定坐标、组件、参考面积和唯一几何路线；后续阶段只能沿同一哈希和上游产物链前进。

**Tech Stack:** Python 3.11、pytest、Ruff、ansys-fluent-core 0.37.0、SpaceClaim 2024 R1/V241 脚本 API、Fluent Meshing/Solver 2024 R1、PowerShell 受信 Runner。

## Global Constraints

- 唯一真实 Ansys 入口是 `scripts/windows/run-ansys-job.ps1 -Job` 加仓库内具体 job JSON 路径。
- 不直接启动 `SpaceClaim.exe`、`fluent.exe`，不增加每算例 PowerShell 或第二个 CLI。
- 源 SCDOC 只读；源 SHA-256 必须是 `9FC6793896332A11BA3A6E3A9E1BACB45D66040459760CE01F69EA0D672DCC8E`。
- 真实 job 位于 `examples/results/jobs/`，真实输出位于 `examples/results/` 下的新目录。
- 结果目录 append-only；不得覆盖、删除或复用失败/成功运行目录。
- 只处理本任务创建的 Ansys 进程，不关闭用户已有会话，不修改许可证配置。
- 工况固定为 30 m/s、稳态不可压缩空气、压力基、`k-omega SST`、关闭能量方程、固定地面和固定车轮。
- 首轮网格目标 100 万至 300 万单元；最小正交质量大于 0.05，最大偏斜度小于 0.95。
- 求解顺序固定为 50 步一阶加最多 150 步二阶；质量不平衡小于 1%，最后 20 步 `Cd` 相对极差不超过 10%。
- 完整真实闭环、全量测试、Ruff 和 diff 检查全部通过前不得提交；用户要求最终只统一提交一次。
- 设计依据是 `docs/superpowers/specs/2026-07-16-car-external-aero-design.md`。

---

## File Structure

新增文件：

- `src/fluent_automation/cases/car_external_aero/__init__.py`：算例包入口。
- `src/fluent_automation/cases/car_external_aero/README.md`：算例契约和真实运行说明。
- `src/fluent_automation/cases/car_external_aero/contracts.py`：汽车批准契约、哈希和纯验收函数。
- `src/fluent_automation/cases/car_external_aero/geometry/__init__.py`：几何子包入口。
- `src/fluent_automation/cases/car_external_aero/geometry/README.md`：SpaceClaim 脚本输入输出契约。
- `src/fluent_automation/cases/car_external_aero/geometry/audit.py`：主机端只读审计 handler。
- `src/fluent_automation/cases/car_external_aero/geometry/prepare.py`：批准校验和几何准备 handler。
- `src/fluent_automation/cases/car_external_aero/geometry/spaceclaim_scripts/README.md`：V241 固定脚本说明。
- `src/fluent_automation/cases/car_external_aero/geometry/spaceclaim_scripts/audit_geometry.py`：SpaceClaim 几何清单和视图脚本。
- `src/fluent_automation/cases/car_external_aero/geometry/spaceclaim_scripts/prepare_geometry.py`：按唯一批准路线输出流体体或清理表面。
- `src/fluent_automation/cases/car_external_aero/meshing.py`：Watertight/Fault-tolerant 网格和质量验收。
- `src/fluent_automation/cases/car_external_aero/solver.py`：外流场设置、气动力监控和 Solver 验收。
- `src/fluent_automation/cases/car_external_aero/reload_audit.py`：全新会话重载审计。
- `src/fluent_automation/cases/car_external_aero/registration.py`：五个 workflow 的严格注册。
- `src/fluent_automation/cases/car_external_aero/pipeline.py`：五阶段一致证据链和下一 job 生成器。
- `src/fluent_automation/cases/car_external_aero/approved_geometry.json`：真实审计后生成的目标 CAD 批准清单。
- `tests/cases/car_external_aero/`：与上述模块一一对应的测试包。

修改文件：

- `src/fluent_automation/workflow_catalog.py`：组合汽车注册函数。
- `pyproject.toml`：把真实批准 JSON 纳入 package data。
- `tests/test_workflow_catalog.py`：固定注册名称。
- `tests/architecture/test_documented_entry.py`：要求文档覆盖汽车闭环。
- `tests/architecture/test_local_ansys_boundaries.py`：把汽车包纳入许可证边界扫描。
- `README.md`、`AGENTS.md` 和 `docs/guides/*.md`：更新当前能力、job 示例和交接要求。

---

### Task 1: 汽车几何批准契约与纯验收函数

**Files:**
- Create: `src/fluent_automation/cases/car_external_aero/__init__.py`
- Create: `src/fluent_automation/cases/car_external_aero/README.md`
- Create: `src/fluent_automation/cases/car_external_aero/contracts.py`
- Create: `tests/cases/car_external_aero/__init__.py`
- Create: `tests/cases/car_external_aero/test_contracts.py`

**Interfaces:**
- Produces: `sha256_file(path: Path) -> str`
- Produces: `CarGeometryApproval`
- Produces: `load_car_geometry_approval(path: Path) -> CarGeometryApproval`
- Produces: `validate_car_geometry_approval(path: Path, source: Path, audit_manifest: Path) -> CarGeometryApproval`
- Produces: `mass_imbalance_percent(inlet: float, outlet: float) -> float`
- Produces: `relative_range(values: Sequence[float]) -> float`

- [ ] **Step 1: 写失败的批准契约和数值验收测试**

```python
def test_validate_approval_binds_source_audit_and_route(tmp_path: Path) -> None:
    source = tmp_path / "car.scdoc"
    source.write_bytes(b"native-cad")
    audit = tmp_path / "geometry_manifest.json"
    audit.write_text('{"ok": true}', encoding="utf-8")
    approval = write_approval(
        tmp_path,
        source_sha256=sha256_file(source),
        audit_sha256=sha256_file(audit),
        approved_route="spaceclaim_enclosure_subtract_v1",
    )

    loaded = validate_car_geometry_approval(approval, source, audit)

    assert loaded.case_id == "car_external_aero"
    assert loaded.vehicle_mode == "full"
    assert loaded.streamwise_axis == "x"
    assert loaded.vertical_axis == "z"
    assert loaded.frontal_area_m2 > 0.0


def test_validate_approval_rejects_changed_source(tmp_path: Path) -> None:
    source, audit, approval = valid_files(tmp_path)
    source.write_bytes(b"changed")
    with pytest.raises(ValueError, match="source_sha256"):
        validate_car_geometry_approval(approval, source, audit)


def test_car_numeric_acceptance_helpers() -> None:
    assert mass_imbalance_percent(-10.0, 9.95) == pytest.approx(0.5)
    assert relative_range([0.30, 0.31, 0.29]) == pytest.approx(0.02 / 0.30)
    assert math.isinf(relative_range([]))
```

- [ ] **Step 2: 运行测试并确认因模块不存在而失败**

Run: `.\.venv\Scripts\python.exe -m pytest tests/cases/car_external_aero/test_contracts.py -q`
Expected: FAIL during collection with `ModuleNotFoundError: fluent_automation.cases.car_external_aero`.

- [ ] **Step 3: 实现严格、无未知字段的批准契约**

```python
@dataclass(frozen=True)
class CarGeometryApproval:
    schema_version: int
    case_id: str
    approval_status: str
    workflow_contract_version: int
    source_path: str
    source_sha256: str
    source_unit: str
    audit_manifest_sha256: str
    approved_route: str
    vehicle_mode: str
    streamwise_axis: str
    streamwise_sign: int
    vertical_axis: str
    ground_coordinate_mm: float
    vehicle_length_mm: float
    frontal_area_m2: float
    body_signatures: tuple[str, ...]
    wheel_signatures: tuple[str, ...]
    retained_component_signatures: tuple[str, ...]
    removed_component_signatures: tuple[str, ...]
    allowed_repairs: tuple[str, ...]


APPROVED_ROUTES = frozenset(
    {
        "spaceclaim_enclosure_subtract_v1",
        "fluent_fault_tolerant_wrap_v1",
    }
)
AXES = frozenset({"x", "y", "z"})


def mass_imbalance_percent(inlet: float, outlet: float) -> float:
    denominator = abs(float(inlet))
    if denominator == 0.0:
        return math.inf
    return abs(float(inlet) + float(outlet)) / denominator * 100.0


def relative_range(values: Sequence[float]) -> float:
    numbers = [float(value) for value in values]
    if not numbers or not all(math.isfinite(value) for value in numbers):
        return math.inf
    scale = abs(sum(numbers) / len(numbers))
    if scale == 0.0:
        return math.inf
    return (max(numbers) - min(numbers)) / scale
```

`load_car_geometry_approval` 必须检查字段集合精确相等、所有数值有限且为正（地面坐标除外）、轴不同、`streamwise_sign` 只能是 `-1/1`、完整车至少有一个 body 和四个 wheel 签名、路线属于 `APPROVED_ROUTES`。`validate_car_geometry_approval` 必须重新计算源文件与审计 manifest 哈希。

- [ ] **Step 4: 运行契约测试和 Ruff**

Run: `.\.venv\Scripts\python.exe -m pytest tests/cases/car_external_aero/test_contracts.py -q`
Expected: all tests PASS.
Run: `.\.venv\Scripts\python.exe -m ruff check src/fluent_automation/cases/car_external_aero tests/cases/car_external_aero`
Expected: `All checks passed!`.

- [ ] **Step 5: 检查工作树但不提交**

Run: `git status --short`
Expected: 仅显示本任务新增文件及已批准的规格/计划；不得运行 `git commit`。

---

### Task 2: 只读 SCDOC 几何审计 workflow

**Files:**
- Create: `src/fluent_automation/cases/car_external_aero/geometry/__init__.py`
- Create: `src/fluent_automation/cases/car_external_aero/geometry/README.md`
- Create: `src/fluent_automation/cases/car_external_aero/geometry/audit.py`
- Create: `src/fluent_automation/cases/car_external_aero/geometry/spaceclaim_scripts/README.md`
- Create: `src/fluent_automation/cases/car_external_aero/geometry/spaceclaim_scripts/audit_geometry.py`
- Create: `tests/cases/car_external_aero/test_audit.py`

**Interfaces:**
- Consumes: `sha256_file(Path) -> str`
- Produces: `run_geometry_audit(context: WorkflowContext, *, launch_function=launch_spaceclaim_script) -> WorkflowResult`
- Produces artifacts: `source_copy`, `audit_scdoc`, `manifest`, `component_inventory`, seven named views, `script_output`, `launch_report`

- [ ] **Step 1: 写失败的主机端审计测试**

```python
VIEW_NAMES = ("isometric", "front", "rear", "left", "right", "top", "bottom")


def fake_launch(**kwargs) -> SpaceClaimLaunchReport:
    request = json.loads((kwargs["run_root"] / "spaceclaim_request.json").read_text())
    Path(request["audit_scdoc_path"]).write_bytes(b"scdoc")
    Path(request["manifest_path"]).write_text(
        json.dumps(
            {
                "ok": True,
                "api_version": "V241",
                "source_unit": "mm",
                "body_count": 8,
                "solid_body_count": 8,
                "surface_body_count": 0,
                "open_edge_count": 0,
                "non_manifold_edge_count": 0,
                "bounding_box_mm": {"min": [0, 0, 0], "max": [4500, 1800, 1500]},
                "candidate_streamwise_axis": "x",
                "candidate_vertical_axis": "z",
                "components": [],
            }
        ),
        encoding="utf-8",
    )
    Path(request["component_inventory_path"]).write_text('{"components": []}')
    for path in request["view_paths"].values():
        Path(path).write_bytes(b"png")
    kwargs["script_output"].write_text("ok", encoding="utf-8")
    kwargs["report_path"].write_text(
        '{"process_started": true, "exit_confirmed": true}', encoding="utf-8"
    )
    return SpaceClaimLaunchReport(return_code=0, exit_confirmed=True)


def test_audit_copies_native_scdoc_and_remains_manual(tmp_path: Path) -> None:
    context, source = make_context(tmp_path)
    result = run_geometry_audit(context, launch_function=fake_launch)
    assert result.ok is True
    assert result.acceptance["truth_status"] == "pending_review"
    assert result.acceptance["manual_review_required"] is True
    assert result.acceptance["source_unchanged"] is True
    assert sha256_file(source) == result.acceptance["source_sha256"]
```

- [ ] **Step 2: 运行测试并确认失败**

Run: `.\.venv\Scripts\python.exe -m pytest tests/cases/car_external_aero/test_audit.py -q`
Expected: FAIL with missing `geometry.audit` module or `run_geometry_audit`.

- [ ] **Step 3: 实现主机端只读 handler**

`audit.py` 必须固定：

```python
AUDIT_SCRIPT = Path(__file__).parent / "spaceclaim_scripts" / "audit_geometry.py"
VIEW_NAMES = ("isometric", "front", "rear", "left", "right", "top", "bottom")


def _audit_acceptance(manifest, *, source_hash, copy_hash, source_hash_after, paths):
    source_unchanged = source_hash == copy_hash == source_hash_after
    evidence_complete = all(path.is_file() and path.stat().st_size > 0 for path in paths)
    mechanical_ok = all(
        (
            manifest.get("ok") is True,
            manifest.get("api_version") == "V241",
            manifest.get("source_unit") in {"mm", "m"},
            type(manifest.get("body_count")) is int,
            manifest.get("body_count", 0) > 0,
            source_unchanged,
            evidence_complete,
        )
    )
    return {
        "ok": mechanical_ok,
        "truth_status": "pending_review",
        "manual_review_required": True,
        "ready_for_geometry_prepare": False,
        "source_unchanged": source_unchanged,
        "source_sha256": source_hash,
        "required_evidence_complete": evidence_complete,
    }
```

请求 JSON 必须使用绝对路径；运行副本命名为 `input/source-copy.scdoc`；所有产物位于 `artifacts/`、日志位于 `logs/`、启动报告位于 `evidence/`。

- [ ] **Step 4: 实现固定 V241 审计脚本**

脚本必须从 `spaceclaim_request.json` 读取路径，使用 `Document.Open` 打开运行副本，递归遍历组件和 body，并写出以下精确 manifest 键：

```python
result = {
    "ok": False,
    "api_version": "V241",
    "source_unit": source_unit,
    "body_count": len(bodies),
    "solid_body_count": solid_count,
    "surface_body_count": surface_count,
    "face_count": face_count,
    "edge_count": edge_count,
    "open_edge_count": open_edge_count,
    "non_manifold_edge_count": non_manifold_edge_count,
    "bounding_box_mm": bounding_box_mm,
    "candidate_streamwise_axis": longest_axis,
    "candidate_vertical_axis": vertical_axis,
    "minimum_coordinate_mm": minimum_coordinate_mm,
    "components": component_summaries,
    "warnings": warnings,
    "error": None,
}
```

每个组件和 body 的稳定签名由层级路径、类型、包围盒、体积/面积和面数规范化后计算 SHA-256；不得只使用 SpaceClaim 临时序号。保存 `audit.scdoc`，设置七个固定视图并导出非空 PNG；异常写入 `error` 后仍写 manifest，再抛出异常使 Runner 分类失败。

- [ ] **Step 5: 运行审计测试、SpaceClaim 架构测试和 Ruff**

Run: `.\.venv\Scripts\python.exe -m pytest tests/cases/car_external_aero/test_audit.py tests/local_ansys/spaceclaim tests/architecture/test_local_ansys_boundaries.py -q`
Expected: all tests PASS.
Run: `.\.venv\Scripts\python.exe -m ruff check src/fluent_automation/cases/car_external_aero tests/cases/car_external_aero`
Expected: `All checks passed!`.

- [ ] **Step 6: 检查工作树但不提交**

Run: `git diff --check`
Expected: no output;不得提交。

---

### Task 3: 注册审计并取得目标汽车的真实几何证据

**Files:**
- Create: `src/fluent_automation/cases/car_external_aero/registration.py`
- Modify: `src/fluent_automation/workflow_catalog.py`
- Modify: `tests/test_workflow_catalog.py`
- Create: `tests/cases/car_external_aero/test_registration.py`
- Create at runtime: `examples/results/jobs/car-external-aero-geometry-audit-01.json`

**Interfaces:**
- Consumes: `run_geometry_audit`
- Produces: `register_car_external_aero_workflows(registry: WorkflowRegistry) -> None`

- [ ] **Step 1: 写失败的审计注册测试**

```python
def test_register_geometry_audit_accepts_only_native_scdoc() -> None:
    registry = WorkflowRegistry()
    register_car_external_aero_workflows(registry)
    spec = registry.resolve(
        make_job(
            workflow="car_external_aero.geometry_audit",
            application="spaceclaim",
            mode="batch",
            inputs={"source_geometry": "C:/input/car.scdoc"},
            parameters={},
        )
    )
    assert spec.handler is run_geometry_audit


@pytest.mark.parametrize("suffix", [".step", ".stp", ".msh.h5"])
def test_geometry_audit_rejects_non_scdoc(suffix: str) -> None:
    with pytest.raises(ValueError, match="source_geometry must be a .scdoc"):
        resolve_audit_job(f"car{suffix}")
```

- [ ] **Step 2: 运行注册测试并确认失败**

Run: `.\.venv\Scripts\python.exe -m pytest tests/cases/car_external_aero/test_registration.py tests/test_workflow_catalog.py -q`
Expected: FAIL because the workflow is not registered.

- [ ] **Step 3: 注册唯一审计 workflow 并更新 catalog**

```python
def validate_geometry_audit_job(job: AnsysJob) -> None:
    source = job.inputs["source_geometry"]
    if not isinstance(source, str) or not source.lower().endswith(".scdoc"):
        raise ValueError("source_geometry must be a .scdoc file")


def register_car_external_aero_workflows(registry: WorkflowRegistry) -> None:
    registry.register(
        WorkflowSpec(
            name="car_external_aero.geometry_audit",
            application="spaceclaim",
            mode="batch",
            input_fields=frozenset({"source_geometry"}),
            parameter_fields=frozenset(),
            handler=run_geometry_audit,
            validator=validate_geometry_audit_job,
        )
    )
```

在 `workflow_catalog.py` 中导入并调用该注册函数；更新 catalog 的精确排序预期。

- [ ] **Step 4: 运行注册和 catalog 测试**

Run: `.\.venv\Scripts\python.exe -m pytest tests/cases/car_external_aero/test_registration.py tests/test_workflow_catalog.py -q`
Expected: all tests PASS.

- [ ] **Step 5: 写入首个真实审计 job**

```json
{
  "schema_version": 1,
  "application": "spaceclaim",
  "mode": "batch",
  "workflow": "car_external_aero.geometry_audit",
  "inputs": {
    "source_geometry": "C:\\Users\\25335\\Downloads\\car_model_final.scdoc"
  },
  "output_root": "C:\\Users\\25335\\Documents\\GitHub\\fluent-automation\\examples\\results\\car_external_aero\\geometry_audit\\20260716-01",
  "parameters": {}
}
```

- [ ] **Step 6: 先运行 SpaceClaim 三项相关 Doctor**

创建以下三个无输入、无参数 job；workflow 分别为表中值，application/mode 均为
`spaceclaim/batch`：

| Job | Workflow | Output root |
| --- | --- | --- |
| `examples/results/jobs/doctor-spaceclaim-car-01.json` | `doctor.spaceclaim` | `examples/results/car_external_aero/doctors/spaceclaim-01` |
| `examples/results/jobs/doctor-spaceclaim-geometry-ops-car-01.json` | `doctor.spaceclaim.geometry_ops` | `examples/results/car_external_aero/doctors/geometry-ops-01` |
| `examples/results/jobs/doctor-spaceclaim-preprocess-car-01.json` | `doctor.spaceclaim.preprocess` | `examples/results/car_external_aero/doctors/preprocess-01` |

每个 job 使用 `schema_version=1`、`inputs={}`、`parameters={}` 和对应 output root 的绝对路径。依次运行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\windows\run-ansys-job.ps1 -Job .\examples\results\jobs\doctor-spaceclaim-car-01.json
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\windows\run-ansys-job.ps1 -Job .\examples\results\jobs\doctor-spaceclaim-geometry-ops-car-01.json
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\windows\run-ansys-job.ps1 -Job .\examples\results\jobs\doctor-spaceclaim-preprocess-car-01.json
```

Expected: 每个运行目录的 `acceptance.json` 中 `ok=true`，`process_audit.json` 中 `remaining_pids=[]`。

- [ ] **Step 7: 运行真实汽车几何审计**

Run: `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\windows\run-ansys-job.ps1 -Job .\examples\results\jobs\car-external-aero-geometry-audit-01.json`
Expected: exit code 0；`acceptance.json` 中 `ok=true`、`truth_status=pending_review`、`manual_review_required=true`；七张 PNG、manifest、组件清单和 audit SCDOC 非空；源 SHA-256 未变化。

- [ ] **Step 8: 检查真实视图和清单并记录明确结论**

使用本地图片查看器逐张检查七张视图，并从 manifest 记录：车辆长宽高、长轴、竖直轴、最低点、完整/半车、solid/surface 数、开放边、候选车身和四个轮子的稳定签名。若证据无法唯一确认这些字段，保持 `manual_review_required` 并修复审计输出，不进入 Task 4。

- [ ] **Step 9: 检查工作树和运行证据但不提交**

Run: `git status --short --ignored`
Expected: 代码/文档变更可见，真实大型运行目录保持 ignored；不得提交。

---

### Task 4: 真实批准清单与几何准备阶段

**Files:**
- Create: `src/fluent_automation/cases/car_external_aero/approved_geometry.json`
- Create: `src/fluent_automation/cases/car_external_aero/geometry/prepare.py`
- Create: `src/fluent_automation/cases/car_external_aero/geometry/spaceclaim_scripts/prepare_geometry.py`
- Create: `tests/cases/car_external_aero/test_prepare.py`
- Modify: `src/fluent_automation/cases/car_external_aero/registration.py`
- Modify: `tests/cases/car_external_aero/test_registration.py`
- Modify: `pyproject.toml`

**Interfaces:**
- Consumes: `validate_car_geometry_approval`
- Produces: `run_geometry_prepare(context: WorkflowContext, *, launch_function=launch_spaceclaim_script) -> WorkflowResult`
- Produces artifacts: `prepared_geometry`, `preparation_report`, `boundary_manifest`, `reload_report`, `launch_report`

- [ ] **Step 1: 根据 Task 3 的真实证据写批准清单**

批准 JSON 使用 `CarGeometryApproval` 的精确字段集合。所有轴、坐标、签名、参考面积和路线必须直接来自已检查证据；`approval_status` 设为 `approved`，`workflow_contract_version` 设为 1。把该文件加入：

```toml
[tool.setuptools.package-data]
"fluent_automation.cases.batterie_heat_exchanger" = ["approved_geometry.json"]
"fluent_automation.cases.car_external_aero" = ["approved_geometry.json"]
```

- [ ] **Step 2: 写失败的准备路线和越权修复测试**

```python
def test_prepare_rejects_source_hash_change(tmp_path: Path) -> None:
    context = prepared_context(tmp_path)
    Path(context.job.inputs["source_geometry"]).write_bytes(b"changed")
    with pytest.raises(ValueError, match="source_sha256"):
        run_geometry_prepare(context, launch_function=never_launch)


def test_prepare_accepts_only_reported_allowed_repairs(tmp_path: Path) -> None:
    context = prepared_context(tmp_path, allowed_repairs=("stitch:body-a",))
    result = run_geometry_prepare(
        context,
        launch_function=fake_prepare_launch(
            route="spaceclaim_enclosure_subtract_v1",
            applied_repairs=["fill:unapproved-hole"],
        ),
    )
    assert result.ok is False
    assert result.acceptance["repairs_within_approval"] is False
```

- [ ] **Step 3: 运行准备测试并确认失败**

Run: `.\.venv\Scripts\python.exe -m pytest tests/cases/car_external_aero/test_prepare.py -q`
Expected: FAIL with missing `geometry.prepare`.

- [ ] **Step 4: 实现主机端准备 handler 和严格报告验收**

```python
def evaluate_preparation_report(report, approval, *, output_nonempty: bool):
    applied = tuple(str(value) for value in report.get("applied_repairs", []))
    repairs_within_approval = set(applied) <= set(approval.allowed_repairs)
    expected_roles = {
        "inlet", "outlet", "side_left", "side_right", "top",
        "ground", "car_body", "wheels",
    }
    if approval.vehicle_mode == "half":
        expected_roles.add("symmetry_center")
    role_counts = report.get("boundary_role_counts", {})
    exact_roles = isinstance(role_counts, dict) and set(role_counts) == expected_roles
    single_region = report.get("external_fluid_region_count") == 1
    ok = all(
        (
            report.get("ok") is True,
            report.get("route") == approval.approved_route,
            report.get("source_sha256") == approval.source_sha256,
            repairs_within_approval,
            exact_roles,
            single_region,
            output_nonempty,
            report.get("round_trip_consistent") is True,
        )
    )
    return {
        "ok": ok,
        "ready_for_meshing": ok,
        "repairs_within_approval": repairs_within_approval,
        "exact_boundary_roles": exact_roles,
        "single_external_fluid_region": single_region,
    }
```

对 fault-tolerant 路线，`external_fluid_region_count` 表示准备报告中定义的目标外部区域种子数为 1；实际封闭体由 `mesh` 阶段创建。

- [ ] **Step 5: 实现固定 SpaceClaim 准备脚本**

脚本必须再次打开运行副本、验证稳定组件签名、只执行批准修复，并按批准轴创建 `3L/8L/3L/3L` 外流域。两条固定分支为：

```python
if approval["approved_route"] == "spaceclaim_enclosure_subtract_v1":
    prepared = build_enclosure_and_subtract_vehicle(approval)
    assign_boundary_roles(prepared, approval)
elif approval["approved_route"] == "fluent_fault_tolerant_wrap_v1":
    prepared = retain_approved_surface_assembly(approval)
    attach_role_metadata(prepared, approval)
else:
    raise ValueError("unsupported approved_route")
```

保存后必须关闭并重新打开输出 SCDOC，重新计算 body/面/边界角色和包围盒；只有 round-trip 一致才写 `ok=true`。不得把未分类面归入 `car_body`。

- [ ] **Step 6: 注册 `geometry_prepare` 的严格字段**

```python
WorkflowSpec(
    name="car_external_aero.geometry_prepare",
    application="spaceclaim",
    mode="batch",
    input_fields=frozenset({"source_geometry", "audit_manifest", "geometry_approval"}),
    parameter_fields=frozenset(),
    handler=run_geometry_prepare,
    validator=validate_geometry_prepare_job,
)
```

- [ ] **Step 7: 运行准备、注册和契约测试**

Run: `.\.venv\Scripts\python.exe -m pytest tests/cases/car_external_aero/test_contracts.py tests/cases/car_external_aero/test_prepare.py tests/cases/car_external_aero/test_registration.py -q`
Expected: all tests PASS.
Run: `.\.venv\Scripts\python.exe -m ruff check src/fluent_automation/cases/car_external_aero tests/cases/car_external_aero`
Expected: `All checks passed!`.

- [ ] **Step 8: 不提交**

Run: `git diff --check`
Expected: no output；不得提交。

---

### Task 5: Fluent Meshing 外流场网格与质量门禁

**Files:**
- Create: `src/fluent_automation/cases/car_external_aero/meshing.py`
- Create: `tests/cases/car_external_aero/test_meshing.py`
- Modify: `src/fluent_automation/cases/car_external_aero/registration.py`
- Modify: `tests/cases/car_external_aero/test_registration.py`

**Interfaces:**
- Consumes: prepared `.scdoc` and `approved_geometry.json`
- Produces: `parse_meshing_transcript(text: str) -> dict[str, object]`
- Produces: `mesh_acceptance(...) -> dict[str, object]`
- Produces: `run_car_meshing(geometry: Path, approval_path: Path, run_root: Path) -> dict[str, object]`

- [ ] **Step 1: 写失败的网格纯验收测试**

```python
def test_mesh_acceptance_requires_one_region_exact_roles_and_quality() -> None:
    acceptance = mesh_acceptance(
        quality={
            "minimum_orthogonal_quality": 0.12,
            "maximum_skewness": 0.88,
            "cell_count": 1_500_000,
            "negative_cell_count": 0,
        },
        cell_zone_names=["external-fluid"],
        face_zone_names=[
            "inlet", "outlet", "side_left", "side_right", "top",
            "ground", "car_body", "wheels",
        ],
        mesh_nonempty=True,
        tasks_up_to_date=True,
        vehicle_mode="full",
    )
    assert acceptance["ok"] is True
    assert acceptance["single_external_fluid_region"] is True


@pytest.mark.parametrize(
    ("field", "value"),
    [("minimum_orthogonal_quality", 0.05), ("maximum_skewness", 0.95),
     ("negative_cell_count", 1), ("cell_count", 0)],
)
def test_mesh_acceptance_rejects_threshold_edges(field: str, value: float) -> None:
    quality = valid_quality()
    quality[field] = value
    assert acceptance_for(quality)["ok"] is False
```

- [ ] **Step 2: 运行网格测试并确认失败**

Run: `.\.venv\Scripts\python.exe -m pytest tests/cases/car_external_aero/test_meshing.py -q`
Expected: FAIL with missing `meshing` module.

- [ ] **Step 3: 实现 transcript 解析、角色标准化和纯验收**

`mesh_acceptance` 必须要求：单一 cell zone、精确角色集合、非空 mesh、workflow tasks 全部 up-to-date、`cell_count > 0`、`negative_cell_count == 0`、正交质量严格大于 0.05、偏斜度严格小于 0.95。半车模式精确增加 `symmetry_center`。

- [ ] **Step 4: 实现 Fluent Meshing 执行器**

固定控制参数：

```python
MESH_CONTRACT = {
    "target_min_cells": 1_000_000,
    "target_max_cells": 3_000_000,
    "prism_layers": 5,
    "prism_growth_rate": 1.2,
    "wake_length_factor": 4.0,
    "minimum_orthogonal_quality": 0.05,
    "maximum_skewness": 0.95,
}
```

读取批准路线后只能初始化对应的 Fluent Meshing workflow：

- `spaceclaim_enclosure_subtract_v1`：Watertight Geometry，导入已构造流体体、surface mesh、边界更新、单一 region、边界层、volume mesh。
- `fluent_fault_tolerant_wrap_v1`：Fault-tolerant Meshing，导入清理表面、按批准角色组织对象、封闭泄漏、生成 wrapper、单一外部 region、边界层、volume mesh。

两条路线都必须写 `car-external-aero.msh.h5`、mesh checkpoint、质量 JSON、transcript、zone inventory 和 launch report，并在关闭会话后计算 acceptance。

- [ ] **Step 5: 注册 mesh workflow**

```python
WorkflowSpec(
    name="car_external_aero.mesh",
    application="fluent",
    mode="meshing",
    input_fields=frozenset({"geometry", "geometry_approval"}),
    parameter_fields=frozenset(),
    handler=run_car_mesh,
    validator=validate_car_mesh_job,
)
```

注册层 wrapper 固定为：

```python
def run_car_mesh(context: WorkflowContext) -> WorkflowResult:
    result = run_car_meshing(
        Path(str(context.job.inputs["geometry"])),
        Path(str(context.job.inputs["geometry_approval"])),
        context.run_root,
    )
    return WorkflowResult(
        ok=bool(result["ok"]),
        acceptance=dict(result["acceptance"]),
        artifacts=dict(result["artifacts"]),
    )
```

- [ ] **Step 6: 运行网格、注册、启动器和架构测试**

Run: `.\.venv\Scripts\python.exe -m pytest tests/cases/car_external_aero/test_meshing.py tests/cases/car_external_aero/test_registration.py tests/local_ansys/test_launcher.py tests/architecture -q`
Expected: all tests PASS.

- [ ] **Step 7: 不提交**

Run: `.\.venv\Scripts\python.exe -m ruff check .`
Expected: `All checks passed!`；不得提交。

---

### Task 5A: Fault-tolerant `coarse_closure` 体网格剖面

**Files:**
- Modify: `src/fluent_automation/cases/car_external_aero/meshing.py`
- Modify: `src/fluent_automation/cases/car_external_aero/registration.py`
- Modify: `tests/cases/car_external_aero/test_meshing.py`
- Modify: `tests/cases/car_external_aero/test_registration.py`
- Create: `examples/results/jobs/car-external-aero-mesh-coarse-closure.json`

**Interfaces:**
- Consumes: job parameter `mesh_profile="coarse_closure"`
- Produces: `mesh_profile_contract(profile: str) -> dict[str, object]`
- Produces: `required_tasks_for_profile(profile: str) -> tuple[str, ...]`
- Changes: `run_car_meshing(..., mesh_profile: str) -> dict[str, object]`
- Produces: acceptance fields `coarse_closure_ready` and `production_mesh_ready`

- [ ] **Step 1: 写失败的剖面、FTM 参数和验收测试**

```python
def test_coarse_closure_profile_is_hexcore_without_boundary_layers() -> None:
    assert mesh_profile_contract("coarse_closure") == {
        "volume_fill": "hexcore",
        "region_size_mm": 800.0,
        "boundary_layers": 0,
        "enforce_production_cell_range": False,
    }
    assert "Add Boundary Layers" not in required_tasks_for_profile(
        "coarse_closure"
    )


def test_coarse_volume_mesh_arguments_use_hexcore() -> None:
    assert _volume_mesh_arguments(
        "car-fault-tolerant-surfaces",
        "external-fluid",
        volume_fill="hexcore",
        region_size_mm=800.0,
    )["RegionVolumeFillList"] == ["hexcore"]


def test_coarse_acceptance_can_feed_solver_but_is_not_production() -> None:
    acceptance = mesh_acceptance(
        quality={
            "minimum_orthogonal_quality": 0.12,
            "maximum_skewness": 0.88,
            "cell_count": 250_000,
            "negative_cell_count": 0,
            "mesh_check_complete": True,
            "prism_layers": 0,
        },
        cell_zone_names=["external-fluid"],
        face_zone_names=[
            "inlet", "outlet", "side_left", "side_right", "top",
            "ground", "car_body", "wheels",
        ],
        mesh_nonempty=True,
        tasks_up_to_date=True,
        vehicle_mode="full",
        mesh_profile="coarse_closure",
    )
    assert acceptance["coarse_closure_ready"] is True
    assert acceptance["ready_for_solver"] is True
    assert acceptance["production_mesh_ready"] is False
```

- [ ] **Step 2: 运行测试并确认失败原因来自尚未实现的剖面接口**

Run: `\.\.venv\Scripts\python.exe -m pytest tests/cases/car_external_aero/test_meshing.py tests/cases/car_external_aero/test_registration.py -q`
Expected: FAIL because `mesh_profile_contract` / `required_tasks_for_profile` and the
`mesh_profile` job parameter do not exist yet.

- [ ] **Step 3: 实现固定剖面及 profile-aware FTM 参数**

`mesh_profile_contract("coarse_closure")` 必须只返回固定的 `hexcore`、`800.0 mm`、
零边界层和不执行生产单元数门槛；任何其他值抛出 `ValueError`。`_update_region_arguments`
和 `_volume_mesh_arguments` 接收该固定体填充；`run_car_meshing` 在此剖面中跳过
`_configure_boundary_layers`，并按 `required_tasks_for_profile` 验收任务状态。

- [ ] **Step 4: 实现粗闭环与生产就绪状态的严格区分**

`mesh_acceptance(..., mesh_profile="coarse_closure")` 仍要求质量阈值、零负单元、单一
流体区、精确边界角色、mesh check、非空文件和所需任务完成，但不要求 100 万至
300 万单元或 5 层棱柱。返回值同时包含：

```python
{
    "mesh_profile": "coarse_closure",
    "ok": True,
    "ready_for_solver": True,
    "coarse_closure_ready": True,
    "production_mesh_ready": False,
}
```

- [ ] **Step 5: 注册唯一允许的网格剖面参数并写示例 job**

`car_external_aero.mesh` 的 `parameter_fields` 改为
`frozenset({"mesh_profile"})`；validator 只接受字符串 `coarse_closure`；wrapper 将该值
原样传入 `run_car_meshing`。示例 job 的输出目录使用新的 append-only run 根目录，输入
引用已通过批准门禁的 STL 与 `approved_geometry.json`。

- [ ] **Step 6: 运行定向测试和静态检查**

Run: `\.\.venv\Scripts\python.exe -m pytest tests/cases/car_external_aero/test_meshing.py tests/cases/car_external_aero/test_registration.py -q`
Expected: all tests PASS.
Run: `\.\.venv\Scripts\python.exe -m ruff check src/fluent_automation/cases/car_external_aero tests/cases/car_external_aero`
Expected: `All checks passed!`

- [ ] **Step 7: 通过 Trusted Runner 真实生成并重载粗体网格**

Run: `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\windows\run-ansys-job.ps1 -Job .\examples\results\jobs\car-external-aero-mesh-coarse-closure.json`
Expected: FTM surface task remains `Up-to-date`; volume fill is `hexcore`; no boundary-layer
task is executed; `.msh.h5` is nonempty; Solver mesh check passes; canonical `.cas.h5` is
written after boundary-role normalization and reloads in a fresh Solver session;
checkpoint records `coarse_closure_ready=true` and `production_mesh_ready=false`.

- [ ] **Step 8: 保留 append-only 证据且不提交**

核对源 SCDOC SHA-256 未变，只清理本 job 明确拥有的异常残留进程。保留失败和成功 run
目录作为诊断证据；本任务结束不得执行 `git commit`。

---

### Task 6: 30 m/s SST Solver、气动力历史与最小闭环验收

**Files:**
- Create: `src/fluent_automation/cases/car_external_aero/solver.py`
- Create: `tests/cases/car_external_aero/test_solver.py`
- Modify: `src/fluent_automation/cases/car_external_aero/registration.py`
- Modify: `tests/cases/car_external_aero/test_registration.py`

**Interfaces:**
- Consumes: canonical `.cas.h5`, approval JSON, `first_order_iterations=50`, `second_order_iterations=150`
- Produces: `configure_external_aero_case(session, approval) -> dict[str, object]`
- Produces: `solver_acceptance(...) -> dict[str, object]`
- Produces: `run_car_solver(case: Path, approval_path: Path, run_root: Path, first_order_iterations: int, second_order_iterations: int) -> dict[str, object]`

- [ ] **Step 1: 写失败的 Solver 设置和验收测试**

```python
def test_solver_acceptance_requires_mass_and_cd_stability(tmp_path: Path) -> None:
    case_path, data_path = nonempty_pair(tmp_path)
    acceptance = solver_acceptance(
        setup=valid_setup(),
        initialized=True,
        first_order_iterations=50,
        second_order_iterations=150,
        completed_iterations=200,
        inlet_mass_flow=-12.0,
        outlet_mass_flow=11.94,
        cd_history=[0.300 + index * 0.0001 for index in range(20)],
        cl_history=[0.05] * 20,
        fatal_markers=[],
        case_path=case_path,
        data_path=data_path,
    )
    assert acceptance["ok"] is True
    assert acceptance["mass_imbalance_percent"] == pytest.approx(0.5)
    assert acceptance["cd_relative_range"] < 0.10


def test_solver_acceptance_rejects_unstable_cd(tmp_path: Path) -> None:
    acceptance = acceptance_with(cd_history=[0.2, 0.4] * 10, tmp_path=tmp_path)
    assert acceptance["ok"] is False
    assert acceptance["cd_stable"] is False


def test_wall_y_plus_is_reported_but_not_a_first_loop_gate(tmp_path: Path) -> None:
    acceptance = acceptance_with(
        cd_history=[0.30] * 20,
        wall_y_plus={"count": 100, "minimum": 0.2, "maximum": 420.0},
        tmp_path=tmp_path,
    )
    assert acceptance["ok"] is True
    assert acceptance["wall_y_plus_reported"] is True
```

- [ ] **Step 2: 运行 Solver 测试并确认失败**

Run: `.\.venv\Scripts\python.exe -m pytest tests/cases/car_external_aero/test_solver.py -q`
Expected: FAIL with missing `solver` module.

- [ ] **Step 3: 实现精确设置审计和纯验收**

`setup` 必须精确报告：pressure-based、steady、air、constant density 1.225、constant viscosity `1.7894e-5`、`k-omega`/SST、energy false、单一 external-fluid、所有边界类型、30 m/s 入口向量、0 Pa 出口、三个静止无滑移壁面集合、参考面积/密度/速度、drag/lift vectors。

`solver_acceptance` 必须要求：设置精确、Hybrid Initialization 完成、恰好 200 步、残差和 `Cd/Cl` 全有限、无 fatal marker、质量不平衡小于 1.0、最后 20 个 `Cd` 相对极差不超过 0.10、case/data 非空。车身、车轮和地面的 wall `y+` 必须形成有限的 count/minimum/maximum 报告并写入证据；首轮不对 `y+` 数值范围设置通过阈值。

- [ ] **Step 4: 实现 Solver 执行顺序**

```python
session.file.read_case(file_name=case.as_posix())
session.tui.mesh.check()
setup = configure_external_aero_case(session, approval)
create_mass_drag_lift_reports(session, approval, histories_root)
session.tui.solve.initialize.hyb_initialization()
set_first_order_schemes(session)
session.solution.run_calculation.iterate(iter_count=50)
set_second_order_schemes(session)
session.solution.run_calculation.iterate(iter_count=150)
wall_y_plus = collect_wall_y_plus_stats(session, ["car_body", "wheels", "ground"])
session.tui.file.write_case_data(paths["base"].as_posix())
```

报告定义必须写入口/出口质量流量、drag、lift、`Cd`、`Cl` 的独立 CSV/monitor 文件；wall `y+` 统计写入 `evidence/wall-y-plus.json`；不得仅依赖 transcript 猜测气动力历史。

- [ ] **Step 5: 注册严格 Solver workflow**

```python
WorkflowSpec(
    name="car_external_aero.solve",
    application="fluent",
    mode="solver",
    input_fields=frozenset({"case", "geometry_approval"}),
    parameter_fields=frozenset({"first_order_iterations", "second_order_iterations"}),
    handler=run_car_solver_workflow,
    validator=validate_car_solver_job,
)
```

validator 只接受 `50` 和 `150`，避免 job 静默改变已批准验收契约。

`run_car_solver_workflow(context)` 从 job 读取 canonical case、批准清单和两个迭代数，调用
`run_car_solver(...)`，并把返回的 acceptance/artifacts 原样包装为 `WorkflowResult`。

- [ ] **Step 6: 运行 Solver、注册和 Ruff 测试**

Run: `.\.venv\Scripts\python.exe -m pytest tests/cases/car_external_aero/test_solver.py tests/cases/car_external_aero/test_registration.py -q`
Expected: all tests PASS.
Run: `.\.venv\Scripts\python.exe -m ruff check .`
Expected: `All checks passed!`.

- [ ] **Step 7: 不提交**

Run: `git diff --check`
Expected: no output；不得提交。

---

### Task 7: 全新 Solver 会话重载审计

**Files:**
- Create: `src/fluent_automation/cases/car_external_aero/reload_audit.py`
- Create: `tests/cases/car_external_aero/test_reload_audit.py`
- Modify: `src/fluent_automation/cases/car_external_aero/registration.py`
- Modify: `tests/cases/car_external_aero/test_registration.py`

**Interfaces:**
- Consumes: paired `.cas.h5`/`.dat.h5`, approval JSON, `expected_iterations=200`
- Produces: `reload_acceptance(...) -> dict[str, object]`
- Produces: `run_car_reload_audit(case_data: Path, approval_path: Path, run_root: Path, expected_iterations: int) -> dict[str, object]`

- [ ] **Step 1: 写失败的重载验收测试**

```python
def test_reload_requires_exact_setup_fields_and_reports() -> None:
    acceptance = reload_acceptance(
        setup=valid_setup(),
        iteration_position=200,
        expected_iterations=200,
        data_valid=True,
        field_stats={"pressure@external-fluid": {"count": 20, "minimum": -5.0, "maximum": 20.0}},
        report_definitions={"drag", "lift", "cd", "cl", "inlet-mass-flow", "outlet-mass-flow"},
        launch_connected=True,
        exit_confirmed=True,
    )
    assert acceptance["ok"] is True
    assert acceptance["ready_for_reload"] is True
```

- [ ] **Step 2: 运行重载测试并确认失败**

Run: `.\.venv\Scripts\python.exe -m pytest tests/cases/car_external_aero/test_reload_audit.py -q`
Expected: FAIL with missing `reload_audit` module.

- [ ] **Step 3: 实现输入配对、全新会话读取和精确审计**

重载必须使用 `session.file.read_case_data`，调用与 Solver 相同的只读设置审计函数，读取 `number-of-iterations`、`data-valid?`、external-fluid 压力字段统计和六个报告定义名称。不得从前一 Solver 会话传递对象。

- [ ] **Step 4: 注册重载 workflow**

```python
WorkflowSpec(
    name="car_external_aero.reload_audit",
    application="fluent",
    mode="solver",
    input_fields=frozenset({"case_data", "geometry_approval"}),
    parameter_fields=frozenset({"expected_iterations"}),
    handler=run_car_reload,
    validator=validate_car_reload_job,
)
```

validator 只接受 `expected_iterations == 200`，并要求成对非空 case/data。

`run_car_reload(context)` 从 job 读取 case、批准清单和期望迭代数，调用
`run_car_reload_audit(...)`，并把返回的 acceptance/artifacts 原样包装为
`WorkflowResult`。

- [ ] **Step 5: 运行重载、Solver 和注册回归**

Run: `.\.venv\Scripts\python.exe -m pytest tests/cases/car_external_aero/test_reload_audit.py tests/cases/car_external_aero/test_solver.py tests/cases/car_external_aero/test_registration.py -q`
Expected: all tests PASS.

- [ ] **Step 6: 不提交**

Run: `git diff --check`
Expected: no output；不得提交。

---

### Task 8: 可恢复五阶段 pipeline 和一致证据链

**Files:**
- Create: `src/fluent_automation/cases/car_external_aero/pipeline.py`
- Create: `tests/cases/car_external_aero/test_pipeline.py`

**Interfaces:**
- Produces: `StageEvidence`
- Produces: `validate_stage_result(stage: str, run_root: Path, *, source_sha256: str, approval: CarGeometryApproval | None, upstream: StageEvidence | None) -> StageEvidence`
- Produces: `discover_coherent_chain(results_root: Path, *, source_sha256: str, approval: CarGeometryApproval | None) -> dict[str, StageEvidence]`
- Produces: `advance_pipeline(source: Path, pipeline_root: Path, results_root: Path, jobs_root: Path, *, approval: Path | None = None, retry_failed: bool = False) -> dict[str, object]`

- [ ] **Step 1: 写失败的 pipeline 阶段和人工门禁测试**

```python
def test_pipeline_first_generates_geometry_audit_without_approval(tmp_path: Path) -> None:
    state = advance_pipeline(source(), pipeline_root(tmp_path), results(tmp_path), jobs(tmp_path))
    assert state["status"] == "pending"
    assert state["next_stage"] == "geometry_audit"


def test_pipeline_stops_after_audit_until_exact_approval_exists(tmp_path: Path) -> None:
    install_valid_stage(tmp_path, "geometry_audit")
    state = advance_pipeline(source(), pipeline_root(tmp_path), results(tmp_path), jobs(tmp_path))
    assert state["status"] == "manual_review_required"
    assert "approval" in state["reason"]


def test_pipeline_complete_requires_same_upstream_chain(tmp_path: Path) -> None:
    install_all_valid_stages(tmp_path, same_chain=True)
    state = advance_pipeline(
        source(), pipeline_root(tmp_path), results(tmp_path), jobs(tmp_path),
        approval=approval_path(),
    )
    assert state["status"] == "complete"
    assert (pipeline_root(tmp_path) / "pipeline-complete.json").is_file()
```

- [ ] **Step 2: 运行 pipeline 测试并确认失败**

Run: `.\.venv\Scripts\python.exe -m pytest tests/cases/car_external_aero/test_pipeline.py -q`
Expected: FAIL with missing `pipeline` module.

- [ ] **Step 3: 实现五阶段身份、产物和进程证据校验**

```python
STAGES = ("geometry_audit", "geometry_prepare", "mesh", "solve", "reload_audit")
READY_FLAGS = {
    "geometry_audit": "manual_review_required",
    "geometry_prepare": "ready_for_meshing",
    "mesh": "ready_for_preliminary_flow",
    "solve": "ready_for_solver_smoke",
    "reload_audit": "ready_for_reload",
}
```

审计阶段机械 acceptance 允许 `ok=true/manual_review_required=true`；生成第二阶段 job 前必须加载批准清单并精确匹配审计 manifest。其余阶段要求 `acceptance.ok=true`、正确 ready flag、`checkpoint.stage=complete`、`remaining_pids=[]`、启动/连接/退出证据和上游绝对路径精确一致。

- [ ] **Step 4: 实现一次只生成一个 job 的控制器**

阶段 job 精确字段为：

```python
STAGE_IO = {
    "geometry_audit": ("spaceclaim", "batch", {"source_geometry"}, set()),
    "geometry_prepare": ("spaceclaim", "batch", {"source_geometry", "audit_manifest", "geometry_approval"}, set()),
    "mesh": ("fluent", "meshing", {"geometry", "geometry_approval"}, set()),
    "solve": ("fluent", "solver", {"mesh", "geometry_approval"}, {"first_order_iterations", "second_order_iterations"}),
    "reload_audit": ("fluent", "solver", {"case_data", "geometry_approval"}, {"expected_iterations"}),
}
```

输出状态只能是 `pending`、`manual_review_required`、`configuration_mismatch`、`failed` 或 `complete`。只有完整一致五阶段链才能原子写入 `pipeline-complete.json`。

- [ ] **Step 5: 运行 pipeline 全部测试**

Run: `.\.venv\Scripts\python.exe -m pytest tests/cases/car_external_aero/test_pipeline.py tests/cases/car_external_aero -q`
Expected: all tests PASS.

- [ ] **Step 6: 不提交**

Run: `git diff --check`
Expected: no output；不得提交。

---

### Task 9: 文档、架构门禁与陈旧描述修正

**Files:**
- Modify: `README.md`
- Modify: `AGENTS.md`
- Modify: `docs/README.md`
- Modify: `docs/guides/ansys-trusted-job-runner.md`
- Modify: `docs/guides/fluent-local-launch-runbook.md`
- Modify: `docs/guides/integrating-pyfluent-case.md`
- Modify: `docs/guides/reusable-fluent-case-workflow.md`
- Modify: `docs/guides/spaceclaim-geometry-audit.md`
- Modify: `tests/architecture/test_documented_entry.py`
- Modify: `tests/architecture/test_local_ansys_boundaries.py`

**Interfaces:**
- Consumes: the five registered workflow names and their exact job fields
- Produces: a new-session handoff that can recover the pipeline without hidden context

- [ ] **Step 1: 写失败的文档和架构断言**

```python
def test_car_docs_define_the_approved_five_stage_pipeline() -> None:
    combined = "\n".join(path.read_text(encoding="utf-8") for path in CAR_DOCS)
    for required in (
        "car_external_aero.geometry_audit",
        "car_external_aero.geometry_prepare",
        "car_external_aero.mesh",
        "car_external_aero.solve",
        "car_external_aero.reload_audit",
        "30 m/s",
        "k-omega SST",
        "manual_review_required",
        "pipeline-complete.json",
    ):
        assert required in combined


def test_guides_do_not_claim_batterie_is_unclosed() -> None:
    source = Path("docs/guides/reusable-fluent-case-workflow.md").read_text(encoding="utf-8")
    assert "内流道提取尚未通过人工真值门禁" not in source
```

- [ ] **Step 2: 运行文档测试并确认失败**

Run: `.\.venv\Scripts\python.exe -m pytest tests/architecture/test_documented_entry.py -q`
Expected: FAIL because the car workflow and corrected Batterie statement are absent.

- [ ] **Step 3: 更新所有入口文档**

文档必须明确：

- 当前仓库不是“任意 CAD 一键求解”，而是通用执行层加算例专用批准契约；
- 汽车五阶段 job 的精确 JSON 字段和唯一 Runner 命令；
- 两条几何路线的选择证据与禁止静默切换；
- 30 m/s、SST、固定地面/车轮和 50+150 步验收；
- `complete` 仅表示最小闭环，不表示工程收敛；
- 如何从 `pipeline-state.json` 恢复；
- Batterie 已完成批准 CAD 的闭环，删除相反的陈旧表述。

- [ ] **Step 4: 扩展架构扫描范围**

把 `src/fluent_automation/cases/car_external_aero` 加入许可证关键字扫描，并保持只有 `local_ansys.launcher`/`local_ansys.spaceclaim.launcher` 能启动应用。

- [ ] **Step 5: 运行文档、架构和 catalog 测试**

Run: `.\.venv\Scripts\python.exe -m pytest tests/architecture tests/test_workflow_catalog.py -q`
Expected: all tests PASS.

- [ ] **Step 6: 不提交**

Run: `git diff --check`
Expected: no output；不得提交。

---

### Task 10: 真实五阶段执行、问题闭环、全量验证和唯一提交

**Files:**
- Runtime jobs: `examples/results/jobs/car-external-aero-*.json`
- Runtime evidence: `examples/results/car_external_aero/`
- Modify only when evidence reveals a contract/API defect: the focused module and its matching test

**Interfaces:**
- Consumes: `advance_pipeline` and the only PowerShell Runner
- Produces: `pipeline-complete.json` whose five stages form one coherent evidence chain

- [ ] **Step 1: 运行全量静态测试基线**

Run: `.\.venv\Scripts\python.exe -m pytest -q`
Expected: all tests PASS.
Run: `.\.venv\Scripts\python.exe -m ruff check .`
Expected: `All checks passed!`.
Run: `git diff --check`
Expected: no output.

- [ ] **Step 2: 用 pipeline 生成几何准备 job**

Run: `.\.venv\Scripts\python.exe -m fluent_automation.cases.car_external_aero.pipeline --source 'C:\Users\25335\Downloads\car_model_final.scdoc' --pipeline-root '.\examples\results\car_external_aero\pipelines\car-model-final-01' --results-root '.\examples\results\car_external_aero' --jobs-root '.\examples\results\jobs'`
Expected: `pipeline-state.json` 为 `pending`，`next_stage=geometry_prepare`，并引用已通过的审计与已批准清单。

- [ ] **Step 3: 通过唯一 Runner 执行几何准备**

```powershell
$state = Get-Content -LiteralPath '.\examples\results\car_external_aero\pipelines\car-model-final-01\pipeline-state.json' -Raw | ConvertFrom-Json
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\windows\run-ansys-job.ps1 -Job $state.job_path
```

Expected: `ready_for_meshing=true`，准备输出可独立重载，边界角色精确，批准外修复为空，`remaining_pids=[]`。

- [ ] **Step 4: 生成并执行 mesh job**

```powershell
.\.venv\Scripts\python.exe -m fluent_automation.cases.car_external_aero.pipeline --source 'C:\Users\25335\Downloads\car_model_final.scdoc' --pipeline-root '.\examples\results\car_external_aero\pipelines\car-model-final-01' --results-root '.\examples\results\car_external_aero' --jobs-root '.\examples\results\jobs'
$state = Get-Content -LiteralPath '.\examples\results\car_external_aero\pipelines\car-model-final-01\pipeline-state.json' -Raw | ConvertFrom-Json
if ($state.next_stage -ne 'mesh') { throw "Expected mesh, got $($state.next_stage)" }
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\windows\run-ansys-job.ps1 -Job $state.job_path
```

Expected: mesh 非空、单一 external-fluid、角色精确、无负体积、正交质量和偏斜度通过、`remaining_pids=[]`。

- [ ] **Step 5: 生成并执行 solve job**

```powershell
.\.venv\Scripts\python.exe -m fluent_automation.cases.car_external_aero.pipeline --source 'C:\Users\25335\Downloads\car_model_final.scdoc' --pipeline-root '.\examples\results\car_external_aero\pipelines\car-model-final-01' --results-root '.\examples\results\car_external_aero' --jobs-root '.\examples\results\jobs'
$state = Get-Content -LiteralPath '.\examples\results\car_external_aero\pipelines\car-model-final-01\pipeline-state.json' -Raw | ConvertFrom-Json
$job = Get-Content -LiteralPath $state.job_path -Raw | ConvertFrom-Json
if ($state.next_stage -ne 'solve' -or $job.parameters.first_order_iterations -ne 50 -or $job.parameters.second_order_iterations -ne 150) { throw 'Solver contract mismatch' }
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\windows\run-ansys-job.ps1 -Job $state.job_path
```

Expected: 200 步完成；质量不平衡小于 1%；最后 20 步 `Cd` 相对极差小于 10%；case/data、监控历史和设置审计非空；`remaining_pids=[]`。

- [ ] **Step 6: 生成并执行 reload_audit job**

```powershell
.\.venv\Scripts\python.exe -m fluent_automation.cases.car_external_aero.pipeline --source 'C:\Users\25335\Downloads\car_model_final.scdoc' --pipeline-root '.\examples\results\car_external_aero\pipelines\car-model-final-01' --results-root '.\examples\results\car_external_aero' --jobs-root '.\examples\results\jobs'
$state = Get-Content -LiteralPath '.\examples\results\car_external_aero\pipelines\car-model-final-01\pipeline-state.json' -Raw | ConvertFrom-Json
$job = Get-Content -LiteralPath $state.job_path -Raw | ConvertFrom-Json
if ($state.next_stage -ne 'reload_audit' -or $job.parameters.expected_iterations -ne 200) { throw 'Reload contract mismatch' }
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\windows\run-ansys-job.ps1 -Job $state.job_path
```

Expected: 全新会话中设置、边界、报告定义、数据字段和迭代位置全部通过；`ready_for_reload=true`；`remaining_pids=[]`。

- [ ] **Step 7: 让 pipeline 写完整链完成标记**

Run: `.\.venv\Scripts\python.exe -m fluent_automation.cases.car_external_aero.pipeline --source 'C:\Users\25335\Downloads\car_model_final.scdoc' --pipeline-root '.\examples\results\car_external_aero\pipelines\car-model-final-01' --results-root '.\examples\results\car_external_aero' --jobs-root '.\examples\results\jobs'`
Expected: `pipeline-state.json` 和 `pipeline-complete.json` 均为 `status=complete`，包含五个阶段目录，且每个阶段的上游绝对路径与真实产物一致。

- [ ] **Step 8: 对每个真实缺陷执行最小 TDD 修复循环**

若任一真实阶段失败：先读取 checkpoint、acceptance、launch report、process audit 和 transcript；为观察到的具体缺陷增加一个会失败的测试，确认失败，再做最小修复并运行该模块测试。不得删除失败目录、改低门槛、手工修改源 SCDOC 或绕过 Runner。

- [ ] **Step 9: 重新运行最终验证**

Run: `.\.venv\Scripts\python.exe -m pytest -q`
Expected: all tests PASS.
Run: `.\.venv\Scripts\python.exe -m ruff check .`
Expected: `All checks passed!`.
Run: `git diff --check`
Expected: no output.
Run: `powershell -NoProfile -Command "[void][scriptblock]::Create((Get-Content -LiteralPath '.\scripts\windows\run-ansys-job.ps1' -Raw)); 'PowerShell parse passed'"`
Expected: `PowerShell parse passed`.

- [ ] **Step 10: 检查提交范围**

Run: `git status --short`
Expected: 只包含汽车算例、对应测试、规格/计划和明确列出的文档更新；真实大型运行结果保持 ignored。
Run: `git diff --stat`
Expected: 没有许可证、本机 `.env`、用户 CAD、`fluenterror.log` 或无关文件。

- [ ] **Step 11: 在完整闭环通过后执行唯一提交**

```powershell
git add AGENTS.md README.md docs pyproject.toml src/fluent_automation tests
git commit -m "feat: add car external aerodynamics pipeline"
```

Expected: one new commit；随后 `git status --short` 无输出。不得推送、创建 PR 或合并，除非用户另行授权。
