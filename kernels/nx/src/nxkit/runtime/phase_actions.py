# -*- coding: utf-8 -*-
"""Phase 1/3/4 扩展能力实现模块（由 actions.py 委托调用，保持 actions.py 轻量）。

所有能力均在 NX 2512 真机进程内执行，并严格以 NX 内部读回几何/文件签名为判据。
"""

from __future__ import annotations

import math
import os
import time

import NXOpen
import NXOpen.Features
import NXOpen.GeometricUtilities


def _P(x, y, z):
    return NXOpen.Point3d(float(x), float(y), float(z))


def _V(x, y, z):
    return NXOpen.Vector3d(float(x), float(y), float(z))


def _s():
    return NXOpen.Session.GetSession()


def _close(part) -> None:
    try:
        part.Close(
            NXOpen.BasePart.CloseWholeTree.TrueValue,
            NXOpen.BasePart.CloseModified.CloseModified,
            None,
        )
    except Exception:
        pass


def _new_part(name: str, workdir: str | None = None):
    s = _s()
    stamp = "%d_%d" % (int(time.time() * 1000) % 100000, os.getpid() % 1000)
    unique = "%s_%s.prt" % (name, stamp)
    path = os.path.join(workdir, unique) if workdir else unique
    if workdir and os.path.exists(path):
        try:
            os.remove(path)
        except OSError:
            pass
    part = s.Parts.NewDisplay(path, NXOpen.Part.Units.Millimeters)
    s.Parts.SetWork(part)
    return part, path


def _unit_mm(part):
    return part.UnitCollection.FindObject("MilliMeter")


def _mass(part, bodies) -> dict:
    mb = part.MeasureManager.NewMassProperties([_unit_mm(part)], 0.99, list(bodies))
    out = {"volume_mm3": float(mb.Volume), "area_mm2": float(mb.Area)}
    try:
        c = mb.Centroid
        out["centroid"] = [float(c.X), float(c.Y), float(c.Z)]
    except Exception:
        out["centroid"] = None
    return out


def _make_block(part, x, y, z, l, w, h):
    b = part.Features.CreateBlockFeatureBuilder(NXOpen.Features.Feature.Null)
    try:
        b.SetOriginAndLengths(_P(x, y, z), str(l), str(w), str(h))
        return b.CommitFeature()
    finally:
        try:
            b.Destroy()
        except Exception:
            pass


def _live_bodies(part) -> list:
    try:
        return list(part.Bodies)
    except Exception:
        out, seen = [], set()
        for f in part.Features:
            try:
                for b in f.GetBodies():
                    if b.Tag not in seen:
                        seen.add(b.Tag)
                        out.append(b)
            except Exception:
                pass
        return out


def _save_reopen(part, path: str):
    if os.path.exists(path):
        os.remove(path)
    part.SaveAs(path)
    _close(part)
    res = _s().Parts.OpenActiveDisplay(path, NXOpen.DisplayPartOption.AllowAdditional)
    part2 = res[0] if isinstance(res, (tuple, list)) else res
    _s().Parts.SetWork(part2)
    return part2


def _make_xy_sketch(part):
    sb = part.Sketches.CreateSketchInPlaceBuilder2(NXOpen.Sketch.Null)
    try:
        sb.PlaneOption = NXOpen.Sketch.PlaneOption.Inferred
        plane = part.Planes.CreatePlane(
            _P(0, 0, 0), _V(0, 0, 1), NXOpen.SmartObject.UpdateOption.WithinModeling
        )
        sb.PlaneOrFace.Value = plane
        return sb.Commit()
    finally:
        sb.Destroy()


def _create_sm_tab(part, length: float = 100.0, width: float = 50.0, thickness: float = 2.0):
    import NXOpen.Features.SheetMetal

    sk = _make_xy_sketch(part)
    sk.Activate(NXOpen.Sketch.ViewReorient.FalseValue)
    pts = [
        ((0.0, 0.0, 0.0), (length, 0.0, 0.0)),
        ((length, 0.0, 0.0), (length, width, 0.0)),
        ((length, width, 0.0), (0.0, width, 0.0)),
        ((0.0, width, 0.0), (0.0, 0.0, 0.0)),
    ]
    for a, b in pts:
        sk.AddGeometry(
            part.Curves.CreateLine(_P(*a), _P(*b)),
            NXOpen.Sketch.InferConstraintsOption.InferNoConstraints,
        )
    sk.Deactivate(NXOpen.Sketch.ViewReorient.FalseValue, NXOpen.Sketch.UpdateLevel.Model)

    sec = part.Sections.CreateSection(0.00095, 0.001, 0.5)
    tb = part.Features.SheetmetalManager.CreateTabFeatureBuilder(NXOpen.Features.Feature.Null)
    try:
        geom = list(sk.GetAllGeometry())
        sec.AllowSelfIntersection(False)
        sec.AddToSection(
            [part.ScRuleFactory.CreateRuleCurveDumb(geom)],
            geom[0],
            NXOpen.NXObject.Null,
            NXOpen.NXObject.Null,
            _P(0, 0, 0),
            NXOpen.Section.Mode.Create,
            False,
        )
        tb.SetApplicationContext(NXOpen.Features.SheetMetal.ApplicationContext.NxSheetMetal)
        tb.IsSecondary = False
        tb.Sketch = sk.Feature
        tb.Section = sec
        tb.Thickness.RightHandSide = str(thickness)
        return tb.CommitFeature()
    finally:
        tb.Destroy()
        sec.Destroy()


# ── Phase 1: 原判死 / 未打通能力翻案实现 ─────────────────────────────────
def solid_delete_body(params, workdir, rec):
    """通过 ScCollector 显式赋值 DeleteBodyBuilder.BodyToDelete 删除独立实体（L1–L4）。"""
    part, _ = _new_part("delbody", workdir)
    _make_block(part, 0, 0, 0, 100, 50, 20)
    f2 = _make_block(part, 200, 0, 0, 20, 20, 20)
    b2 = f2.GetBodies()[0]
    before = len(_live_bodies(part))
    db = part.Features.CreateDeleteBodyBuilder(NXOpen.Features.DeleteBody.Null)
    try:
        sc = part.ScCollectors.CreateCollector()
        sc.AddRules([part.ScRuleFactory.CreateRuleBodyDumb([b2])])
        db.BodyToDelete = sc
        db.CommitFeature()
    finally:
        db.Destroy()
    bodies = _live_bodies(part)
    m = _mass(part, bodies)
    reads = {
        "before_count": before,
        "body_count": len(bodies),
        "volume_mm3": m["volume_mm3"],
        "area_mm2": m["area_mm2"],
    }
    path = os.path.join(workdir, "delete_body.prt")
    part2 = _save_reopen(part, path)
    bodies2 = _live_bodies(part2)
    reads["body_count_reopened"] = len(bodies2)
    reads["volume_reopened"] = _mass(part2, bodies2)["volume_mm3"] if bodies2 else 0.0
    _close(part2)
    return reads


def sheet_metal_tab(params, workdir, rec):
    """钣金基体 Tab（100×50×T2.0，L1–L4）。"""
    length = float(params.get("length", 100.0))
    width = float(params.get("width", 50.0))
    thickness = float(params.get("thickness", 2.0))
    part, _ = _new_part("sm_tab", workdir)
    tab_feat = _create_sm_tab(part, length, width, thickness)
    body = tab_feat.GetBodies()[0]
    is_sm = bool(part.Features.SheetmetalManager.IsSheetmetalBody(body))
    thick = float(part.Features.SheetmetalManager.GetBodyThickness(body))
    m = _mass(part, [body])
    reads = {
        "is_sheetmetal": is_sm,
        "thickness_mm": thick,
        "body_count": len(_live_bodies(part)),
        "volume_mm3": m["volume_mm3"],
        "area_mm2": m["area_mm2"],
    }
    path = os.path.join(workdir, "sheet_metal_tab.prt")
    part2 = _save_reopen(part, path)
    b2 = _live_bodies(part2)
    reads["volume_reopened"] = _mass(part2, b2)["volume_mm3"] if b2 else 0.0
    _close(part2)
    return reads


def sheet_metal_flange(params, workdir, rec):
    """钣金基体 + 90° 高级折边法兰（L=30, R=2, T=2，L1–L4）。"""
    import NXOpen.Features.SheetMetal

    flange_len = float(params.get("flange_length", 30.0))
    angle = float(params.get("angle_deg", 90.0))
    radius = float(params.get("bend_radius", 2.0))
    part, _ = _new_part("sm_flange", workdir)
    tab_feat = _create_sm_tab(part, 100.0, 50.0, 2.0)
    body = tab_feat.GetBodies()[0]

    cand = []
    for e in body.GetEdges():
        v1, v2 = e.GetVertices()
        dist = math.sqrt((v1.X - v2.X) ** 2 + (v1.Y - v2.Y) ** 2 + (v1.Z - v2.Z) ** 2)
        if abs(dist - 100.0) < 0.5:
            cand.append((v1.Z, v1.Y, e))
    cand.sort(key=lambda x: (-x[0], x[1]))
    flange_edge = cand[0][2]

    afb = part.Features.SheetmetalManager.CreateAdvancedFlangeBuilder(NXOpen.Features.Feature.Null)
    try:
        afb.SetApplicationContext(NXOpen.Features.SheetMetal.ApplicationContext.NxSheetMetal)
        afb.Edges.ReplaceRules([part.ScRuleFactory.CreateRuleEdgeDumb([flange_edge])], False)
        afb.Type = NXOpen.Features.SheetMetal.AdvancedFlangeBuilder.Types.ByValue
        afb.LengthReference = NXOpen.Features.SheetMetal.AdvancedFlangeBuilder.LengthReferences.Web
        afb.Inset = NXOpen.Features.SheetMetal.AdvancedFlangeBuilder.Insets.MaterialInside
        afb.Length.RightHandSide = str(flange_len)
        afb.Angle.RightHandSide = str(angle)
        afb.BendOptions.UseGlobalBendRadius = False
        afb.BendOptions.BendRadius.RightHandSide = str(radius)
        afb.CommitFeature()
    finally:
        afb.Destroy()

    bodies = _live_bodies(part)
    m = _mass(part, bodies)
    reads = {
        "is_sheetmetal": bool(part.Features.SheetmetalManager.IsSheetmetalBody(bodies[0])),
        "body_count": len(bodies),
        "faces": len(list(bodies[0].GetFaces())),
        "volume_mm3": m["volume_mm3"],
        "area_mm2": m["area_mm2"],
    }
    path = os.path.join(workdir, "sheet_metal_flange.prt")
    part2 = _save_reopen(part, path)
    b2 = _live_bodies(part2)
    reads["volume_reopened"] = _mass(part2, b2)["volume_mm3"] if b2 else 0.0
    _close(part2)
    return reads


def sheet_metal_bend(params, workdir, rec):
    """钣金沿草图折弯线 90° 折弯（L1–L4）。"""
    import NXOpen.Features.SheetMetal
    import NXOpen.UF

    angle = float(params.get("angle_deg", 90.0))
    radius = float(params.get("bend_radius", 2.0))
    part, _ = _new_part("sm_bend", workdir)
    tab_feat = _create_sm_tab(part, 100.0, 50.0, 2.0)
    body = tab_feat.GetBodies()[0]
    uf_modl = NXOpen.UF.UFSession.GetUFSession().Modeling
    top_f = None
    for f in body.GetFaces():
        ft, pt, dr, bx, r1, r2, nd = uf_modl.AskFaceData(int(f.Tag))
        if ft == 22 and dr[2] * nd > 0.9:
            top_f = f
            break

    sk_b = _make_xy_sketch(part)
    sk_b.Activate(NXOpen.Sketch.ViewReorient.FalseValue)
    sk_b.AddGeometry(
        part.Curves.CreateLine(_P(50.0, -5.0, 0.0), _P(50.0, 55.0, 0.0)),
        NXOpen.Sketch.InferConstraintsOption.InferNoConstraints,
    )
    sk_b.Deactivate(NXOpen.Sketch.ViewReorient.FalseValue, NXOpen.Sketch.UpdateLevel.Model)

    sec_b = part.Sections.CreateSection(0.00095, 0.001, 0.5)
    bb = part.Features.SheetmetalManager.CreateBendFeatureBuilder(NXOpen.Features.Feature.Null)
    try:
        gb = list(sk_b.GetAllGeometry())
        sec_b.AddToSection(
            [part.ScRuleFactory.CreateRuleCurveDumb(gb)],
            gb[0],
            NXOpen.NXObject.Null,
            NXOpen.NXObject.Null,
            _P(0, 0, 0),
            NXOpen.Section.Mode.Create,
            False,
        )
        bb.SetApplicationContext(NXOpen.Features.SheetMetal.ApplicationContext.NxSheetMetal)
        bb.TargetFace = top_f
        bb.Section = sec_b
        bb.Sketch = sk_b.Feature
        bb.SetBendAngle(str(angle))
        bb.BendOptions.UseGlobalBendRadius = False
        bb.BendOptions.BendRadius.RightHandSide = str(radius)
        bb.BendLocation = NXOpen.Features.SheetMetal.BendBuilder.BendLocationOptions.CenterLine
        bb.Direction = NXOpen.Features.SheetMetal.BendBuilder.BendDirectionOptions.SectionNormalSide
        bb.FixedSide = NXOpen.Features.SheetMetal.BendBuilder.FixedSideOptions.SectionSideLeft
        bb.ExtendProfile = True
        bb.CommitFeature()
    finally:
        bb.Destroy()
        sec_b.Destroy()

    bodies = _live_bodies(part)
    m = _mass(part, bodies)
    reads = {
        "is_sheetmetal": bool(part.Features.SheetmetalManager.IsSheetmetalBody(bodies[0])),
        "body_count": len(bodies),
        "faces": len(list(bodies[0].GetFaces())),
        "volume_mm3": m["volume_mm3"],
    }
    path = os.path.join(workdir, "sheet_metal_bend.prt")
    part2 = _save_reopen(part, path)
    b2 = _live_bodies(part2)
    reads["volume_reopened"] = _mass(part2, b2)["volume_mm3"] if b2 else 0.0
    _close(part2)
    return reads


def sheet_metal_flat_pattern(params, workdir, rec):
    """钣金展平并导出 R2018 激光展开 DXF（含折弯线，L1–L3）。"""
    import NXOpen.Features.SheetMetal
    import NXOpen.UF

    part, _ = _new_part("sm_flat", workdir)
    tab_feat = _create_sm_tab(part, 100.0, 50.0, 2.0)
    body = tab_feat.GetBodies()[0]
    cand = []
    for e in body.GetEdges():
        v1, v2 = e.GetVertices()
        dist = math.sqrt((v1.X - v2.X) ** 2 + (v1.Y - v2.Y) ** 2 + (v1.Z - v2.Z) ** 2)
        if abs(dist - 100.0) < 0.5:
            cand.append((v1.Z, v1.Y, e))
    cand.sort(key=lambda x: (-x[0], x[1]))

    afb = part.Features.SheetmetalManager.CreateAdvancedFlangeBuilder(NXOpen.Features.Feature.Null)
    try:
        afb.SetApplicationContext(NXOpen.Features.SheetMetal.ApplicationContext.NxSheetMetal)
        afb.Edges.ReplaceRules([part.ScRuleFactory.CreateRuleEdgeDumb([cand[0][2]])], False)
        afb.Type = NXOpen.Features.SheetMetal.AdvancedFlangeBuilder.Types.ByValue
        afb.LengthReference = NXOpen.Features.SheetMetal.AdvancedFlangeBuilder.LengthReferences.Web
        afb.Inset = NXOpen.Features.SheetMetal.AdvancedFlangeBuilder.Insets.MaterialInside
        afb.Length.RightHandSide = "30"
        afb.Angle.RightHandSide = "90"
        afb.BendOptions.UseGlobalBendRadius = False
        afb.BendOptions.BendRadius.RightHandSide = "2.0"
        afb.CommitFeature()
    finally:
        afb.Destroy()

    uf_modl = NXOpen.UF.UFSession.GetUFSession().Modeling
    up_face, best_span = None, -1.0
    for f in _live_bodies(part)[0].GetFaces():
        ft, pt, dr, bx, r1, r2, nd = uf_modl.AskFaceData(int(f.Tag))
        if ft == 22 and abs(abs(dr[2]) - 1.0) < 0.01:
            span = abs(bx[3] - bx[0]) * abs(bx[4] - bx[1])
            if span > best_span:
                best_span, up_face = span, f

    fpb = part.Features.SheetmetalManager.CreateFlatPatternBuilder(NXOpen.Features.Feature.Null)
    try:
        fpb.SetApplicationContext(NXOpen.Features.SheetMetal.ApplicationContext.NxSheetMetal)
        fpb.UpwardFace.Value = up_face
        fpb.Orientation = NXOpen.Features.SheetMetal.FlatSolidBuilder.OrientationType.Default
        fpb.Associative = True
        fp_feat = fpb.CommitFeature()
    finally:
        fpb.Destroy()

    dxf_path = os.path.join(workdir, "flat_pattern.dxf")
    if os.path.exists(dxf_path):
        os.remove(dxf_path)
    eb = part.Features.SheetmetalManager.CreateExportFlatPatternBuilder()
    try:
        eb.Type = NXOpen.Features.SheetMetal.ExportFlatPatternBuilder.FileType.Dxf
        eb.ExportLocation = NXOpen.Features.SheetMetal.ExportFlatPatternBuilder.ExportLocationOptions.Native
        eb.DxfRevision = NXOpen.Features.SheetMetal.ExportFlatPatternBuilder.DxfRevisionType.R2018
        eb.FlatPattern.Value = fp_feat
        eb.OutputFile = dxf_path
        eb.OuterMold = True
        eb.InteriorCutout = True
        eb.BendUp = True
        eb.BendDown = True
        eb.Commit()
    finally:
        eb.Destroy()

    exists = os.path.isfile(dxf_path)
    size = os.path.getsize(dxf_path) if exists else 0
    head = open(dxf_path, "rb").read(128).decode("ascii", "ignore") if exists else ""
    _close(part)
    return {
        "flat_pattern_ok": fp_feat is not None,
        "dxf_exists": exists,
        "dxf_head_ok": "SECTION" in head,
        "dxf_bytes": size,
    }


def cam_setup(params, workdir, rec):
    """无头初始化 CAM 会话 + 建 mill_planar 加工环境与标准节点（L1–L2）。"""
    import NXOpen.CAM

    template = str(params.get("template", "mill_planar"))
    part, _ = _new_part("cam_setup", workdir)
    _make_block(part, 0, 0, 0, 100, 50, 20)
    s = _s()
    if not s.IsCamSessionInitialized():
        s.CreateCamSession()
    setup = part.CreateCamSetup(template)
    col = setup.CAMGroupCollection
    use_name = NXOpen.CAM.NCGroupCollection.UseDefaultName.FalseValue
    prog = col.CreateProgram(
        setup.GetRoot(NXOpen.CAM.CAMSetup.View.ProgramOrder), template, "PROGRAM", use_name, "NXKIT_PROG"
    )
    meth = col.CreateMethod(
        setup.GetRoot(NXOpen.CAM.CAMSetup.View.MachineMethod), template, "MILL_METHOD", use_name, "NXKIT_METH"
    )
    mcs = col.CreateGeometry(
        setup.GetRoot(NXOpen.CAM.CAMSetup.View.Geometry), template, "MCS", use_name, "NXKIT_MCS"
    )
    wp = col.CreateGeometry(mcs, template, "WORKPIECE", use_name, "NXKIT_WP")
    tool = col.CreateTool(
        setup.GetRoot(NXOpen.CAM.CAMSetup.View.MachineTool), template, "MILL", use_name, "NXKIT_T10"
    )
    groups = [g.Name for g in (prog, meth, mcs, wp, tool) if g is not None]
    reads = {
        "cam_initialized": bool(s.IsCamSessionInitialized()),
        "setup_ok": setup is not None,
        "group_count": len(groups),
        "groups": groups,
    }
    _close(part)
    return reads


def cam_toolpath_clsf(params, workdir, rec):
    """无头生成型腔铣刀路并导出 CLSF 刀位文件（L1–L3）。"""
    import NXOpen.CAM

    part, _ = _new_part("cam_tp", workdir)
    bf = _make_block(part, 0, 0, 0, 100, 50, 20)
    body = bf.GetBodies()[0]
    blank_f = _make_block(part, -2, -2, 0, 104, 54, 22)
    blank_body = blank_f.GetBodies()[0]

    s = _s()
    if not s.IsCamSessionInitialized():
        s.CreateCamSession()
    setup = part.CreateCamSetup("mill_planar")
    col = setup.CAMGroupCollection
    use_name = NXOpen.CAM.NCGroupCollection.UseDefaultName.FalseValue
    prog = col.CreateProgram(
        setup.GetRoot(NXOpen.CAM.CAMSetup.View.ProgramOrder), "mill_planar", "PROGRAM", use_name, "NXKIT_PROG"
    )
    meth = col.CreateMethod(
        setup.GetRoot(NXOpen.CAM.CAMSetup.View.MachineMethod), "mill_planar", "MILL_METHOD", use_name, "NXKIT_METH"
    )
    mcs = col.CreateGeometry(
        setup.GetRoot(NXOpen.CAM.CAMSetup.View.Geometry), "mill_planar", "MCS", use_name, "NXKIT_MCS"
    )
    wp = col.CreateGeometry(mcs, "mill_planar", "WORKPIECE", use_name, "NXKIT_WP")
    tool = col.CreateTool(
        setup.GetRoot(NXOpen.CAM.CAMSetup.View.MachineTool), "mill_planar", "MILL", use_name, "NXKIT_T10"
    )
    tb = col.CreateMillToolBuilder(tool)
    try:
        tb.TlDiameterBuilder.Value = float(params.get("tool_diameter", 10.0))
        tb.Commit()
    finally:
        tb.Destroy()

    wb = col.CreateMillGeomBuilder(wp)
    try:
        wb.PartGeometry.InitializeData(False)
        gset = wb.PartGeometry.GeometryList.FindItem(0)
        gset.ScCollector.ReplaceRules([part.ScRuleFactory.CreateRuleBodyDumb([body])], False)
        wb.BlankGeometry.InitializeData(False)
        bset = wb.BlankGeometry.GeometryList.FindItem(0)
        bset.ScCollector.ReplaceRules([part.ScRuleFactory.CreateRuleBodyDumb([blank_body])], False)
        wb.Commit()
    finally:
        wb.Destroy()

    op = setup.CAMOperationCollection.Create(
        prog,
        meth,
        tool,
        wp,
        "mill_contour",
        "CAVITY_MILL",
        NXOpen.CAM.OperationCollection.UseDefaultName.FalseValue,
        "NXKIT_CAVITY",
    )
    setup.GenerateToolPath([op])
    tp_ok = bool(op.AskPathExists())

    clsf_path = os.path.join(workdir, "toolpath.cls")
    if os.path.exists(clsf_path):
        os.remove(clsf_path)
    if tp_ok:
        setup.OutputClsf([op], "CLSF_STANDARD", clsf_path, NXOpen.CAM.CAMSetup.OutputUnits.Metric)
    exists = os.path.isfile(clsf_path)
    size = os.path.getsize(clsf_path) if exists else 0
    sample = open(clsf_path, "r", encoding="utf-8", errors="ignore").read(4096) if exists else ""
    _close(part)
    return {
        "toolpath_exists": tp_ok,
        "clsf_exists": exists,
        "clsf_bytes": size,
        "clsf_has_goto": ("GOTO/" in sample) or ("RAPID" in sample),
    }


def drawing_section_view(params, workdir, rec):
    """工程图自动创建基础视图 + 剖视图（ParentView.View.Value + SegmentLocation，L1–L2）。"""
    import NXOpen.Drawings

    part, _ = _new_part("drw_sec", workdir)
    _make_block(part, 0, 0, 0, 100, 50, 20)
    sheet = part.DrawingSheets.InsertSheet(
        "S1",
        NXOpen.Drawings.DrawingSheet.Unit.Millimeters,
        297.0,
        420.0,
        1.0,
        1.0,
        NXOpen.Drawings.DrawingSheet.ProjectionAngleType.FirstAngle,
    )
    sheet.Open()
    mv = next(v for v in part.ModelingViews if v.Name.lower() == "front")
    bvb = part.DraftingViews.CreateBaseViewBuilder(NXOpen.Drawings.BaseView.Null)
    try:
        bvb.SelectModelView.SelectedView = mv
        bvb.Placement.Placement.SetValue(None, NXOpen.View.Null, _P(120, 150, 0))
        base_view = bvb.Commit()
    finally:
        bvb.Destroy()

    svb = part.DraftingViews.CreateSectionViewBuilder(NXOpen.Drawings.SectionView.Null)
    try:
        svb.ParentView.View.Value = base_view
        svb.SectionViewType = NXOpen.Drawings.SectionViewBuilder.SectionLineType.SimpleStepped
        seg_list = svb.SectionLineSegments.SegmentLocation
        sp = seg_list.CreateSectionLineSegmentPointBuilder()
        sp.SegmentType = NXOpen.Drawings.SectionLineSegmentPointBuilder.SegmentTypes.Cut
        sp.Point = part.Points.CreatePoint(_P(120, 150, 0))
        seg_list.Append(sp)
        svb.ViewPlacement.Placement.SetValue(None, NXOpen.View.Null, _P(270, 150, 0))
        sec_view = svb.Commit()
    finally:
        svb.Destroy()

    views = [v.Name for v in sheet.GetDraftingViews()]
    sec_name = sec_view.Name if sec_view is not None else ""
    _close(part)
    return {
        "view_count": len(views),
        "section_view_ok": sec_view is not None,
        "section_view_name": sec_name,
        "section_name_valid": bool(sec_name),
        "views": views,
    }


def asm_constraint_solve(params, workdir, rec):
    """无头装配 Fix + Touch 贴合约束真实求解（C2 从 X=60 物理移动到 X=50，L1–L3）。"""
    import NXOpen.Positioning
    import NXOpen.UF

    s = _s()
    p1, fn1 = _new_part("asm_sol_c1", workdir)
    _make_block(p1, 0, 0, 0, 50, 50, 20)
    p1.Save(NXOpen.BasePart.SaveComponents.TrueValue, NXOpen.BasePart.CloseAfterSave.FalseValue)
    _close(p1)

    asm, _ = _new_part("asm_sol_top", workdir)
    ident = NXOpen.Matrix3x3()
    ident.Xx = ident.Yy = ident.Zz = 1.0
    c1, _ = asm.ComponentAssembly.AddComponent(fn1, "Entire Part", "C1", _P(0, 0, 0), ident, -1)
    c2, _ = asm.ComponentAssembly.AddComponent(fn1, "Entire Part", "C2", _P(60, 0, 0), ident, -1)
    pos_before, _ = c2.GetPosition()

    pos = asm.ComponentAssembly.Positioner
    pos.BeginAssemblyConstraints()
    try:
        con_fix = pos.CreateConstraint(True)
        con_fix.ConstraintType = NXOpen.Positioning.Constraint.Type.Fix
        ref_fix = con_fix.CreateConstraintReference(c1, c1, False, False)
        ref_fix.SetFixHint(True)

        ufm = NXOpen.UF.UFSession.GetUFSession().Modeling
        f1 = f2 = None
        for f in list(c1.Prototype.Bodies)[0].GetFaces():
            occ = c1.FindOccurrence(f)
            ft, pt, dr, bx, r1, r2, nd = ufm.AskFaceData(int(occ.Tag))
            if ft == 22 and dr[0] * nd > 0.9:
                f1 = occ
                break
        for f in list(c2.Prototype.Bodies)[0].GetFaces():
            occ = c2.FindOccurrence(f)
            ft, pt, dr, bx, r1, r2, nd = ufm.AskFaceData(int(occ.Tag))
            if ft == 22 and dr[0] * nd < -0.9:
                f2 = occ
                break
        con = pos.CreateConstraint(True)
        con.ConstraintType = NXOpen.Positioning.Constraint.Type.Touch
        con.CreateConstraintReference(c1, f1, False, False)
        con.CreateConstraintReference(c2, f2, False, False)
        pos.SolvePostponedConstraints()
    finally:
        pos.EndAssemblyConstraints()

    mark = s.SetUndoMark(NXOpen.Session.MarkVisibility.Invisible, "asm_constraint_solve")
    update_errs = int(s.UpdateManager.DoUpdate(mark))
    pos_after, _ = c2.GetPosition()
    status_val = int(getattr(con.GetConstraintStatus(), "value", con.GetConstraintStatus()))
    _close(asm)
    return {
        "c2_x_before": round(float(pos_before.X), 4),
        "c2_x_after": round(float(pos_after.X), 4),
        "moved_mm": round(float(pos_before.X - pos_after.X), 4),
        "constraint_status": status_val,
        "update_errors": update_errs,
    }


def sketch_point_on_curve(params, workdir, rec):
    """草图点在线上约束（NX 2512 新求解器 SketchMakeCoincidentBuilder，实测点 Y: 10→0，L1–L2）。"""
    part, _ = _new_part("sk_poc", workdir)
    sb = part.Sketches.CreateNewSketchInPlaceBuilder(None)
    try:
        sb.PlaneReference = part.Planes.CreatePlane(
            _P(0, 0, 0), _V(0, 0, 1), NXOpen.SmartObject.UpdateOption.WithinModeling
        )
        sk = sb.Commit()
    finally:
        sb.Destroy()

    sk.Activate(NXOpen.Sketch.ViewReorient.FalseValue)
    l1 = part.Curves.CreateLine(_P(0, 0, 0), _P(100, 0, 0))
    pt = part.Points.CreatePoint(_P(20, 10, 0))
    sk.AddGeometry(l1)
    sk.AddGeometry(pt)
    y_before = float(pt.Coordinates.Y)

    mc = part.Sketches.CreateSketchMakeCoincidentBuilder()
    try:
        mc.SetCreateConstraints(True)
        mc.MotionPoints.Add(pt)
        mc.StationaryObject.Value = l1
        mc.Commit()
        con_ok = True
        solved_via = "SketchMakeCoincidentBuilder"
    finally:
        mc.Destroy()

    sk.Update()
    sk.Deactivate(NXOpen.Sketch.ViewReorient.FalseValue, NXOpen.Sketch.UpdateLevel.Model)
    y_after = float(pt.Coordinates.Y)
    l1_y1 = float(l1.StartPoint.Y)
    l1_y2 = float(l1.EndPoint.Y)
    all_cons = list(
        sk.GetAllConstraintsOfType(
            NXOpen.Sketch.ConstraintClass.Geometric, NXOpen.Sketch.ConstraintType.NoCon
        )
    )
    _close(part)
    return {
        "con_ok": con_ok,
        "solved_via": solved_via,
        "y_before": round(y_before, 4),
        "y_after": round(y_after, 4),
        "line_moved": abs(l1_y1) > 1e-4 or abs(l1_y2) > 1e-4,
        "constraint_count": len(all_cons),
    }
