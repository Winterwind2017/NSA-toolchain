# 能力缺口验收汇总（v1.5.0）

本机 SolidWorks 2025 SP4.1（版本号 `33.4.1`），全部 18 项能力与回归均已打通并通过读回/几何判据验收。

| 编号 | 能力项 | 实现位置 / 工具名 | 验收结果与读回证据 |
|---|---|---|---|
| 1 | 渐开线直齿轮实体 | `sw_involute_gear` / `design_calc.gear` | m=2、z=24、齿宽 10、轴孔 10：体积 17175.394 mm³，齿顶圆 52.003 mm，轴孔 10.000 mm，孔切 785.398 mm³ |
| 2 | 圆孔未生成诊断 | `sw_hole_miss` / `swkit.verified.cuts` | 切除落空体积保持 48000 mm³、特征数不变、无二次切除，返回 `SW_HOLE_NOT_CREATED` 与草图/选择/实体快照 |
| 3 | 已显示尺寸公差只读提取 | `sw_dimension_tolerance` | 40 +0.02/-0.01 mm 双向线性公差读回一致，只读不改图 |
| 4 | 钻孔面板 | `sw_drilling_panel` | 四孔 (20,20)/(80,20)/(20,60)/(80,60) Ø8 与 X=0/Y=0 基准候选读回；孔型、公差与基准均保持未确认 |
| 5 | 焊件 45° 斜接与切割清单 | `sw_mitered_frame` / `sw_weldment_cut_list` | 4 实体 8 个 45° 端面；切割清单两组数量均 2，角度 45°，长度 220 / 140 mm |
| 6 | 钣金原生展开 DXF | `sw_flat_pattern_dxf` / `sw_export_flat_pattern` | 原生 `IPartDoc.ExportToDWG2(Action=1, Options=1\|4)` 写出 20354 B DXF，`ezdxf` 读回 4 条外形线（100×60）+ 1 条 `HIDDEN` 折弯线（100 mm）；重开后板厚 2 / 半径 2 / K 因子 0.5 不变 |
| 7 | 原生 Pack and Go 与改名引用 | `sw_pack_and_go` | 非临时目录原生 `GetPackAndGo + SavePackAndGo` 写出 3 文档（`statuses=[0,0,0]`），重开配合 `MateCoincident` 保留，旧文件 SHA-256 不变，改名零件单独打开类型均为 1 |
| 8 | 无 SolidWorks 六种开放格式 | `acadkit.brep.open_formats` | 40×30×20 方块离线写出 STEP/IGES/BREP/STL/OBJ/GLB + SHA-256，体积 24000 mm³ / 12 三角面 / 包围盒 40×30×20 全过 |
| 9 | 模型尺寸进工程图复核 | `sw_model_dimensions` | 只插入模型已有尺寸（80/30/40 mm），坐标无重叠，30+50=80 尺寸链闭合 |
| 10 | 投影公差带框下毫米高度 | `sw_projected_zone` | `SetPTZHeight2` 读回 `(True, "12")`，1-based `InsertBelowFrameTextAt(1, "12 mm")` 写入并读回 `"12 mm"`；保存关闭重开后公共基准 `A-B`、PTZ 12 与框下文字全部保留 |
| 11 | 新建运动算例旋转马达 | `sw_rotary_motor` | 新建运动算例 2 rad/s，0.5 s 转 57.3°、1.0 s 转 114.59°，转轴 R22=1，结果集未过期 |
| 12 | 原生筋 | `sw_rib`（另有 `sw_triangular_rib`） | 直角支架 52000→55600 mm³（增量 3600 = ½×30×40×6），重开特征类型仍为 `Rib`、体积不变 |
| 13 | CNC 圆角与减重（6 小项） | `sw_face_fillet` / `sw_setback_fillet` / `sw_semantic_fillet` / `sw_pocket_slot` / `sw_variable_fillet` / `sw_hold_line_fillet` | 面圆角、退刀圆角、语义选边、减重口袋与长圆槽、单边可变半径（Options=7，两端 2/5 mm 及三控制点读回重开不变）、保持线圆角（mark 2/4/32 + Options=16，停位 y=44.005 mm 重开不变）全部真机通过 |
| 14 | DXF 制图检查报告 | `acadkit.dxf.review` / `acadkit_dxf_review` | 核查单位、A0–A4 图框、标题栏、字高、重叠、尺寸与假尺寸，输出带 SHA-256 与句柄证据的 JSON + Markdown 报告 |
| 15 | 无 AutoCAD 的 DXF 预览 | `acadkit.dxf.preview` / `acadkit_dxf_preview` | 只读无头渲染 PNG/SVG，不改源文件、独占写入不覆盖旧文件，异常实体逐条记警告 |
| 16 | NSA 窗口预览台 | `swkit.preview.run_preview_workbench` / `sw_preview_workbench` | 任务态仅抓唯一 `SLDWORKS.exe` 窗口，抓不到固定显示「预览不可用」且绝不抓桌面 |
| 17 | SolidWorks 进程内插件 | `Nsa.SwAddin` / `sw_inproc_addin` | HKCU 免管理员注册，进程内加载（`in_process_pid == sw_pid`），`ICommandManager` 3 条命令、任务窗格、属性页激活关闭与 `UnloadAddIn` 干净卸载全部通过 |
| 18 | 1–17 项全仓回归 | `test_gap18_regression.py` / `scripts/run_regression.py`（`nsa regression`） | 17/17 覆盖矩阵 + 15/15 离线套件（625 passed, 0 failed, 0 errors）+ 340 文件便携路径门禁全过 |

既有基础验证项同步保持有效：弹簧实体（`sw_spring`，669.83 mm³）、整圆圆角（`sw_full_round`，48000→44566.37 mm³）、双边双半径圆角（`sw_fillet_two_radii`）、三角形拉伸筋（`sw_triangular_rib`，12000 mm³）。
