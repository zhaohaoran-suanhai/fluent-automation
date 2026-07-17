# 汽车外流场案例

本包保存已批准汽车 SCDOC 的几何角色、Fault-tolerant Meshing、稳态外流场设置、气动力报告和
独立重载门禁。本机 Ansys 启动、权限和进程归属仍由 `fluent_automation.local_ansys` 负责。

## 求解目标与批准边界

当前目标是完整车辆周围的外部空气域，来流沿批准的 `+x` 方向，竖直方向为 `+y`。源 SCDOC
始终只读，workflow 在运行目录中处理副本。

`approved_geometry.json` 通过源 SHA-256、审计 manifest 哈希和契约版本固定：

- 完整车辆模式、毫米单位、坐标轴和地面位置；
- 保留/删除组件、车身 body 和 12 个车轮面签名；
- 车辆长度和迎风参考面积；
- 唯一批准路线 `fluent_fault_tolerant_wrap_v1`。

新 CAD、内容变化、单位或稳定签名不一致时必须回到只读审计和人工批准，不能继承本案例批准。

## 注册工作流

| Workflow | 应用 | 职责 |
| --- | --- | --- |
| `car_external_aero.geometry_audit` | SpaceClaim batch | 审计运行副本，输出拓扑、尺寸、稳定签名和固定视图 |
| `car_external_aero.geometry_prepare` | SpaceClaim batch | 校验批准契约，输出 `car_body/wheels` 角色表面 SCDOC 和 STL |
| `car_external_aero.mesh` | Fluent Meshing | FTM wrap、外部域、material point、体网格和规范边界 |
| `car_external_aero.solve` | Fluent Solver | 设置并运行 30 m/s 稳态 SST 外流场，写出 case/data 和报告 |
| `car_external_aero.reload_audit` | Fluent Solver | 在全新会话中回读最终设置、数据、报告和监控历史 |

阶段只能消费已经通过验收且与同一批准契约一致的上游产物。失败运行使用新的 append-only 输出
目录，不覆盖或删除既有证据。

## 几何和 FTM 路线

SpaceClaim 审计证明源模型可作为实体打开，但早期 enclosure-subtract 产物在 Fluent 共形表面
网格中出现 `Front could not be closed`、free faces 和三角化失败。因此当前路线不要求保留每个
CAD 面的共形拓扑，而是：

1. SpaceClaim 只保留已批准车身和车轮，按角色导出表面装配；
2. 合并 STL 保持 10 个 `car_body` 对象和 8 个 `wheels` 对象；
3. Fluent Fault-tolerant Meshing 创建参数化外部 enclosure；
4. 在 enclosure 中用 material point 标识唯一 `external-fluid`；
5. 18 个车辆对象区域保持 `void` 且 volume fill 为 `none`；
6. 只对 `external-fluid` 使用 `fluid/wrap/hexcore`；
7. 转 Solver 后合并对象面区并规范化为八个边界角色。

固定边界角色是：

```text
inlet outlet side_left side_right top ground car_body wheels
```

不得把未分类面静默并入车身，也不得退回已证明表面网格失败的旧路线。

## 当前粗网格基线

当前真实成功网格位于本机 append-only 结果目录：

```text
examples/results/car_external_aero/mesh/20260717-05/
```

验收事实：

- `mesh_profile="coarse_closure"`；
- 216,595 个体单元、单一 `external-fluid` cell zone；
- 最小正交质量 0.062；
- 最大偏斜度 0.79885869；
- 负单元数为 0；
- 八个边界角色精确存在；
- mesh check、case 写出和新会话重载通过；
- 边界层为 0；
- `coarse_closure_ready=true`；
- `production_mesh_ready=false`。

这个剖面用于证明从 CAD 到 Solver 的自动化链路。生产网格仍需车身、车轮和地面的边界层、尾流
加密、目标 `y+`、更高单元量和网格无关性验证。

## Solver 基线

当前一致成功求解位于：

```text
examples/results/car_external_aero/solve/20260717-09/
```

固定设置包括：

- 3D、双精度、压力基、稳态；
- 空气密度 1.225 kg/m³，动力黏度 1.7894e-5 Pa·s；
- `k-omega SST`，关闭能量方程；
- `inlet` 为 30 m/s，`outlet` 为 0 Pa；
- 两侧和顶部为 symmetry；
- 地面、车身和车轮为静止无滑移壁面；
- 参考面积 1.3433476585419122 m²；
- 50 步一阶离散后运行 150 步二阶离散；
- 记录残差、入口/出口质量流量、阻力、升力、`Cd`、`Cl` 和壁面 `y+`。

最终最小闭环验收包括质量不平衡约 `0.00005094%`、最后 20 步 `Cd` 相对极差约 `1.3247%`，
报告历史有限且 case/data 非空。当前 `Cd` 约 0.544537，仅用于证明报告和数值闭环，不应作为
生产网格下的工程气动结论。

## 独立重载

最终重载审计位于：

```text
examples/results/car_external_aero/reload_audit/20260717-04/
```

它在全新 Solver 会话中读取最终 case/data，确认：

- 网格和八个边界角色持久化；
- 材料、SST、入口/出口、壁面和参考值精确一致；
- 六个质量流量/气动力报告存在；
- 216,595 个压力值可读且有限；
- 残差监控历史覆盖第 1 至 200 步；
- 会话正常退出，Runner 进程审计无残留。

只有几何准备、粗网格、求解和全新会话重载证据一致时，才能声明“汽车外流场自动化最小闭环
通过”。这不表示生产网格、工程级收敛或实验相关性已经完成。

## 执行与防错

真实任务只通过：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File `
  .\scripts\windows\run-ansys-job.ps1 `
  -Job .\examples\results\jobs\<job-name>.json
```

不得直接启动 Fluent/SpaceClaim，不得覆盖源 SCDOC，不得在任务中动态切换几何路线，也不得按
进程名清理用户已有 Ansys 会话。通用边界和新案例选择见
[`docs/current-capabilities.md`](../../../../docs/current-capabilities.md)。
