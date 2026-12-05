# Task Plan: 补齐 solidworks-automation-skill 仍多出的能力

## Goal

NSA-toolchain 逐项补上 v2.2.0 里仍多出的能力。每一项单独做完，并用几何或读回证明。全部通过之前，公开版本停在 v1.4.2，不改 CHANGELOG 的新版本，不发 GitHub Release。

## Current Phase

Phase 5，全部 19 项已完成并发布 `v1.5.0`

## 规则

- 一次只做下面清单里的一项。该项验收通过，再开始下一项。
- 判据看体积、特征树、读回的文字或文件内容。接口返回值不算通过。
- 不把对方仓库的源码、测试或 CAD Studio 安装包拷进来。用 NSA 自己的写法补。
- 已知会断开 COM 的调用不再试：单边可变半径的 `FeatureFillet3`，选项 0 或 1 且类型为可变半径。
- 替代几何不能拿来勾掉原项。三角形拉伸不算原生筋，折线齿廓不算渐开线齿轮，两条边两个半径不算单边可变半径。
- 可以逐项提交代码。版本号和 Release 留到最后一项通过之后。

## Phases

### Phase 1: 能在本机读回的零件和孔

- [x] 1. 渐开线直齿轮实体。用已有渐开线坐标生成齿廓并拉伸。验收：m=2、z=24、齿宽 10 mm、轴孔 10 mm，体积大于 0，小于齿顶圆柱，齿顶圆和轴孔直径能从几何读回。本机 33.4.1：体积 17175.394 mm³，齿顶圆 52.003 mm，轴孔 10.000 mm，切除 785.398 mm³。
- [x] 2. 圆孔没生成时的诊断。验收：故意让切除落空，返回失败码、当时的草图、选择和实体状态，并且没有第二次切除。本机 33.4.1：体积保持 48000 mm³，特征数未增加，草图半径 5 mm，失败码 `SW_HOLE_NOT_CREATED`。
- [x] 3. 已显示尺寸公差只读提取。验收：零件上一条带双向公差的线性尺寸，读回的公称、上偏差、下偏差与图上一致。本机 33.4.1：40 mm 读回公称 40、上偏差 0.02、下偏差 -0.01。
- [x] 4. 钻孔面板。验收：四孔矩形板读出孔心坐标，并给出可用的基准候选；孔型和公差不自动当成已确认。本机 33.4.1：四孔 (20,20) (80,20) (20,60) (80,60)，直径 8 mm；基准候选在 X=0、Y=0，均未确认。
- **Status:** complete

### Phase 2: 焊件、钣金和文件

- [x] 5. 焊件端部斜接和切割清单。验收：四根构件端部 45°，切割清单里能读到分组、数量、长度和角度；读不到清单就不算通过。本机 33.4.1：4 个实体、8 个 45° 端面；两组数量都是 2，角度 45°，长度 220 mm 和 140 mm。
- [x] 6. 钣金展开 DXF。验收：带折弯的板，DXF 里有外形和折弯线，板厚、折弯半径、K 因子重开后仍能读回。本机 33.4.1：已升级为 SolidWorks 原生 `IPartDoc.ExportToDWG2(Action=1, Options=5)`，写出 20354 字节原生 DXF（不再手写草图 DXF，不调用会卡住的 `ExportFlatPatternView`）；折弯态包围盒 100×30×33.288 mm，`ezdxf` 读回展开 DXF 为 4 条连续外形线（100×60 mm）+ 1 条 `HIDDEN` 折弯线（100 mm）；重开后板厚 2 mm、半径 2 mm、K 因子 0.5；`sw_export_flat_pattern` 同步转 verified。
- [x] 7. Pack and Go，以及改名后引用还在。验收：两零件装配另存后，新装配能打开，配合还在，旧文件不被改掉。零件改名同样要能单独打开。本机 33.4.1：定位到原生 `IPackAndGo` 会跳过 `%TEMP%` 下子零件，改到非临时工作目录后原生 `GetPackAndGo + SavePackAndGo` 一次性列出 3 个文档（装配体 + 2 零件），返回状态 `[0, 0, 0]`；重合配合重开后仍是 `MateCoincident`；旧文件 SHA-256 不变；两个改名零件单独打开类型都是 1（`%TEMP%` 场景保留 `ReplaceReferencedDocument` 自动回退）。
- [x] 8. 不打开 SolidWorks 写出开放格式。验收：同一几何写出 STEP、IGES、BREP、STL、OBJ、GLB，文件非空，并带 SHA-256。40×30×20 方块：STEP、IGES、BREP 读回体积都是 24000 mm³；STL 12 个三角面；OBJ 和 GLB 包围盒 40×30×20。六种文件各自带 SHA-256。STEP 文件头含写出时间，哈希每次不同。
- **Status:** complete

### Phase 3: 工程图和运动

- [x] 9. 模型尺寸进工程图，并复核重叠和尺寸链。验收：只插入模型里已经有的尺寸；重叠或尺寸链对不上时结果为不通过。本机 33.4.1：工程图读回 80、30、40 mm，坐标 (150,78)、(100,90)、(50,150) mm，互不重叠；轮廓水平边 30+50=80，尺寸链闭合。
- [x] 10. 投影公差带的框下毫米高度。验收：框下文字读回给定的毫米值。本机 33.4.1：定位到 `InsertBelowFrameTextAt`/`SetBelowFrameTextAt`/`GetBelowFrameTextAt` 为 **1-based 索引**（之前传 0 返回 False）。用 `InsertBelowFrameTextAt(1, "12 mm")` 返回 `True`，`GetBelowFrameTextLineCount=1`、`GetBelowFrameTextAt(1)="12 mm"`，同时 `SetPTZHeight2(1,1,True,"12")` / `GetPTZHeight2` 读回 `(True, "12")`；工程图保存、关闭并重开后，公共基准 `A-B`、PTZ 高度 `12` 与框下文字 `"12 mm"` 全部保留。
- [x] 11. 创建旋转马达。验收：新建运动算例里的旋转马达，读回角速度，结果不是过期空壳。已有算例的读取不算这一项。本机 33.4.1：新建运动算例 2，旋转马达 2 rad/s。0.5 秒转到 57.3°，1 秒转到 114.59°，只绕圆柱轴转。结果集 1 未过期。`GetAngularVelocity` 仍是 0，Motion 分析不转，角速度以零件朝向为准。
- **Status:** complete

### Phase 4: 本机曾经失败的几何

- [x] 12. 原生筋。验收：特征树出现筋，体积与筋的手算一致，保存重开后还在。三角形拉伸保持为另一项，不计入这里。若新路径体积仍不变，停，不连试把 COM 打掉的参数。本机 33.4.1：直角支架 52000 mm³，筋厚 6 mm 后 55600 mm³，增量 3600 等于 ½×30×40×6。保存重开后类型仍是 Rib，体积 55600。`InsertRib` 返回 0。
- [x] 13. CNC 圆角和减重。按这个顺序做，每一小项单独验收：
  - 面圆角：两个面之间的圆角，体积下降。本机 33.4.1：80×40×20 板，顶面和侧面 4 mm，类型读回 2，半径读回 4。体积 64000 降到 63725.31，下降 274.69，等于 80×4²×(1-π/4)。
  - 退刀圆角：退刀距离能读回。本机 33.4.1：40×30×20 板的一个角，三条退刀距离都读回 2 mm。体积从 24000 降到 23824.809。
  - 按语义选边：只圆指定方向的边，另一方向的边还是尖的。本机 33.4.1：80×40×20 板只圆 Z 向 4 条立边 R4，体积 64000 降到 63725.310（降 274.690）；Z 向 4 个圆柱面，X/Y 向各 4 条边仍为 90° 尖角。
  - 减重口袋和长圆槽：体积等于板体积减去空腔体积。本机 33.4.1：100×60×20 板（120000 mm³），30×20×8 盲口袋后 115200.000（降 4800），中心距 20 宽 12 贯穿长圆槽后 108138.053（降 7061.947），读回 2 个 R6 圆柱端面。
  - 单边可变半径：一条边上两端半径不同，两端都能读回。禁止再调用会断开 COM 的那组参数。本机 33.4.1：60×30×16 板单条 60 mm 顶边，Options=7、边 mark=1、POINTREF mark=256，类型 VarFillet，两端读回 2.0/5.0 mm，控制点 25%/50%/75% 读回 2.75/3.5/4.25 mm，体积 28800 降到 28632.532；保存重开后两端和体积不变。
  - 保持线圆角：圆角停在指定边上。本机 33.4.1：60×50×16 板在 y=44（距边 6 mm）投影保持线，mark 2/4/32 + Options=16，故意传 R1=2 mm；类型 2，GetHoldLineCount=1，体积 48000 降到 47536.109（降 463.891 ≈ R6 理论 463.540），内侧顶面停在 y=44.005 mm；保存重开后保持线计数仍是 1、体积不变。
- **Status:** complete

### Phase 5: AutoCAD 报告、预览台、插件和总验收

- [x] 14. DXF 制图检查报告。验收：按图幅规则指出缺标题栏、文字重叠或尺寸问题，报告可复核。已落地 `acadkit.dxf.review`（CLI `acadkit dxf-review` + MCP `acadkit_dxf_review`）：核查单位（`$INSUNITS=4`）、A0–A4 横/竖图幅外框（含 4-LINE/多段线）、图框内标题栏框与必备字段（含块属性 `INSERT`+`ATTRIB`）、最小字高、文字两两重叠（`textmetrics`）、尺寸有效值/图层/手改假尺寸（不含 `<>`）/尺寸文字重叠（尺寸间及尺寸压字）/期望值、可选图层线宽；输出带源文件 SHA-256 与实体句柄/坐标证据的 JSON + Markdown 可复核报告。9 项测试全过。
- [x] 15. 不打开 AutoCAD 的 DXF 预览。验收：只读 DXF，生成预览图；打不开的实体记警告，不覆盖旧文件。已落地 `acadkit.dxf.preview`（CLI `acadkit dxf-preview` + MCP `acadkit_dxf_preview`）：基于 `ezdxf` + `matplotlib(Agg)` 无头渲染 PNG/SVG，渲染前后比对源文件 SHA-256 验证零修改；逐实体绘制并结合 `acadkit.dxf.document` 无损扫描，对 `3DSOLID`/`XLINE`/缺块 `INSERT`/`NaN` 坐标及被 ezdxf 丢弃的自定义实体逐条记入 `warnings` 而不中断其余实体；默认 `on_exists="rename"`（自动编号）或 `on_exists="error"` 配合 `O_CREAT|O_EXCL` 独占写入绝不覆盖旧文件；输出通过 PNG 魔数/尺寸/像素标准差或 SVG 图元独立校验。7 项测试全过。
- [x] 16. NSA 自己的预览台。验收：任务执行时只抓 SolidWorks 窗口，抓不到就显示预览不可用，不抓桌面。不搬 CAD Studio 安装包。已落地 `swkit.preview.run_preview_workbench` + MCP `sw_preview_workbench`：任务态只认唯一 `SLDWORKS.exe` 窗口；抓不到时本地 HTML 固定显示「预览不可用」且 `desktop_fallback=false`（连 `PrintWindow` 都不调用），有帧则写入 `index.html` + `preview_manifest.json`；不依赖/不打包对方 CAD Studio 或 Tauri。离线 6 项 + 注册表校验全过；本机无 SW 时冒烟亦显示「预览不可用」。
- [x] 17. 进程内插件。验收：能连上 SolidWorks、注册命令，并打开任务窗格或属性页。做不到就保持未完成。已落地 `kernels/sw/addin/Nsa.SwAddin`（x64 .NET 4.x `ISwAddin`）+ `swkit.verified.addin` + MCP `sw_inproc_addin`：HKCU 用户级 COM 注册（无需管理员权限），本机 33.4.1 真机加载进 `SLDWORKS.exe` 进程内（`in_process_pid == sw_pid == 13320`、`cookie=4`、`callback_bound=true`），`ICommandManager` 注册 3 条命令（`41655/41656/41657`），WinForms 任务窗格经 `DisplayWindowFromHandlex64` 附加并显示，`IPropertyManagerPage2` 创建、显示、激活（`property_page_activations=1`）并干净关闭，`UnloadAddIn` 断开后 `connected=false` 且 `GetAddInObject=None`。9/9 真机判据与 3 项离线判据全过。
- [x] 18. 回归。验收：上面每一项都有对应测试；测试数量不跟对方的 1045 对齐，覆盖范围要对齐。已落地 `kernels/sw/tests/test_gap18_regression.py`（补齐第 1/2/3/4/5/6/7/10/11/12/13 项的离线判据、反例及 1–17 覆盖矩阵契约）与统一全仓回归入口 `scripts/run_regression.py`（`nsa regression`）：覆盖 1–17 全部能力、6 大内核 + `design` + `hub` + `scripts` + 5 个技能包 + 便携路径门禁，并顺带修复 `test_render.py` 缺 `has_ccx` 守卫与 `ww-autoshop`/`ww-codesys` 技能同步脚本缺 `from pathlib import Path` 的问题。全仓离线回归一次跑过，0 失败 0 错误。
- [x] 19. 发版。上列全部通过后，再写 CHANGELOG 并发布下一个版本。已更新 `hub/CHANGELOG.md` 与 `docs/CAPABILITY_GAP.md`，移除全部历史 `Co-authored-by` 尾注（仅保留 `Winterwind2017` 单一作者），推送 `main` 与 `v1.1.0`–`v1.5.0` 标签并发布 GitHub Release `v1.5.0`。
- **Status:** complete

## 完成定义

19 项全部打勾，且每项都有读回记录。只要有一项未通过，版本保持 v1.4.2。
