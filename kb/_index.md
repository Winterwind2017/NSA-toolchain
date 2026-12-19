# 非标自动化项目知识库总索引（KB Router）

> 本目录是当前项目的统一工程知识库，采用 **L1–L4 四层架构**，既供 Agent 渐进式检索，也供 `design_calc` / `engineering` / CAD 建模脚本直接读取结构化硬数据。

## 快速检索入口（首选，不盲翻目录）

```powershell
# 统一全文 + 型号/国标精确检索（毫秒级，零第三方依赖）
python kb/scripts/kb_search.py "椭圆封头"
python kb/scripts/kb_search.py "Ø50.5"
python kb/scripts/kb_search.py --std "GB/T 25198"
python kb/scripts/kb_search.py --layer L2 "G1/2"
python kb/scripts/kb_search.py --layer L4 "搅拌桨"

# 增改资料后重建索引并体检
python kb/scripts/kb_index.py
python kb/scripts/kb_validate.py
```

## 四层知识架构与路由

| 层级 | 定位 | 目录位置 | 数据特性与用法 |
|---|---|---|---|
| **L1 通用原理层** | 力学、机构、选型方法、DFM、公差、控制、FEA 通用知识 | `design/knowledge/`（20 专题 35 篇，索引见 `design/knowledge/_index.md`） | 软经验与原理指南，做方案前先读对应专题 |
| **L2 结构化硬数据层** | 国标规格表、型材截面、卫生级管阀、螺纹底孔、外购件尺寸卡 | `kb/02_standards_data/`（纯 JSON） | **机器可读硬数据**，建模/计算脚本可直接 `json.load` 读取，禁止手抄拍脑袋 |
| **L3 外部权威源索引** | 《机械设计手册》第 6 版页码锚点 + 可选本机参考索引 | `kb/03_references/` + `skills/ww-nsa-design/scripts/render_page.py` | 存路径与书页锚点（不复制大 PDF）；查国标精确表格必须渲染 PNG 页图读数 |
| **L4 案例与避坑库** | 通用专项审图清单与脱敏避坑错题本（用户可自行追加本机项目档案） | `kb/04_cases_and_lessons/` | 每次新设备设计/审核前对照检查，做完新项目后回写沉淀 |

## 资料入库与引用纪律

1. **硬数据标出处**：L2 JSON 每条记录必须带 `source`（国标号、厂商样本号、手册卷篇页或实测图纸号）和 `confidence`（`standard` / `vendor_catalog` / `measured_from_drawing`）。
2. **禁止信任扫描件整表 OCR**：引用《机械设计手册》数据必须经 `render_page.py` 渲染 PNG 页图目视核对。
3. **修改后必跑双命令**：新增或修改任何知识文件后，必须运行 `python kb/scripts/kb_index.py` 和 `python kb/scripts/kb_validate.py`。
