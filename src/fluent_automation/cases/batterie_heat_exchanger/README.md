# Batterie 换热器案例

本案例的正确 CFD 目标是蛇形管道内部体积。第一阶段不创建外部空气 enclosure，也不把翅片
或金属实体作为流体域。

2026-07-13 的第一次真实 STEP 审计识别出 12 个圆形平面候选面，但该数量只描述面拓扑，不能
解释为 12 个外部开口或 6 条独立流路。结合装配视图和人工确认，物理对象是一根由多个轴向
回路和端部弯管连接成的连续蛇形盘管。下一阶段必须用 SpaceClaim 的测量与连通性 API 区分
段间接口和两个真实外部端口，不能按候选面数量、轴向层或临时 face ID 分割流路。

本模块最初提供 `geometry_audit` 和 `geometry_measure` 两个只读 workflow；当前已增加独立的
`geometry_build_fluid` 和 `mesh`，但只读审计自身仍无权批准提取。
2026-07-16 的直接测量确认：两个环形外露端面，外径 22 mm、内径 20 mm、壁厚
1 mm；内壁拓扑仍为 2 个连通分量。新增的 SpaceClaim 点包含审计又确认 12 张直径
20 mm 的圆盘全部为 `void_to_solid`，并按两列各六层分布。这表示端口短内腔在第一块
翅片附近终止，盘管主体没有可通过删除零厚度隔断获得的现成内腔。

`geometry_measure` 同时生成 `manual-review.scdoc`、六个固定审阅群组、manifest 和四张
按群组成员缩放的定位视图。2026-07-15 的真实运行确认群组成员数为：端口 `1+1`、内壁
分量 `2+2`、圆形平面候选 `12`、端口侧首批阻断面 `2`。复核包完整不改变提取门禁。

人工操作必须打开结果目录中的 `artifacts/manual-review.scdoc`，在“群组”页签依次选择：

```text
review_terminal_1
review_terminal_2
review_inner_component_1
review_inner_component_2
review_planar_candidates
review_first_blocking_caps
```

`geometry_measure` 还生成 `artifacts/cap_occupancy.json`。最新验收必须包含：

```text
cap_occupancy_complete=true
cap_candidate_count=12
cap_classification_counts={"void_to_solid": 12}
cap_distribution={"column_count": 2, "level_counts": [6, 6]}
ready_for_extraction=false
```

`topology_ready_for_extraction` 仅保留基础拓扑评估结果；`geometry_measure` 是只读审计，
无论该基础值为何都强制保持 `ready_for_extraction=false`。只有后续独立的流体体构造与
保存重载验收流程才有权批准提取产物进入网格阶段。

后续构造已按盘管几何路径生成内径 20 mm 的连续流体体，并与两个真实端点一致；它没有删除
12 张圆盘来假定已有流道，也没有创建外部空气 enclosure。构造方法先在最小夹具验证，再由
独立工程 workflow 执行。

2026-07-16 的中心路径表面清单进一步确认：915 个半径 11 mm 的面片实际只属于
15 个载体，包括 2 个端口 Cylinder、7 个主半径 25 mm 的回弯/端部 Torus，以及
6 个主半径 200 mm 的主盘管 Torus。每层主 Torus 被翅片切分成 151 个面片，不能把面片
数量解释为路径段数量。六层面片中心均覆盖约 315° 长弧，约 44.434° 的唯一空白区位于
两列 cap 中心角 320° 与 5° 之间。该表面清单检查点当时尚未生成路径图，且保持
`ready_for_extraction=false`。

正式中心路径图已在 `20260716_124443` 运行中通过：15 条边、16 个节点、单一连通分量、
两个端点、零分支、零重复边，两个端点均匹配真实端口。六个主 Torus 均选择 320° 长弧，
中心路径总长约 7233.303 mm。右列 cap 的约 5° 位置只表示空腔终止面，实际路径连接点
由相邻 R25 回弯直接测得为 0°；两者不得混用。当前门禁为：

```text
centerline_path_complete=true
ready_for_centerline_sweep=true
ready_for_extraction=false
```

详细的只读操作和尺寸检查见
`docs/guides/spaceclaim-geometry-audit.md` 第 8 节。复核期间禁止 Stitch、Combine、Fill、
Volume Extract、Pull、Move、Delete；关闭文档时选择“不保存”。

## 当前有效交付链路

`doctor.spaceclaim.sweep` 已先在无工程语义的夹具上通过 8/8 实测。随后
`batterie_heat_exchanger.geometry_build_fluid` 在独立空白文档中，使用已验收的 15 段中心路径
一次性 Sweep 内径 20 mm 的圆截面，不修改源 STEP，也不从外部空气或金属管壁提取流体域。

当前有效几何运行是：

```text
examples/results/batterie_heat_exchanger/geometry_build_fluid/20260716_133140/
```

验收结果：单一正体积实体、17 个面、2 个端面、15 个壁面；命名选择恰好为
`fluid/inlet/outlet/wall`；16 条辅助曲线和临时基准面在保存前全部删除；独立重载后的实体数、
体积、面数和命名不变；源 STEP 哈希不变；`ready_for_meshing=true`，任务无残留进程。
因此从该阶段开始不再需要人工操作 SpaceClaim。

`batterie_heat_exchanger.mesh` 已把上述 SCDOC 转为内部管流基准体网格。有效网格位于：

```text
examples/results/batterie_heat_exchanger/meshing/20260716_140432/artifacts/
  batterie-internal-fluid.msh.h5
```

最终 Runner 回归的 `checkpoint.json` 和 `acceptance.json` 均为成功：1,228,205 个单元、
单一 `fluid` 单元域、
`inlet/outlet/wall` 边界齐全、最小正交质量 0.17、表面最大偏斜度 0.46、Solver Mesh Check
完成、`remaining_pids=[]`，所以 `ready_for_preliminary_flow=true`。

该基准网格没有棱柱边界层，只适合先走通单相流动和给定壁温/热流闭环；定量换热计算前必须
增加近壁层、确定湍流模型和目标 y+，并进行网格无关性检查。不得恢复外部空气 enclosure、
12 条独立流路或“删除 cap 后 Volume Extract”等已放弃路线。

## 等温 Solver 流程验证

`batterie_heat_exchanger.solve` 直接读取上述已验收网格，无需重新运行 SpaceClaim 或 Meshing。
固定设置为稳态压力基、`water-liquid`、层流、关闭能量方程、入口 `0.05 m/s`、出口表压
`0 Pa`、静止无滑移壁面和 Hybrid Initialization。job 必须显式给出 1–10 的整数迭代数；
2026-07-16 的基线固定运行 5 次。

成功结果中的 `ready_for_solver_smoke=true` 表示设置回读、初始化、五次稳态迭代、有限残差、
有限入口/出口质量流量及非空 case/data 均已通过。它不表示计算已收敛，不支持定量压降结论，
也不支持换热性能结论；能量方程仍然关闭。

最终成功运行位于：

```text
examples/results/batterie_heat_exchanger/solve/20260716_162000/
```

根级 checkpoint 和 acceptance 均为成功；五行稳态残差完整，入口/出口报告值分别为
`0.015565039 kg/s` 和 `-0.0029162217 kg/s`，进程审计为 `remaining_pids=[]`。这两端流量在仅
5 次迭代后尚不平衡，符合“流程验证、不要求收敛”的解释边界，不能用于定量压降结论。

## 已批准 CAD 的仓库闭环

当前已知 STEP 的批准事实保存在同目录的 `approved_geometry.json`。它不是宽松模板：只有实际
源文件 SHA-256、`batterie_heat_exchanger` 案例 ID、契约版本和
`centerline-sweep-d20-v1` 路线全部精确相等，`geometry_build_fluid` 才会在启动 SpaceClaim
前通过门禁。任何新 CAD 或内容变化都必须回到 `manual_review_required`，重新执行只读审计和
人工批准。

从该已知 CAD 恢复完整链路时，运行只读控制器：

```powershell
python -m fluent_automation.cases.batterie_heat_exchanger.pipeline `
  --source "<known-cad.stp>" `
  --pipeline-root .\examples\results\batterie_heat_exchanger\pipelines\<run-id> `
  --results-root .\examples\results\batterie_heat_exchanger `
  --jobs-root .\examples\results\jobs `
  --iterations 5
```

控制器检查已有 append-only 结果，采用最长的一致证据链，只生成一个下一阶段 job。将打印的
job 交给唯一 Runner `scripts/windows/run-ansys-job.ps1`：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File `
  .\scripts\windows\run-ansys-job.ps1 -Job <printed-job-json>
```

执行完成后重复同一控制器命令。固定五阶段是 `geometry_measure -> geometry_build_fluid -> mesh
-> solve -> reload_audit`。最后的 `batterie_heat_exchanger.reload_audit` 在全新 Solver 会话中
读取成对 case/data，回读等温设置、预期迭代位置和有限压力场。已有失败输出时控制器会停止；
检查证据后只有显式 `--retry-failed` 才生成新 attempt。五阶段、启动退出和进程审计全部形成
一致链后才写 `pipeline-complete.json`。complete 不表示收敛，不表示定量压降有效，也不表示
换热性能有效。

pipeline root 与源哈希、受信批准清单和迭代数绑定；中途改变 `--iterations` 会返回
`configuration_mismatch`，应使用新的 pipeline root，不得复用已生成的旧 job。

本机真实完成链位于：

```text
examples/results/batterie_heat_exchanger/pipelines/20260716_171008_approved/
```

其中独立重载采用 `reload_audit/20260716_171008_approved-03`，确认迭代位置为 5、case/data
有效、上述等温设置精确一致，`fluid` 中 1,228,205 个 `SV_P` 值全部有限，范围约为
`-0.000568291..39.013696791 Pa`，并且 `exit_confirmed=true`；进程审计记录 Runner 终止了
`fluent.exe`/`cx2410.exe` 外层进程，清理后 `remaining_pids=[]`。前两个 reload
attempt 是定位 Fluent 24.1 RP 变量名和 cell-zone 字段 API 的 append-only 失败证据，不是当前
基线。
