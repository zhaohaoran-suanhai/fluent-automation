# 经验记录

- 原 SCDOC 已清楚包含 `fluid`、`BOI1` 和五个命名选择；不应重抽流体域或改变方向。
- Fluent 导入确认包围盒约为 `940 × 1410 × 413.947 mm`，Body=2，NamedCollections=5。
- Fluent 表面网格任务会内部重新读取 CAD；如果 BOI 没有配置成局部尺寸控制，仅在任务前删除对象是不够的。本次快速贯通版本在表面网格后按已核对对象名删除 BOI，保证它不成为第二求解区域。
- `UseBodyLabels=Yes` 在没有 composite body labels 时会自动回退为 No；这不影响独立的 Named Selections 导入。
- 2024 R1 的体网格合法值是 `tetrahedral`，不是 `tet`。
- 对“only fluid regions with no voids”模型不要手工扩大 NumberOfFlowVolumes；让工作流自动识别。
- Replace Mesh 能在边界名一致时可靠保留原 case 设置；转录确认 inlet、outlet、wall_in、symmetry1、symmetry2 全部恢复。
- 原 case 的 `l_height` 引用未定义表达式 `height`，会持续告警，但不阻止计算。
- 本机通过 `.env` 显式提供用户有权使用的许可证来源后，可以正常启动 Meshing 和 Solver；具体服务器值不进入仓库。
- Replace Mesh 会保留模板物理设置，但 Hybrid Initialization 本身不能保证流体域为空气。必须在初始化后显式 patch：液相域 `liquid`、变量内部名 `mp`、唯一单元区 `fluid`、值 `0`。
- 初始化验收不能只看迭代是否收敛。必须直接读取 `liquid-vof@fluid`；本次错误流程虽然完成 10 步，但液相最小值和最大值均为 1，物理上无效。
- 正确流程的独立门禁为：第 0 步最大液相体积分数为 0；第 2 步出现界面单元且液相总体积大于 0；第 10 步液相总体积大于第 2 步。
- 最新统一 runtime 验证 `20260713_094213_runtime-validation` 的液相总体积从第 2 步 `1.5879534e-6 m³` 增至第 10 步 `4.3644259e-6 m³`，最终 Flow Time 为 `0.01 s`。
- 正式求解入口只有 `steel_filling.solve` job 和固定 PowerShell Runner；旧直接续算和过渡性 corrected 脚本已删除，避免再次绕过第 0、2、10 步门禁。
