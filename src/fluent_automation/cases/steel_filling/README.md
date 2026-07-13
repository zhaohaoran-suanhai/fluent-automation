# `cases.steel_filling`

## 作用

实现钢水充型案例的体网格、瞬态 VOF 求解和独立重载审计。唯一物理流体域是铸型内部
`fluid` 区域；入口液相体积分数为 1，初始化后域内液相体积分数必须为 0。

## 结构

- `meshing.py`：导入已清洗 SCDOC、排除 BOI 实体、生成表面/体网格并写出 `.msh.h5`。
- `workflow.py`：Replace Mesh、Hybrid Initialization、液相 patch、第 0/2/10 步门禁及
  最终 case/data 重载审计。
- `registration.py`：注册 `steel_filling.mesh`、`steel_filling.solve` 和
  `steel_filling.reload_audit`。

## 防错边界

不得把 BOI 当作流体域，不得把整个流体域初始化为钢水，也不得绕过第 0、2、10 步的液相
增长检查。真实运行必须使用 job JSON 和固定 PowerShell Runner。
