---
name: ww-nsa-design
description: >
  非标自动化的设计流程、选型计算、规范审查、BOM/报告生成与《机械设计手册》第6版案头查表。
  用户要设计设备、零件、工装、夹具，或要算气缸、电机、伺服、丝杆、导轨、减速机、节拍、
  公差、强度、材料/传感器/标准件选型、自动设计审查、出 BOM/设计说明书，或查《机械设计手册》时先用这个技能。
  它不打开 CAD。算出力和尺寸并经用户确认后，再把建模交给 ww-solidworks-automation 或 ww-nx-automation，
  出图交给对应域技能。Use when the request is to design non-standard automation
  equipment, a part, a fixture, or tooling, size a cylinder/motor/ballscrew/linear guide/
  reducer/cycle time/tolerance stack, run design checks, generate BOM/design reports,
  or look up tables in the Mechanical Design Handbook (6th ed.).
---

# 非标设计（先算后画 + 案头查表 + 自动审查）

本技能只做设计、选型计算、国标查表、规范审查与交付文档。几何交给 CAD 域技能，程序交给 PLC 域技能。

| 资料 | 位置 | 说明 |
|---|---|---|
| **统一知识库检索** | `kb/_index.md`、`kb/scripts/kb_search.py` | **首选入口**：一键搜 L1 原理/代码 + L2 国标硬数据 JSON + L3 手册页码 + L4 通用审图与避坑清单 |
| 结构化硬数据（L2） | `kb/02_standards_data/` | 椭圆封头、卫生级管阀卡盘、螺纹底孔、方管截面、未注公差（脚本可直接 `json.load`） |
| 通用审图与避坑（L4） | `kb/04_cases_and_lessons/` | 装配五项联检、容器搅拌审图、电气配线、安全验收与外包审图红线 |
| 知识库索引（L1） | `design/knowledge/_index.md` | 20 个专题 35 篇 Markdown |
| 计算库 | `design/design_calc/` | 37 个纯 Python 计算模块（含 `drive_audit`） |
| 工程专家与审查库 | `design/engineering/` | 21 个模块：自动审查、标准件/材料/工艺/传感器/机构/品牌库、BOM/说明书/报告生成器 |
| 交付门禁与公式测试 | `design/delivery_gate.py`、`design/tests/` | 交付文件时间戳/头签名检查与离线测试 |
| 《机械设计手册》第6版索引 | `references/handbook-index.md`、`data/handbook-pages.json` | 全 5 卷 8512 页、23 篇路由与页码偏移 |
| 手册取页渲染工具 | `scripts/render_page.py` | 按关键词/篇页/书页渲染原书 PNG 供直接读图 |

把仓库的 `design/` 放进 `PYTHONPATH` 后（纯标准库，默认终端直接可跑）：

```python
from design_calc import motor, cylinder, ballscrew, linear_guide, reducer
from design_calc import pneumatic, cycle_time, tolerance, strength, transmission, drive_audit
from engineering import (
    design_checker, checklist_tolerance, tolerance_chain_expert,
    standard_parts, material_library, material_selection_expert,
    process_library, sensor_library, sensor_expert, mechanism_library,
    brand_comparison, residual_stress_control,
    bom_generator, design_spec, report_generator, cad_integration,
    fixture_vision_robot, conveyor_safety, control_reference,
    quality_tools, pm_tools,
)
```

## 案头手册：《机械设计手册》第 6 版（成大先主编，5 卷 8512 页）

若本机备有扫描版 PDF，请通过环境变量 `NSA_HANDBOOK_DIR` 或 `--book-dir` 指定目录（无文本层，**表格与数字一律读渲染后的 PNG 页图，禁止相信整表 OCR**）：

```powershell
# 1) 查看 23 篇总表与 offset（离线可用）
python skills/ww-nsa-design/scripts/render_page.py --list

# 2) 按关键词定位篇号
python skills/ww-nsa-design/scripts/render_page.py --find 螺纹

# 3) 按书页渲染页图并自校验页眉（需设置 NSA_HANDBOOK_DIR 与 pdftoppm）
python skills/ww-nsa-design/scripts/render_page.py --book-page 7-419 --verify
```

## 七段流程

1. **需求。** 写清工件、尺寸、重量、节拍、精度、环境（温度/防爆/洁净）和接口；缺项直接问用户，不替用户猜。
2. **方案。** 先查 `design/knowledge/_index.md` 与 `engineering.mechanism_library`，比较 2–3 套传动与工位布局，再结合 `engineering.fixture_vision_robot` / `conveyor_safety` / `control_reference` 定框架。
3. **选型计算。** 用 `design_calc` 算缸径、电机转矩与惯量比、丝杆临界转速、导轨寿命、减速比、节拍、公差链和关键件强度；驱动复核跑 `drive_audit.audit_linear_drive`；标准件/材料/工艺/传感器选型结合 `engineering.*` 与《机械设计手册》页图核验。
4. **详细设计。** 确定定位基准、加工面、公差链（`tolerance_chain_expert`）和残余应力控制（`residual_stress_control`）。几何建模交给 `ww-solidworks-automation` 或 `ww-nx-automation`。
5. **装配。** 干涉检查交给当前 CAD 域技能，分开时应为 0。
6. **出图和 BOM。** 工程图交给 `ww-solidworks-automation` 或 `ww-autocad-automation`；清单与技术文档用 `engineering.bom_generator`、`report_generator`、`design_spec` 结构化输出。
7. **交付前。** 对照 `design/knowledge/07-DFM与失效案例/`、`11-工程图与电气安全/`，跑 `engineering.design_checker.DesignChecker.run_full_check` 与 `checklist_tolerance`。导出的 PDF / STEP 用 `delivery_gate.accept_new_file` 校验时间戳、头签名与重导哈希变化。

## 怎么算做成

- 输入单位写在结果旁边：力是 N，压力是 MPa，导程是 mm，质量是 kg。
- 关键复核式可追溯：缸径由 `F / (负载率 × 压力)` 向上取标准缸径；丝杆负载惯量是 `m (lead / 2π)²`（lead 换成米）；节拍同组取最大后再串联。
- `warnings` 逐条改方案，或写明接受理由。
- 厂家样本额定值与《机械设计手册》页图数据优先于初算估算值。

## 什么时候不用

- 用户直接说"画一个 100×80×20 的板"或"改一下这个装配"——跳过本技能，直接进 CAD 域技能。
- 只需写 PLC 程序——直接进 PLC 域技能。
