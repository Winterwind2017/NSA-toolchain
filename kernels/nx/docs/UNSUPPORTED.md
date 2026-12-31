# 未支持 / 残余边界与翻案记录

状态说明：`dead` = 经真机证伪且不可行（已替代或确认边界）；`pending` = 尚未打通；`unlocked` = 历史判死/待办但已在 Phase 1–4 真机翻案打通。

## dead（已有替代路径）

| 能力 | 真机证据 | 状态 |
|---|---|---|
| `DxfdwgCreator.Commit()`（旧路径） | journal 里**静默空操作**：不设 `SettingsFile` 时死循环；设了之后 `Commit()` 立刻返回但不写任何文件。已改用翻译器 CLI（`NXBIN\dxfdwg.exe`） | 已替代（`export.dxf`/`export.dwg` 已通过） |

## pending（残余未打通）

| 能力 | 卡在哪（真机证据） | 替代方案 |
|---|---|---|
| `sketch.slope` | 传统 `CreateSlopeConstraint` 在 journal 下报 `Unable to create sketch geometric constraint.` | 用 `sketch.tangent` 或新求解器关系 |
| `sketch.constant_angle` | `CreateConstantAngleConstraint` 在 journal 下报 `Unable to create sketch geometric constraint.` | 用角度尺寸驱动 |
| `sketch.constant_length` | `CreateConstantLengthConstraint(geom)` 报 `Unable to create sketch geometric constraint.` | 用 `sketch.equal_length` 或线性尺寸表达式驱动 |

## unlocked（Phase 1–4 真机翻案通过）

| 原判死/待办项 | 真机翻案根因与实测配方 | 现能力 ID |
|---|---|---|
| `solid.delete_body` | `DeleteBodyBuilder.BodyToDelete` 虽初始化为 `None` 但 setter **可写**，显式创建 `ScCollector` 赋值即可删除实体（L4） | `solid.delete_body` |
| `sheet_metal.flange` / 钣金 | 必须先走 `SheetmetalManager.CreateTabFeatureBuilder` + `ApplicationContext.NxSheetMetal` 建钣金基体，再调 `CreateAdvancedFlangeBuilder` / `CreateBendFeatureBuilder` / `CreateFlatPatternBuilder` + `CreateExportFlatPatternBuilder` 导出 R2018 DXF | `sheet_metal.tab` `sheet_metal.flange` `sheet_metal.bend` `sheet_metal.flat_pattern` |
| `cam.setup` / CAM | 必须先调 `session.CreateCamSession()` 初始化 CAM 会话，再调 `part.CreateCamSetup("mill_planar")`；随后可建刀具/毛坯/型腔铣刀路并导出 CLSF，且支持 FBM 自动识别 | `cam.setup` `cam.toolpath_clsf` `cam.fbm_recognize` |
| `drawing.section_view` | `SectionViewBuilder.ParentView.View.Value = base_view`（非给 `ParentView` 直接赋值）+ `SectionLineSegments.SegmentLocation` 建剖切点即可生成 `SX@2` | `drawing.section_view` |
| `asm.constraints`（解算） | 必须对基准件加 `Fix` 约束（`SetFixHint(True)`）+ 配合件 `Touch` 约束 + `SolvePostponedConstraints()` + `UpdateManager.DoUpdate(mark)`，实测 `C2.X: 60→50`（status=9） | `asm.constraint_solve` `asm.clearance_check` |
| `sketch.point_on_curve` | NX 2512 新草图求解器需走 `CreateNewSketchInPlaceBuilder` + `CreateSketchMakeCoincidentBuilder`（`MotionPoints` + `StationaryObject` + `SetCreateConstraints(True)`），实测点 `Y: 10→0` | `sketch.point_on_curve` |
| `cae.mesh` | 无头 `FileNew("FemNxNastranMetric.fem")` + `NewFemCreationOptions()` + `FinalizeCreation(opts)` + `PolygonGeometryMgr.FindPolygonBodyFromSolidBody` + `CreateMesh3dTetBuilder`（实测 1.0s 生成 448 个四面体单元） | `cae.fem_mesh` |
| SIM 机床通道绑定 | 根治 `KinematicChannelConfigurationBuilder.Commit()` 冲空通道缺陷：`ExportModel` → 注入 `Kim Model.Channels` JSON → `DeleteModel` + `ImportModel` + 重绑几何，L4 重开 6 轴全保 | `sim.machine_channel_persist` |
