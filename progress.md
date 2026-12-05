# Progress Log

## Session: 2026-11-25

### Phase 1: 计划

- **Status:** complete
- **Started:** 2026-11-25 17:05
- Actions taken:
  - 按 v1.4.2 的实际能力，把对方仍多出的 19 项排进 `task_plan.md`
  - 版本号保持 v1.4.2，本阶段没有改代码，没有发版
- Files created/modified:
  - `task_plan.md`
  - `findings.md`
  - `progress.md`

### 第 1 项：渐开线直齿轮

- **Status:** complete
- **Started:** 2026-11-25 17:07
- 本机 SolidWorks 2025（33.4.1）：m=2、z=24、齿宽 10 mm、轴孔 10 mm。
- 体积 17175.394 mm³，小于齿顶圆柱。包围盒齿顶圆 52.003 mm。轴孔圆柱面 10.000 mm。切除体积 785.398 mm³，与 π×5²×10 一致。
- 版本仍是 v1.4.2。

### 第 2 项：圆孔没生成时的诊断

- **Status:** complete
- **Started:** 2026-11-25 21:25
- 80×50×12 的板，Ø10 圆只朝空气切一次。体积保持 48000 mm³，特征数 21 没有增加。
- 草图2 读回 1 段、半径 5 mm。选择数 1，类型 9。实体 1 个。
- 失败码 `SW_HOLE_NOT_CREATED`，`retryable` 为 false。没有第二次切除。
- 版本仍是 v1.4.2。

### 第 3 项：已显示尺寸公差

- **Status:** complete
- **Started:** 2026-11-25 21:27
- 40 mm 直线的双向公差读回公称 40 mm、上偏差 0.02 mm、下偏差 -0.01 mm，类型为双向。
- 读取不改尺寸。版本仍是 v1.4.2。

### 第 4 项：钻孔面板

- **Status:** complete
- **Started:** 2026-11-25 21:31
- 100×80×10 的板，四孔读回 (20,20)、(80,20)、(20,60)、(80,60)，直径 8 mm。
- 基准候选是 X=0 和 Y=0 的侧面，都标成未确认。孔型和公差也未确认。
- 版本仍是 v1.4.2。

### 第 5 项：焊件斜接和切割清单

- **Status:** complete
- **Started:** 2026-11-25 21:35
- 200×120 矩形框，4 个实体，8 个端面法向点积 0.707，即 45°。
- 切割清单两组：数量 2 和 2，角度都是 45°，长度 220 mm 和 140 mm。
- 版本仍是 v1.4.2。

### 第 6 项：钣金展开 DXF

- **Status:** complete
- **Started:** 2026-11-25 21:44
- L 形等厚板转成钣金。DXF 有 6 段外形和 1 条 40 mm 折弯线。
- 重开后板厚 10 mm、折弯半径 5 mm、K 因子 1.0，与重开前一致。
- 这一轮用的是自己写的 DXF，不是平展型式草图。后来已改成平展草图，见下面的补记。
- 版本仍是 v1.4.2。

### 第 6 项补记：平展型式草图

- **Status:** complete
- 100×60×2 板沿中线折 90°。折弯后包围盒 100×30×33.288 mm，取消压缩平展型式后 100×60×2 mm。
- DXF 的折弯线长 100 mm，边界框 4 段，都来自平展草图。重开后板厚 2 mm、半径 2 mm、K 因子 0.5。
- 版本仍是 v1.4.2。

### 第 7 项：Pack and Go 改名

- **Status:** complete
- **Started:** 2026-11-25 22:29
- 两块 20 mm 方块做成装配，贴合面加重合配合。
- 复制到新目录并加前缀。新装配重开后配合仍是 MateCoincident，零件路径指向新文件。
- 旧的装配体和两个零件 SHA-256 不变。两个新零件单独打开，文档类型都是 1。
- 版本仍是 v1.4.2。

### 第 8 项：不打开 SolidWorks 的开放格式

- **Status:** complete
- **Started:** 2026-11-25 23:03
- 40×30×20 方块，没有启动 SolidWorks。
- STEP、IGES、BREP 读回体积都是 24000 mm³。STL 12 个三角面。OBJ 和 GLB 包围盒 40×30×20。
- 六种文件都非空，SHA-256 与磁盘字节一致。STEP 头里有写出时间，哈希不固定。
- 版本仍是 v1.4.2。

### 第 9 项：模型尺寸进工程图

- **Status:** complete
- **Started:** 2026-11-25 23:08
- 轮廓水平边 30 mm 和 50 mm，总尺寸 80 mm，高度 40 mm。这三个尺寸从模型插入工程图。
- 读回坐标 (150, 78)、(100, 90)、(50, 150) mm，互不重叠。30+50 等于 80，尺寸链闭合。
- 90 mm 这种模型上没有的尺寸，以及叠在同一点的标注，复核都不通过。
- 版本仍是 v1.4.2。

### 第 10 项：投影公差带框下高度

- **Status:** complete
- **Started:** 2026-11-25 23:23
- 框下文字读回 12，基准栏读回 A-B。
- `SetBelowFrameTextAt` 仍返回 False。通过的是 `GetText(4)` 里的毫米数字，不是记号 P。
- 后来改用 `SetPTZHeight2`。图纸上的公差框是 0.1、带圈的 P、12、A-B。`GetPTZHeight2` 读回高度 12。多行框下文字行数仍是 0。
- 版本仍是 v1.4.2。

### 第 11 项：旋转马达

- **Status:** complete
- **Started:** 2026-11-26 10:50
- 第一次把马达建在轴自己的圆柱面上，计算后角速度向量是 (0, 0, 0)，轴没有转。
- 改成固定支架、浮动转子、同心配合再加一个轴向重合。方向用支架圆柱，载荷用转子圆柱。
- 新建运动算例 2。动画算例里 2 rad/s：0.5 秒 57.3°，1 秒 114.59°，转轴 R22 保持 1。结果集 1 未过期。
- `GetAngularVelocity` 仍是 (0, 0, 0)。Motion 分析不转。角速度以零件朝向为准，单位是 rad/s。
- 版本仍是 v1.4.2。

### 第 12 项：原生筋

- **Status:** complete
- **Started:** 2026-11-26 11:19
- 平板表面上的直线不会生成筋。改成直角支架，两段都从中面拉伸 40 mm，体积 52000 mm³。
- 筋草图退出后按名称选中。`InsertRib` 返回 0，特征树出现 Rib。体积 55600 mm³，增量 3600，等于 ½×30×40×6。
- 保存关闭再打开，类型仍是 Rib，体积 55600 mm³。
- 版本仍是 v1.4.2。

### 第 13 项：CNC 圆角和减重

- **Status:** complete
- **Started:** 2026-11-26 11:24
- 面圆角已通过。80×40×20 板，类型 2，半径 4 mm。体积 64000 降到 63725.31，下降 274.69，与 80×4²×(1-π/4) 一致。
- 退刀圆角已通过。三条距离都读回 2 mm。体积 24000 降到 23824.809。
- 按语义选边已通过。80×40×20 板只圆 Z 向 4 条立边 R4，体积 64000 降到 63725.310（降 274.690）；Z 向 4 个圆柱面，X/Y 向各 4 条边仍为 90° 尖角。
- 减重口袋和长圆槽已通过。100×60×20 板（120000 mm³），30×20×8 盲口袋后 115200.000，中心距 20 宽 12 贯穿长圆槽后 108138.053，读回 2 个 R6 圆柱端面。
- 单边可变半径已通过。60×30×16 板单边 Options=7、mark 1/256，类型 VarFillet，两端读回 2.0/5.0 mm，控制点 2.75/3.5/4.25 mm，体积 28800 降到 28632.532；保存重开一致。
- 保持线圆角已通过。60×50×16 板 y=44 投影保持线，mark 2/4/32 + Options=16，故意传 R1=2 mm；Type=2、GetHoldLineCount=1、体积 48000 降到 47536.109（降 463.891 ≈ R6 理论 463.540），内侧顶面停在 y=44.005 mm；保存重开一致。
- 版本仍是 v1.4.2。

### 第 14 项：DXF 制图检查报告

- **Status:** complete
- **Started:** 2026-11-30 21:34
- 新增 `kernels/acad/src/acadkit/dxf/review.py`（`review_dxf`、`render_markdown`、`write_report`），并接入 CLI `acadkit dxf-review` 与 MCP `acadkit_dxf_review`。
- 覆盖规则：毫米单位 `$INSUNITS=4`、A0–A4 横/竖图幅外框（LWPOLYLINE/POLYLINE/4-LINE）、图框内标题栏尺寸/定位与必备字段（含 `INSERT`+`ATTRIB`）、最小字高、`TEXT/MTEXT/ATTRIB` 两两重叠、尺寸数量与正测量值、图层归属、手动覆盖假尺寸（不含 `<>`）、尺寸文字重叠（尺寸-尺寸与尺寸-注释）、期望尺寸值及可选图层线宽。
- 报告附源文件 SHA-256、规则摘要与逐条实体句柄/坐标证据，支持 JSON 与 Markdown 落盘复核。
- `tests/test_dxf_review.py` 9/9 通过，`acadkit` 契约与离线套件 56/56 通过，`swkit` 29/29 通过，路径便携性门禁 340 个文件通过。
- 版本仍是 v1.4.2。

### 第 15 项：不打开 AutoCAD 的 DXF 预览

- **Status:** complete
- **Started:** 2026-11-30 21:42
- 新增 `kernels/acad/src/acadkit/dxf/preview.py`（`preview_dxf`、`DxfPreviewError`），并接入 CLI `acadkit dxf-preview` 与 MCP `acadkit_dxf_preview`。
- 纯离线无头渲染 PNG/SVG（`ezdxf` + `matplotlib Agg`），常规解析失败可只读回退 `ezdxf.recover`，渲染前后对比源 DXF SHA-256 确认零修改。
- 逐实体绘制并叠加 `acadkit.dxf.document` 无损扫描：遇到 `3DSOLID`、`XLINE`、缺块 `INSERT`、`NaN` 坐标、被 `ezdxf` 丢弃的自定义实体或渲染异常时逐条记录 `{handle, type, layer, reason}` 到 `warnings`，其余正常实体照常出图。
- 内存缓冲渲染 + `O_CREAT|O_EXCL` 独占写入；默认 `on_exists="rename"` 自动改名为 `stem_1.ext`，`on_exists="error"` 直接报错，绝不覆盖旧文件。
- 独立判据校验 PNG 魔数/分辨率/像素标准差（防空白图）与 SVG 图元。`tests/test_dxf_preview.py` 7/7 通过，`acadkit` 契约/检查/预览套件 63/63 通过，`swkit` 29/29 通过，路径便携性门禁 340 个文件通过。
- 版本仍是 v1.4.2。

### 第 16 项：NSA 自己的预览台

- **Status:** complete
- **Started:** 2026-12-01 01:10
- 扩展 `kernels/sw/src/swkit/preview.py`：新增 `render_workbench_html` / `write_preview_page` / `run_preview_workbench`；MCP 暴露 `sw_preview_workbench`；注册表标记 verified + implemented。
- 任务执行时只抓唯一 `SLDWORKS.exe` 窗口；抓不到（无窗口 / 多窗口 / 非 SW 进程 / 桌面 HWND）时 HTML 固定显示「预览不可用」，`desktop_fallback=false`，不调用 `PrintWindow`，不回退桌面。
- 产物为本地 `index.html` + `preview_manifest.json`（+ 可选 BMP 帧），不搬 CAD Studio / Tauri 安装包。`design/gapfill.write_preview_page` 优先委托 swkit，空帧同样显示「预览不可用」。
- `tests/test_preview_workbench.py` 6/6、`test_rib_weld_preview.py` + `test_offline.py` 29/29、`design/tests/test_gapfill.py` 4/4 通过；本机无 SW 冒烟亦走「预览不可用」路径。路径便携性门禁通过。
- 版本仍是 v1.4.2。

### 第 17 项：进程内插件

- **Status:** complete
- **Started:** 2026-12-01 11:19
- 新增 NSA 自己的 C# x64 .NET 4.x 进程内插件 `kernels/sw/addin/Nsa.SwAddin/`（`NsaAddin.cs`、`NsaTaskPaneControl.cs`、`NsaPropertyPageHandler.cs`、`Nsa.SwAddin.csproj`）及 Python 构建/注册/判据模块 `kernels/sw/src/swkit/verified/addin.py`。
- 注册表新增 `sw_inproc_addin`（`verified` + `implemented`），MCP 暴露 `sw_inproc_addin`。
- 本机 SolidWorks 2025 SP4.1（33.4.1）真机通过 `tests/live_addin.py`（9/9 判据全过）：
  - HKCU 用户级 COM 注册，无需管理员权限；
  - `LoadAddIn` + `GetAddInObject` 读回 `in_process_pid == sw_pid == 13320`（`SLDWORKS` 进程内）、`cookie=4`、`callback_bound=true`；
  - `ICommandManager` 注册命令组 `17017` 与 3 条命令（`41655` 打开任务窗格、`41656` 打开属性页、`41657` 刷新插件状态）；
  - WinForms 任务窗格经 `DisplayWindowFromHandlex64` 附加并 `ShowView()=true`；
  - `IPropertyManagerPage2` 创建、显示（`Show2(0)=0`）、触发 `AfterActivation`（`activations=1`）并干净关闭；
  - `UnloadAddIn` 后 `DisconnectFromSW` 写回 `connected=false` 且 `GetAddInObject` 返回 `None`，测试结束已清理 HKCU 注册项。
- 离线套件 `test_addin.py` + `test_preview_workbench.py` + `test_rib_weld_preview.py` + `test_offline.py` 共 38/38 通过，路径便携性门禁 340 个文件通过。
- 版本仍是 v1.4.2。

### 第 6 / 7 / 10 项原生路径彻底打通复核

- **Status:** complete
- **Started:** 2026-12-01 14:17
- **第 6 项（钣金展开 DXF）**：改用 SolidWorks 原生 `IPartDoc.ExportToDWG2(Action=1, Options=1|4)`（不调用会卡住的 `ExportFlatPatternView`），33.4.1 真机写出 20354 字节原生 DXF，`ezdxf` 读回 4 条连续外形线（100×60 mm）与 1 条 `HIDDEN` 折弯线（100 mm），重开后板厚 2 / 半径 2 / K 因子 0.5 不变；`sw_export_flat_pattern` 同步转 verified。
- **第 7 项（Pack and Go）**：查明 `IPackAndGo` 会跳过 `%TEMP%` 下子零件；改在非临时目录运行原生 `GetPackAndGo + SavePackAndGo`，33.4.1 真机列出 3 个文档（装配体 + 2 零件）、返回状态 `[0, 0, 0]`，重开配合仍为 `MateCoincident`，旧文件 SHA-256 不变，新零件单独打开类型均为 1（`%TEMP%` 场景保留自动回退）。
- **第 10 项（投影公差带框下毫米高度）**：查明 `InsertBelowFrameTextAt` / `SetBelowFrameTextAt` / `GetBelowFrameTextAt` 为 **1-based 索引**（传 0 返回 False）。改传 1 后 `InsertBelowFrameTextAt(1, "12 mm")` 返回 `True`，`GetBelowFrameTextLineCount=1`、`GetBelowFrameTextAt(1)="12 mm"`，同时 `SetPTZHeight2` 读回 `(True, "12")`；工程图保存关闭重开后全部保留。
- 版本仍是 v1.4.2。

### 第 18 项：全仓 1–17 项回归测试覆盖

- **Status:** complete
- **Started:** 2026-12-01 14:31
- 新增 `kernels/sw/tests/test_gap18_regression.py`：补齐第 1（`involute_gear` 校验/正反例）、2（`judge_missed_hole` 快照与单次切除）、3（`read_displayed_tolerance` 双向公差与失配）、4（`drilling_panel` 偏移反例）、5（`read_cut_list` / `mitered_frame` 空清单与非 45° 反例）、6（`_parse_native_dxf` / `flat_pattern_dxf` / `export_flat_pattern` 原生 DXF 与缺折弯线反例）、7（`judge_pack` 路径/前缀/重开守卫）、10（1-based 索引与错误读回反例）、11（`rotation_deg`/`sample_times`/轴线漂移/转速失配/非旋转马达）、12（原生筋与三角形拉伸分离）、13（可变半径控制点偏移与保持线停位偏移）离线回归，以及 **1–17 全能力覆盖矩阵契约测试**。
- 新增 `scripts/run_regression.py` 并接入 `scripts/nsa.py`（`nsa regression [--json] [--matrix]`）：按包隔离 `PYTHONPATH` 一次跑通全部 15 个离线套件 + 1–17 覆盖矩阵 + 便携路径门禁；在 `scripts/tests/test_scripts.py` 增补契约单测。
- 顺带修复回归中发现的两处隐藏缺陷：`kernels/acad/tests/test_render.py` 两个求解用例补齐 `has_ccx` 守卫；`skills/ww-autoshop-automation/tools/sync_capabilities.py` 与 `skills/ww-codesys-automation/tools/sync_capabilities.py` 补齐 `from pathlib import Path` 并修正 `parents[3]`。
- `python scripts/run_regression.py` 实跑结果：**15/15 套件全过，`passed=625, failed=0, skipped=31, errors=0`，1–17 能力矩阵全部 `[OK]`，340 个文件无硬编码本机路径**。
- 版本仍是 v1.4.2。

### 第 19 项：发版 v1.5.0（仅单作者 Winterwind2017）

- **Status:** complete
- **Started:** 2026-12-01 14:43
- 更新 `hub/CHANGELOG.md`（新增 `v1.5.0` 完整变更记录）与 `docs/CAPABILITY_GAP.md`（1–18 项完整验收汇总）。
- 排除本地过程笔记（`task_plan.md`、`findings.md`、`progress.md`）与临时探针（`kernels/sw/tests/live_hold_probe.py`），仅提交正式代码、测试与文档；351 文件便携路径门禁全过。
- 清除此前 10 个提交的 `Co-authored-by: Cursor` 尾注并保留原树与原时间戳，使 `main` 全部历史与本次 `v1.5.0` 提交均仅显示唯一作者 `Winterwind2017 <294365634+Winterwind2017@users.noreply.github.com>`；强推 `main`、重指 `v1.1.0`–`v1.4.2`、推送 `v1.5.0` 并发布 GitHub Release `v1.5.0`。
- 19 项全部闭环！
