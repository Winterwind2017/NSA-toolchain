# Findings & Decisions

## Requirements

- 对照 solidworks-automation-skill v2.2.0，把 NSA-toolchain 还没有的能力一项一项补上。
- 全部补齐之前不更新版本号。当前公开版本是 v1.4.2。
- 通过标准沿用 NSA：几何或读回，不看接口返回值。
- 不复制对方源码、测试套件和 CAD Studio 安装包。

## Research Findings

- 对方仓库最后推送是 2026-11-22，发布版 v2.2.0。真机记录主要在 SolidWorks 2026。NSA 本机是 SolidWorks 2025，版本号 33.4.1。
- 已经补上、不再列入计划：整圆圆角、弹簧实体、近似链轮、两条边两个半径、公共基准 `A-B`、投影带记号 `P`、窗口 BMP、结构构件换规格、螺纹孔、等半径圆角、配置创建和激活、基体法兰。
- 原生筋：直角支架中面草图从 (10, 40) 到 (50, 10)，厚度 6 mm。支架体积 52000 mm³，加筋后 55600 mm³，增量等于 ½×30×40×6。特征类型是 Rib。保存重开后类型和体积不变。`InsertRib` 的返回值是 0。草图要先退出，再按名称选中；选线段不会生成筋。三角形拉伸仍是另一项。
- 面圆角：80×40×20 的板，顶面和 +Y 侧面。类型读回 2，半径读回 4 mm。体积从 64000 mm³ 降到 63725.31 mm³，下降 274.69 mm³，等于边长 80 乘以 4²×(1-π/4)。
- 退刀圆角：40×30×20 板的一个角，三条边和角点一起选。`GetSetbackVertexDistance` 读回 2 mm、2 mm、2 mm。体积从 24000 mm³ 降到 23824.809 mm³。调用用选项 35、圆角类型 0，没有用会断开 COM 的可变半径参数。
- 按语义选边：80×40×20 板按直线方向过滤只选 Z 向 4 条立边，R4 后体积 64000 → 63725.310 mm³（降 274.690）。Z 向 4 个圆柱面，X/Y 向各 4 条直边相邻两平面法向垂直，保持 90° 尖角。
- 减重口袋和长圆槽：100×60×20 板（120000 mm³），30×20×8 盲口袋后 115200.000 mm³（降 4800.0），`CreateSketchSlot` 中心距 20 宽 12 贯穿长圆槽后 108138.053 mm³（降 7061.947），读回 2 个 R6 圆柱端面。
- 单边可变半径：`FeatureFillet3` 用 `Options=7`（`1+2+4`）、单边 `mark=1`、中间 `POINTREF` 用 `mark=256`，不碰会断 COM 的 `Options=0/1`。60×30×16 板单条 60 mm 顶边生成 `VarFillet`，`AccessSelections` + `GetRadius` 读回两端 2.0/5.0 mm，控制点 25%/50%/75% 读回 2.75/3.5/4.25 mm，体积 28800 → 28632.532 mm³；保存重开后一致。
- 保持线圆角：`InsertSplitLineProject` 在顶面 y=44（距边 6 mm）投影保持线，面组 mark 2/4、保持线边 mark **32**（不是 8）、`FeatureFillet3(Options=16, Ftyp=2)`。故意传 `R1=2 mm`，结果 `Type=2`、`GetHoldLineCount=1`、体积 48000 → 47536.109 mm³（降 463.891 ≈ R6 理论 463.540），内侧顶面停在 y=44.005 mm；保存重开后保持线计数仍是 1、体积不变。不需要调用会崩溃的 `ISetHoldLines`。
- 单边可变半径：`FeatureFillet3` 选项 0 或 1、类型为可变半径时，COM 断开。不要再走这条调用。
- 框下多行文字 `InsertBelowFrameTextAt` / `SetBelowFrameTextAt` / `GetBelowFrameTextAt` 为 **1-based 索引**（先前传 0 导致返回 False、行数 0）。本机 33.4.1 改传索引 1：`InsertBelowFrameTextAt(1, "12 mm")` 返回 `True`，`GetBelowFrameTextLineCount()=1`、`GetBelowFrameTextAt(1)="12 mm"`；同时 `SetPTZHeight2(1,1,True,"12")` / `GetPTZHeight2` 读回 `(True, "12")`；工程图保存、关闭并重开后全部保留。
- 钣金展开 DXF 已从手写草图升级为 SolidWorks 原生 `IPartDoc.ExportToDWG2(target, saved_part_path, Action=1, ExportToSingleFile=True, Alignment=None, False, False, SheetMetalOptions=1|4, Views=None)`。本机 33.4.1 写出 20354 字节原生 DXF，`ezdxf` 读回 4 条连续外形线（100×60 mm）与 1 条 `HIDDEN` 折弯线（100 mm）；折弯态包围盒 100×30×33.288 mm，重开后板厚 2 mm、半径 2 mm、K 因子 0.5；`sw_export_flat_pattern` 同步验证通过。仍不调用会卡住的 `ExportFlatPatternView`。
- 旋转马达做在新建的运动算例里。静止圆柱固定，转子浮动，同心后再加一个轴向重合。动画算例里 `ConstantSpeedMotor(2)` 是 2 rad/s：0.5 秒转到 57.3°，1 秒转到 114.59°，转轴 R22 保持 1。结果集 1 未过期。`GetAngularVelocity` 仍返回 (0, 0, 0)。把算例改成 Motion 分析后零件不转。已有算例的读取不算。
- 焊件切割清单：没有清单特征时结果为空，当前未验证。
- 运动：已有算例仍用结果集 4 读速度。新建算例的旋转马达用动画类型，角速度从零件朝向读回，单位是 rad/s，不是 RPM。
- 渐开线直齿轮已在本机做成。草图推理会把靠近坐标轴的齿廓吸走，画样条前要关掉。折线齿廓工具 `sw_spur_gear` 还在，不代替这一项。
- 圆孔朝空气切一次时体积不变，特征不增加。失败码是 `SW_HOLE_NOT_CREATED`，不反向再切。
- 线性尺寸公差：`GetToleranceValues` 在 pywin32 下是属性，返回的是米。双向类型值是 2。40 mm、+0.02、-0.01 已读回。
- 四孔板的孔心用圆柱面包围盒中心。侧面法向给出基准候选，确认标志保持 false。
- 结构构件角部类型 1 是 45° 斜接。切割清单在实体文件夹里，`UpdateCutList` 之后用 `Get5` 读已解析的长度、角度和数量。
- `InsertBends` 后能读到板厚、折弯半径和 K 因子。平展型式里的折弯线草图没有线段。折弯线长度用实体沿折弯方向的边。`ExportFlatPatternView` 在平展型式报错时会卡住，不调用它。
- 改名预览和文件新旧检查已有离线函数。它们不改 SolidWorks 引用，也不能代替 Pack and Go。
- Pack and Go 根因已彻底定位：SolidWorks 2025 原生 `IPackAndGo` 会主动过滤位于 Windows `%TEMP%`（`AppData\Local\Temp`）下的子零件，先前测试把装配体建在 `tempfile.mkdtemp()` 里导致 `GetDocumentNamesCount` 只有 1。把装配体放在非临时目录后，原生 `GetPackAndGo` + `SetSaveToName2(True, dest)` + `AddPrefix` + `FlattenToSingleFolder=True` + `SavePackAndGo` 一次性列出 3 个文档（装配体 + 2 零件），返回状态 `[0, 0, 0]`，重开配合仍是 `MateCoincident`，旧文件 SHA-256 不变，改名零件单独打开类型为 1。`%TEMP%` 场景仍保留 `ReplaceReferencedDocument` 自动回退并在 `detail["engine"]` 如实标注。
- 不打开 SolidWorks 时，同一 40×30×20 方块可以写成 STEP、IGES、BREP、STL、OBJ、GLB。STEP、IGES、BREP 读回体积都是 24000 mm³。STL 有 12 个三角面。OBJ 和 GLB 的包围盒是 40×30×20。每个文件都带自己的 SHA-256。STEP 文件头含写出时间，所以哈希每次不同。
- 工程图只插入模型里已有的尺寸。本机读回 80、30、40 mm，三处坐标不重叠。轮廓水平边是 30 和 50，和总尺寸 80 对得上。标注重叠或链对不上时结果不通过。`AddDimension2` 会留下尺寸属性页，这条路径不用它。
- DXF 制图检查报告（离线，不依赖 AutoCAD）：基于 `ezdxf` 与 `acadkit.textmetrics` 实现 `acadkit.dxf.review.review_dxf`，展开可见 `INSERT` 虚拟实体与 `ATTRIB`，同时识别多段线与 4 条 `LINE` 构成的图框/标题栏；手改假尺寸用 `bool(raw_text) and ("<>" not in raw_text)` 判定，既抓住硬编码假尺寸又不误伤 `%%c<>` 这类关联前缀标注；尺寸文字重叠利用渲染后的 `text_midpoint` 与 `dimstyle.dimtxt` 估算包围盒，同时捕捉尺寸间撞车和尺寸压注释。报告带源文件 SHA-256 及逐条句柄/坐标证据，提供 JSON + Markdown 输出、CLI `acadkit dxf-review` 和 MCP `acadkit_dxf_review`。
- 不打开 AutoCAD 的 DXF 预览（离线只读）：基于 `ezdxf` + `matplotlib(Agg)` 实现 `acadkit.dxf.preview.preview_dxf`，输出 PNG 或 SVG。仅调用 `Frontend.draw_entities` 会静默跳过 `3DSOLID` 且不更新坐标范围，必须逐实体调用 `Frontend.draw_entity` 并在末尾调用 `backend.finalize()`；未知自定义实体会被 `ezdxf` 静默丢弃，额外用 `acadkit.dxf.document.read` 无损扫描比对句柄，确保所有打不开的实体（`3DSOLID`、`XLINE`、缺块 `INSERT`、`NaN` 坐标、自定义未知实体、绘制异常）全部记入 `warnings`。输出先写入内存缓冲再通过 `O_CREAT|O_EXCL` 独占落盘，支持 `on_exists="rename"`（默认自动编号）和 `on_exists="error"`，绝不覆盖旧文件，并校验源 DXF 前后 SHA-256 不变及 PNG 像素标准差非空白。
- NSA 自己的预览台：在已验证的 `choose_window` / `PrintWindow` 之上增加任务态 `run_preview_workbench`。窗口过滤仍要求唯一 `SLDWORKS.exe` 且标题含 SOLIDWORKS；零个、多个、桌面 HWND、其他进程一律拒绝。拒绝时**不调用** `PrintWindow`，直接写本地 HTML「预览不可用」与 `preview_manifest.json`（`desktop_fallback=false`）。成功时展示窗口 BMP 帧。这是本地 HTML 预览台，不是对方 CAD Studio / Tauri 安装包。HTML 模板若用 `%` 拼 CSS，`max-width:100%` 必须写成 `100%%`。
- 进程内插件（SolidWorks 2025 SP4.1 / `33.4.1` 真机实测）：
  - 用本机自带的 `Framework64\v4.0.30319\csc.exe` 离线编译 x64 `Nsa.SwAddin.dll`（实现 `ISwAddin` + `IPropertyManagerPage2Handler9` + WinForms `UserControl`，无 NuGet 依赖）；同时附 `.csproj`。
  - **无需管理员权限**：在 `HKCU\Software\Classes\CLSID\{GUID}\InprocServer32`（`mscoree.dll` + `CodeBase` + `Assembly` + `RuntimeVersion=v4.0.30319`）与 `HKCU\Software\SolidWorks\AddIns\{GUID}` 注册，即可由 `ISldWorks.LoadAddIn(dll_path)` 真正在 `SLDWORKS.exe` 进程内加载。
  - **实测坑点**：`UnloadAddIn` 必须传实际已加载的 `assembly_location`（同进程内 CLR 锁住首次加载的 DLL 路径，换临时目录路径卸载会返回 0 且不断开）；.NET `Encoding.UTF8` 会写 UTF-8 BOM，改用 `new UTF8Encoding(false)` 并在 Python 侧用 `utf-8-sig` 读回。
  - 真机证据：`in_process_pid == sw_pid == 13320`、`cookie=4`、`callback_bound=true`、3 条命令 ID `41655/41656/41657`、任务窗格经 `DisplayWindowFromHandlex64` 附加并 `ShowView()=true`、属性页 `Show2(0)=0` 且 `AfterActivation` 触发（`activations=1`）并关闭、`UnloadAddIn` 后 `connected=false` 且 `GetAddInObject=None`。

## Technical Decisions

| 决定 | 理由 |
|---|---|
| 版本停在 v1.4.2，直到 19 项全部通过 | 用户要求缺口补齐后再更新版本 |
| 先做能读回的项，后做曾经失败的几何 | 失败项需要新路径，不能靠重复旧参数 |
| 替代几何单独保留，不勾原项 | 用户要的是对方那项能力本身 |
| 预览台自己做 | 不复制 CAD Studio 的安装包 |
| 回归按能力覆盖，不按 1045 这个数字 | 测试要抓住假成功，数量不是目标 |

## Resources

- 计划：`task_plan.md`
- 已完成记录：`docs/CAPABILITY_GAP.md`、`hub/CHANGELOG.md`
- 对方能力清单：`wzyn20051216/solidworks-automation-skill` 的 `capabilities.yaml` 与 v2.2.0 发布说明
