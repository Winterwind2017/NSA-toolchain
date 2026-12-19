# 设计层

打开 CAD 之前的计算和查法。不连接 SolidWorks、AutoCAD 或 PLC。

```
design/
  design_calc/     纯 Python 选型计算（37 模块），无第三方依赖
  engineering/     工程专家、自动审查、标准件/材料/传感器库与 BOM/报告生成（21 模块）
  knowledge/       通用机械设计知识库，入口是 knowledge/_index.md
  tests/           核心公式的离线测试
```

技能 `skills/ww-nsa-design` 规定七段流程：需求、方案、选型、详细设计、装配、出图、交付。算完再把建模交给 `ww-solidworks-automation` 或 `ww-nx-automation`。

## 调用

仓库根目录：

```bash
# Windows PowerShell
$env:PYTHONPATH = "design"
python -m pytest design/tests -q
```

```bash
# bash
PYTHONPATH=design python -c "from design_calc import motor, cylinder, cycle_time"
```

核心入口：`motor`、`cylinder`、`ballscrew`、`linear_guide`、`reducer`、`pneumatic`、`cycle_time`、`tolerance`、`strength`、`gear`、`transmission`。其余模块是扩展计算（液压、真空、弹簧、成本等），函数签名以各文件 docstring 为准。

## 判据

一次选型要能复核三个数里的相关项：气缸缸径来自 `F / (负载率 × 压力)` 再向上圆整；伺服负载惯量是 `m (lead / 2π)²`；节拍先把同一 `group` 取最大值，再把组串联。`warnings` 必须逐条处理，或者写明为什么接受。

公式来自 Shigley、GB 和 THK / HIWIN / SMC 选型手册的常用式，是方案计算，不是替代厂家样本的最终校核。

`drive_audit.audit_linear_drive` 复核已经选定的丝杠或皮带电机：峰值、RMS、转速、惯量比、斜轴抱闸，丝杠还给了直径和长度就核临界转速。`gear.involute_xy` 只给标准直齿渐开线坐标。`delivery_gate.accept_new_file` 拒绝本轮开始之前就存在的 PDF / STEP。

在本机 SolidWorks 2025（版本号 33.4.1）上：焊件特征 `InsertWeldmentFeature` 和 SolidWorks 窗口连续抓帧已经读回通过。筋特征接口能调用，但这台机器上返回 0，体积不变，所以仍是 `unverified`。形位公差框的读写函数已接上，投影公差带不在这份类型库里，请求它会失败。和 solidworks-automation-skill 的差距记在 `docs/CAPABILITY_GAP.md`。结构构件可以指定规格：ISO 方管 `20 x 20 x 2` 体积 40109.7 mm³，`40 x 40 x 4` 体积 160438.9 mm³。直齿轮和近似链轮也已经在本机拉出实体。切割清单没有特征就返回空列表。

## 工程专家库与四层知识库

- `design/engineering/`：21 个纯标准库工程模块，覆盖自动设计审查（`design_checker`）、公差链专家（`tolerance_chain_expert`）、标准件/材料/工艺/传感器/机构/品牌库、残余应力控制、BOM/设计说明书/报告生成器与项目/质量工具。
- `kb/`：四层工程知识库检索引擎（`kb/scripts/kb_search.py`、`kb_index.py`、`kb_validate.py`），统一检索 L1 原理与代码、L2 结构化国标硬数据 JSON、L3《机械设计手册》第 6 版页码锚点与 L4 通用审图清单/避坑规则。
