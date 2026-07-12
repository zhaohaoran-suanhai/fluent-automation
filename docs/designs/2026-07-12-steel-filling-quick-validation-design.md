# 钢水充型算例快速验收设计

## 目标

在现有 `fluent-automation` 仓库中增加一个隔离的钢水充型案例，复用仓库已经稳定存在的 Fluent 配置与 journal 启动能力，验证本机 Fluent 2024 R1 能否读取 Fluent 2022 R2 保存的 case/data、签出许可证并继续推进至少两个瞬态时间步。

快速验收完成后，根据实际时间步长和单步耗时决定是否当天从初始状态复算到 22 s。

## 已知输入与环境

- 源案例目录：`C:\Users\25335\Downloads\钢水充型过程`
- case：`model-2-symm-458.cas.h5`
- data：`model-2-symm-458-22.000.dat.h5`
- mesh：`model-2-symm.msh.h5`
- SpaceClaim 几何：`model-2-symm.scdoc`
- 原案例版本：Fluent 2022 R2，内部标识 `FLUENT 22.2 Build 10213`
- 本机 Fluent：Ansys Fluent 2024 R1
- 本机可执行文件：`D:\FIUENT\ANSYS Inc\v241\fluent\ntbin\win64\fluent.exe`

## 仓库边界

本功能在现有仓库内开发，但与其他正在开发的案例和预处理项目解耦。

允许复用的稳定接口：

- `fluent_automation.config.FluentConfig`
- `fluent_automation.run_journal.run_journal`

禁止依赖或修改：

- `src/fluent_automation/preprocess/`
- `examples/preprocess_cases/`
- `FM_tanggu_24760/`
- batterie 案例的配置、策略、报告和输出
- `steadytest_001` 的案例常量、输入路径和结果判定

钢水案例不得把自己的文件名、物理假设、输出规则或 transcript 判定写入通用启动模块。只有未来出现第二个相同需求并确认接口稳定后，才考虑把能力抽到 `src/fluent_automation`。

## 目录设计

```text
examples/steel_filling_001/
├── README.md
├── __init__.py
├── run_validation.py
└── steel_filling_001.py

tests/
└── test_steel_filling_001.py

examples/results/steel_filling_001/<timestamp>/
├── input/
│   ├── model-2-symm-458.cas.h5
│   └── model-2-symm-458-22.000.dat.h5
├── validate_steel_filling_001.jou
├── validate_steel_filling_001.trn
├── continued-v241.cas.h5
├── continued-v241.dat.h5
└── summary.json
```

`examples/results/**` 已由仓库现有 `.gitignore` 排除，因此不需要修改当前已被用户编辑的 `.gitignore`。每次运行创建带时间戳的新目录，并把 case/data 复制到该目录的 `input` 子目录。journal 只读工作副本，禁止覆盖下载目录中的源文件。

mesh 和 SpaceClaim 文件不参加第一阶段续算，因此快速验收不复制它们。它们仍作为后续从零复算的输入候选保留。

## 运行接口

案例入口：

```powershell
python examples\steel_filling_001\run_validation.py `
  --source "C:\Users\25335\Downloads\钢水充型过程" `
  --processors 2
```

支持 `--dry-run`。dry-run 创建结果目录、复制或验证输入、生成 journal 和 `summary.json`，但不启动 Fluent。真实运行通过 `FluentConfig.from_env()` 读取仓库现有 Fluent 配置，再用 `run_journal()` 启动；不另写一套 `subprocess` 或 Fluent 路径发现逻辑。

默认使用 `3ddp`、无 GUI 和 2 个进程。命令行可以覆盖进程数；快速验收不允许覆盖维度或精度，以避免误读三维双精度案例。

## Journal 行为

journal 只执行以下最小动作：

1. 开始 transcript；
2. 读取工作副本 case/data；
3. 执行 mesh check；
4. 输出当前流动时间和求解设置中可通过稳定 TUI 命令取得的信息；
5. 推进 2 个瞬态时间步，保持 case 中已有时间步长和每步迭代设置；
6. 写出新的 case/data 到本次结果目录；
7. 停止 transcript；
8. 正常退出 Fluent。

第一版不修改模型、材料、边界条件、离散格式、时间步长或初始化状态，也不生成动画。这样出现求解问题时，可以明确区分源案例问题与自动化脚本引入的问题。

## 结果判定

案例层实现自己的 transcript 检查，不改变当前通用 `inspect_validation_transcript()`，因为后者要求 mesh quality 输出，且面向现有 CGNS 网格验证流程。

快速验收通过必须同时满足：

- Fluent 进程返回码为 0；
- transcript 文件存在；
- transcript 中没有 `Error:`、`Fatal error`、`BAD TERMINATION`、许可初始化失败或 journal 中断标记；
- case/data 读取完成；
- mesh check 执行完成且没有负体积等致命错误；
- 两个新时间步执行完成；
- 新 case/data 文件存在且非空；
- 源文件的大小、修改时间和 SHA-256 在运行前后保持一致。

`summary.json` 记录命令、源文件校验值、Fluent 返回码、匹配到的失败标记、输出文件状态、运行耗时和最终布尔结论。残差未达到严格阈值不直接判定失败，但必须在摘要中记录为警告，供后续复算决策使用。

## 失败处理

- 许可证失败时，以 1 个进程重试一次；仍失败则停止，不修改案例。
- 2024 R1 无法读取 2022 R2 case/data 时，保留 transcript 并停止，不自动重写源文件。
- 报告缺少 UDF 时，记录缺失库或函数名并停止，不用任意表达式替代。
- mesh check 出现致命错误或首个时间步出现浮点异常时立即停止，不自动调小时间步。
- 如果某条 TUI 命令在 2024 R1 中不兼容，先用最小 journal 探测并更新案例层命令，不修改通用 runner。

## 测试策略

单元测试不启动 Fluent，覆盖：

- 默认源路径、结果路径和固定 `3ddp`/2 进程配置；
- 缺少 case 或 data 时给出明确错误；
- 运行前后源文件指纹比较；
- journal 包含读取 case/data、mesh check、两个时间步、写出和退出命令；
- Fluent 路径使用正斜杠转义，中文源路径不直接进入 journal；
- dry-run 调用不会执行 runner；
- transcript 成功、许可证失败、journal 中断、缺少输出文件等判定；
- summary 只包含钢水案例数据，不引用 preprocess 或其他案例对象。

真实 Fluent 运行作为本机集成验收，在单元测试和 dry-run 全部通过后执行。

## 从零复算决策

快速验收后读取原 case 的时间步长，并用两个实测时间步的墙钟耗时估算从 0 到 22 s 的总时长。只有能明确重建初始相分布、初始温度和入口状态，并且前 5 至 10 个试算时间步稳定，才生成独立的从零复算 journal。

从零复算属于后续阶段，不与快速验收 journal 混合，也不在本次快速验收失败时自动启动。
