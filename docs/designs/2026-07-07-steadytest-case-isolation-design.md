# steadytest_001 算例隔离设计

## 目标

将 `ANSYS_steadytest_001.cgns` 的验证流程从可复用的 Fluent 自动化包中拆出来，
避免后续求解器设置、边界条件设置和新算例开发被当前这个 CGNS 示例耦合住。

## 问题

CGNS 验证流程包含两类职责：

- 可复用的 Fluent 自动化能力，例如 journal 命令生成、transcript 检查和 journal 执行。
- 具体算例的默认设置，例如输入文件名、输出目录、默认单核运行策略、算例命名和网格质量解释。

如果这两类内容混在一起，后续新算例会不自觉继承 `steadytest_001` 的命名和网格假设，
通用包也会逐渐变得只适合这个单一 CGNS 文件。

## 设计

采用“两层结构”：通用能力层和算例层。

```text
src/fluent_automation/
  cgns.py
  transcript.py
  config.py
  runtime/
    launcher.py
    journal.py

examples/steadytest_001/
  README.md
  input/.gitkeep
  run_validation.py
  steadytest_001.py
```

`src/fluent_automation` 只放可复用能力，`examples/steadytest_001` 放当前算例自己的
默认值、命名、CLI 和说明。

## 通用能力层

通用包负责：

- 将路径转换为 Fluent journal 友好的格式。
- 生成 CGNS mesh import 的 journal 命令。
- 生成 mesh check 和 mesh quality 的 journal 命令。
- 检查 transcript 中的致命错误和验证命令是否完成。
- 通过统一 runtime 启动 PyFluent 会话，并在会话内读取 journal。

通用包不负责：

- `steadytest_001` 算例名。
- 当前算例的默认输出目录。
- 当前算例的默认单核导入策略。
- 当前算例的网格质量阈值解释。
- 当前算例未来的边界条件、初始化、迭代和后处理逻辑。

## 算例层

`examples/steadytest_001` 负责：

- 默认相对输入占位路径。
- `STEADYTEST_001_CGNS` 环境变量覆盖。
- 默认结果目录。
- 默认单核验证设置。
- 当前算例的 journal、transcript 和 summary 文件命名。
- 面向这个算例的 CLI 参数。
- 算例说明文档和已经观察到的网格质量信息。

以后如果要给这个算例增加初始化、边界条件、迭代步数和后处理逻辑，也应该优先放在算例层。
只有当某个能力确认可以被多个算例复用时，才把它抽到通用包中。

## 兼容性

保留一个薄的向后兼容入口：

```text
scripts/run_cgns_validation.py
```

这个脚本只转发到 `examples.steadytest_001.steadytest_001.main`。这样已有命令仍然能用，
内部边界也保持清楚。

## 测试

测试按边界拆分：

- 通用包测试：验证 journal 片段和 transcript 检查，不引用 `steadytest_001` 的默认值。
- 算例测试：验证默认路径、环境变量覆盖、默认输出目录、默认处理器数和 dry-run 行为。
- CLI 测试：验证兼容入口和算例入口都可以从仓库根目录 dry-run。

真实 Fluent 验证仍作为集成或人工验证步骤，因为它依赖本机 Fluent 安装、许可证状态和本地 CGNS 文件。

## 非目标

本次重构不增加求解迭代、边界条件设置、网格修复或后处理能力。它只负责把可复用自动化能力
和当前 CGNS 验证算例分离开。
