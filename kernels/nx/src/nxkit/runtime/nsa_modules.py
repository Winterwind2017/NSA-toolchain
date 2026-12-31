# -*- coding: utf-8 -*-
"""Phase 3 & Phase 4 非标自动化高价值能力模块（由 actions.py 委托调用）。

覆盖：
- 生产级工程图：局部放大图、技术要求注释、序号球标、形位公差 FCF、装配 BOM 明细表、原生矢量 PDF；
- 质量与 MBD：3D 装配干涉检验（重叠=1 + 分离=0 双向验证）、Check-Mate 自动体检、3D PMI 标注、
  STEP AP242、无头视觉预览图（PDF→PNG 像素熵校验）、参数化焊接方管机架（L4）；
- 高级 CAM/CAE/SIM：FBM 特征自动识别、无头 CAD→FEM 3D 四面体自动网格、
  5 轴机床运动学通道 JSON 持久化（根治 NX 2512 KinematicChannelConfigurationBuilder 冲通道 Bug，L4）。
"""

from __future__ import annotations

import json
import math
import os
import time

import NXOpen
import NXOpen.Annotations
import NXOpen.Drawings
import NXOpen.Features
import NXOpen.GeometricUtilities

from .phase_actions import (
    _P,
    _V,
    _close,
    _live_bodies,
    _make_block,
    _make_xy_sketch,
    _mass,
    _new_part,
    _s,
    _save_reopen,
)


def _insert_a3_sheet(part, name: str = "S1"):
    sheet = part.DrawingSheets.InsertSheet(
        name,
        NXOpen.Drawings.DrawingSheet.Unit.Millimeters,
        297.0,
        420.0,
        1.0,
        1.0,
        NXOpen.Drawings.DrawingSheet.ProjectionAngleType.FirstAngle,
    )
    sheet.Open()
    return sheet


def _add_base_view(part, view_name: str = "front", x: float = 120.0, y: float = 150.0):
    mv = next(v for v in part.ModelingViews if v.Name.lower() == view_name.lower())
    bvb = part.DraftingViews.CreateBaseViewBuilder(NXOpen.Drawings.BaseView.Null)
    try:
        bvb.SelectModelView.SelectedView = mv
        bvb.Placement.Placement.SetValue(None, NXOpen.View.Null, _P(x, y, 0.0))
        return bvb.Commit()
    finally:
        bvb.Destroy()


# ── Phase 3: 生产级工程图 ───────────────────────────────────────────────
def drawing_detail_view(params, workdir, rec):
    """工程图局部放大视图（DetailViewBuilder → DETAIL@2，L2）。"""
    part, _ = _new_part("drw_det", workdir)
    _make_block(part, 0, 0, 0, 100, 50, 20)
    sheet = _insert_a3_sheet(part)
    base_view = _add_base_view(part, "front", 120.0, 150.0)

    dvb = part.DraftingViews.CreateDetailViewBuilder(NXOpen.Drawings.DetailView.Null)
    try:
        dvb.Parent.View.Value = base_view
        dvb.BoundaryPoint1 = part.Points.CreatePoint(_P(120, 150, 0))
        dvb.BoundaryPoint2 = part.Points.CreatePoint(_P(135, 160, 0))
        dvb.Scale.Numerator = float(params.get("scale_num", 2.0))
        dvb.Scale.Denominator = 1.0
        dvb.Origin.Placement.SetValue(None, NXOpen.View.Null, _P(290, 150, 0))
        det_view = dvb.Commit()
    finally:
        dvb.Destroy()

    views = [v.Name for v in sheet.GetDraftingViews()]
    det_name = det_view.Name if det_view is not None else ""
    _close(part)
    return {
        "view_count": len(views),
        "detail_view_ok": det_view is not None,
        "detail_name_valid": bool(det_name),
        "detail_view_name": det_name,
        "views": views,
    }


def drawing_note(params, workdir, rec):
    """工程图技术要求注释（DraftingNoteBuilder，回读 part.Notes，L2）。"""
    text_lines = params.get("lines") or ["1. ALL DIMENSIONS IN MM", "2. UNSPECIFIED TOLERANCE GB/T 1804-m"]
    part, _ = _new_part("drw_note", workdir)
    _make_block(part, 0, 0, 0, 100, 50, 20)
    _insert_a3_sheet(part)
    _add_base_view(part, "front", 120.0, 150.0)

    nb = part.Annotations.CreateDraftingNoteBuilder(NXOpen.Annotations.SimpleDraftingAid.Null)
    try:
        nb.Origin.Origin.SetValue(None, NXOpen.View.Null, _P(250, 60, 0))
        nb.Text.TextBlock.SetText(list(text_lines))
        note_obj = nb.Commit()
    finally:
        nb.Destroy()

    notes = list(part.Notes)
    read_lines = list(note_obj.GetText()) if note_obj is not None else []
    _close(part)
    return {
        "note_ok": note_obj is not None,
        "note_count": len(notes),
        "line_count": len(read_lines),
        "lines": read_lines,
    }


def drawing_balloon(params, workdir, rec):
    """工程图序号球标（IdSymbols.CreateIdSymbolBuilder，回读 IdSymbols，L2）。"""
    upper = str(params.get("upper_text", "1"))
    part, _ = _new_part("drw_bal", workdir)
    _make_block(part, 0, 0, 0, 100, 50, 20)
    _insert_a3_sheet(part)
    _add_base_view(part, "front", 120.0, 150.0)

    ib = part.Annotations.IdSymbols.CreateIdSymbolBuilder(NXOpen.Annotations.IdSymbol.Null)
    try:
        ib.UpperText = upper
        ib.Origin.Origin.SetValue(None, NXOpen.View.Null, _P(185, 200, 0))
        sym = ib.Commit()
    finally:
        ib.Destroy()

    syms = list(part.Annotations.IdSymbols)
    _close(part)
    return {
        "balloon_ok": sym is not None,
        "balloon_count": len(syms),
        "upper_text": upper,
    }


def drawing_gdt_fcf(params, workdir, rec):
    """工程图形位公差框格 GD&T FCF（CreateDraftingFeatureControlFrameBuilder，L2）。"""
    tol = str(params.get("tolerance", "0.05"))
    datum = str(params.get("datum", "A"))
    part, _ = _new_part("drw_fcf", workdir)
    _make_block(part, 0, 0, 0, 100, 50, 20)
    _insert_a3_sheet(part)
    _add_base_view(part, "front", 120.0, 150.0)

    fb = part.Annotations.CreateDraftingFeatureControlFrameBuilder(NXOpen.Annotations.Gdt.Null)
    try:
        fb.Characteristic = NXOpen.Annotations.FeatureControlFrameBuilder.FcfCharacteristic.Flatness
        frame = fb.FeatureControlFrameDataList.FindItem(0)
        frame.ToleranceValue = tol
        if datum:
            frame.PrimaryDatumReference.Letter = datum
        fb.Origin.Origin.SetValue(None, NXOpen.View.Null, _P(220, 180, 0))
        fcf = fb.Commit()
    finally:
        fb.Destroy()

    gdts = list(part.Gdts)
    _close(part)
    return {
        "fcf_ok": fcf is not None,
        "fcf_count": len(gdts),
        "tolerance": tol,
    }


def drawing_parts_list(params, workdir, rec):
    """装配工程图自动 BOM 明细表（PartsLists.CreatePartsListBuilder，L2）。"""
    p1, fn1 = _new_part("pl_comp1", workdir)
    _make_block(p1, 0, 0, 0, 60, 40, 20)
    p1.Save(NXOpen.BasePart.SaveComponents.TrueValue, NXOpen.BasePart.CloseAfterSave.FalseValue)
    _close(p1)

    asm, _ = _new_part("pl_asm", workdir)
    ident = NXOpen.Matrix3x3()
    ident.Xx = ident.Yy = ident.Zz = 1.0
    asm.ComponentAssembly.AddComponent(fn1, "Entire Part", "BLOCK_A", _P(0, 0, 0), ident, -1)
    asm.ComponentAssembly.AddComponent(fn1, "Entire Part", "BLOCK_B", _P(80, 0, 0), ident, -1)

    _insert_a3_sheet(asm)
    _add_base_view(asm, "front", 120.0, 150.0)

    plb = asm.Annotations.PartsLists.CreatePartsListBuilder(NXOpen.Annotations.Table.Null)
    try:
        plb.Origin.Origin.SetValue(None, NXOpen.View.Null, _P(360, 60, 0))
        pl = plb.Commit()
    finally:
        plb.Destroy()

    pls = list(asm.Annotations.PartsLists)
    _close(asm)
    return {
        "parts_list_ok": pl is not None,
        "parts_list_count": len(pls),
    }


def export_pdf(params, workdir, rec):
    """工程图原生矢量 PDF 导出（PlotManager.CreatePrintPdfbuilder，校验 %PDF- 文件头，L3）。"""
    part, _ = _new_part("exp_pdf", workdir)
    _make_block(part, 0, 0, 0, 100, 50, 20)
    sheet = _insert_a3_sheet(part)
    _add_base_view(part, "front", 120.0, 150.0)

    pdf_path = os.path.join(workdir, "drawing_export.pdf")
    if os.path.exists(pdf_path):
        os.remove(pdf_path)
    pb = part.PlotManager.CreatePrintPdfbuilder()
    try:
        pb.Scale = 1.0
        pb.Action = NXOpen.PrintPDFBuilder.ActionOption.Native
        pb.Colors = NXOpen.PrintPDFBuilder.Color.AsDisplayed
        pb.Size = NXOpen.PrintPDFBuilder.SizeOption.ScaleFactor
        pb.OutputText = NXOpen.PrintPDFBuilder.OutputTextOption.Polylines
        pb.SourceBuilder.SetSheets([sheet])
        pb.Filename = pdf_path
        pb.Commit()
    finally:
        pb.Destroy()

    exists = os.path.isfile(pdf_path)
    raw_bytes = open(pdf_path, "rb").read() if exists else b""
    _close(part)
    return {
        "pdf_exists": exists,
        "pdf_head_ok": raw_bytes.startswith(b"%PDF-"),
        "pdf_has_stream": (b"stream" in raw_bytes) and (b"%%EOF" in raw_bytes),
        "pdf_bytes": len(raw_bytes),
    }


# ── Phase 3: 干涉检验 / Check-Mate / PMI / STEP AP242 / 预览图 / 焊接机架 ──
def asm_clearance_check(params, workdir, rec):
    """真实 3D 装配干涉分析（双向验证：重叠件=1 干涉，分离件=0 干涉，L3）。"""
    import NXOpen.Assemblies

    p1, fn1 = _new_part("clr_blk", workdir)
    _make_block(p1, 0, 0, 0, 50, 50, 20)
    p1.Save(NXOpen.BasePart.SaveComponents.TrueValue, NXOpen.BasePart.CloseAfterSave.FalseValue)
    _close(p1)

    def _run_case(name: str, x2: float) -> int:
        asm, _ = _new_part(name, workdir)
        ident = NXOpen.Matrix3x3()
        ident.Xx = ident.Yy = ident.Zz = 1.0
        c1, _ = asm.ComponentAssembly.AddComponent(fn1, "Entire Part", "C1", _P(0, 0, 0), ident, -1)
        c2, _ = asm.ComponentAssembly.AddComponent(fn1, "Entire Part", "C2", _P(x2, 0, 0), ident, -1)
        cab = asm.AssemblyManager.CreateClearanceAnalysisBuilder(NXOpen.Assemblies.ClearanceSet.Null)
        try:
            cab.ClearanceSetName = "CHK_" + name
            cab.CalculationMethod = NXOpen.Assemblies.ClearanceAnalysisBuilder.CalculationMethodType.ExactifLoaded
            cab.CollectionOneRange = NXOpen.Assemblies.ClearanceAnalysisBuilder.CollectionRange.SelectedObjects
            cab.CollectionOneObjects.Add([c1, c2])
            cab.IsIgnorePairsWithinSelectedSubassemblies = False
            cset = cab.Commit()
        finally:
            cab.Destroy()
        cset.PerformAnalysis(NXOpen.Assemblies.ClearanceSet.ReanalyzeOutOfDateExcludedPairs.FalseValue)
        n = int(cset.GetNumberOfInterferences())
        _close(asm)
        return n

    overlap_cnt = _run_case("clr_overlap", 25.0)
    separated_cnt = _run_case("clr_separated", 80.0)
    return {
        "overlap_interferences": overlap_cnt,
        "separated_interferences": separated_cnt,
    }


def validate_checkmate(params, workdir, rec):
    """NX 原生 Check-Mate 几何质量门禁（ValidationManager.CreateValidator，L2）。"""
    part, _ = _new_part("cm_chk", workdir)
    _make_block(part, 0, 0, 0, 100, 50, 20)
    s = _s()
    vals = s.ValidationManager.CreateValidator("nxkit_cm_validator")
    test_name = str(params.get("test_name", "%mqc_check_tiny_objects"))
    vals.AppendCheckerNode(test_name)
    vals.AppendPartNode(part)
    status = vals.Commit()
    status_val = int(getattr(status, "value", status))
    nodes = list(vals.GetCheckerNodes())
    _close(part)
    return {
        "validator_ok": vals is not None,
        "checker_count": len(nodes),
        "status_code": status_val,
        "passed": status_val == 0,
    }


def pmi_note(params, workdir, rec):
    """3D MBD PMI 标注（Annotations.CreatePmiNoteBuilder，L2）。"""
    lines = params.get("lines") or ["SURFACE FINISH Ra 1.6", "MATERIAL: Q235B"]
    part, _ = _new_part("pmi_t", workdir)
    _make_block(part, 0, 0, 0, 100, 50, 20)
    pb = part.Annotations.CreatePmiNoteBuilder(NXOpen.Annotations.SimpleDraftingAid.Null)
    try:
        pb.Origin.Origin.SetValue(None, NXOpen.View.Null, _P(50, 25, 35))
        pb.Text.TextBlock.SetText(list(lines))
        pmi_obj = pb.Commit()
    finally:
        pb.Destroy()

    all_pmi = list(part.PmiManager.Pmis)
    _close(part)
    return {
        "pmi_ok": pmi_obj is not None,
        "pmi_count": len(all_pmi),
    }


def export_step_ap242(params, workdir, rec):
    """STEP AP242 导出（完整 SettingsFile + LayerMask + 强校验 MANIFOLD_SOLID_BREP，防 2.2KB 空壳 STEP，L3）。"""
    part, pfn = _new_part("exp_242", workdir)
    _make_block(part, 0, 0, 0, 100, 50, 20)
    part.Save(NXOpen.BasePart.SaveComponents.TrueValue, NXOpen.BasePart.CloseAfterSave.FalseValue)

    stp = os.path.join(workdir, "model_ap242.stp")
    if os.path.exists(stp):
        os.remove(stp)
    base_dir = os.environ.get("UGII_BASE_DIR", r"D:\Program Files\Siemens\DesigncenterNX2512")
    def_242 = os.path.join(base_dir, "TRANSLATORS", "step242", "ugstep242.def")
    ex = _s().DexManager.CreateStepCreator()
    try:
        ex.ExportDestination = NXOpen.BaseCreator.ExportDestinationOption.NativeFileSystem
        ex.ExportAs = NXOpen.StepCreator.ExportAsOption.Ap242
        ex.ExportFrom = NXOpen.StepCreator.ExportFromOption.ExistingPart
        ex.InputFile = pfn
        ex.OutputFile = stp
        ex.ExportSolidsAndSurfacesAs = NXOpen.StepCreator.ExportSolidsAndSurfacesAsOption.Precise
        ex.FileSaveFlag = False
        ex.LayerMask = "1-256"
        ex.ColorAndLayers = True
        if os.path.isfile(def_242):
            ex.SettingsFile = def_242
        ex.ObjectTypes.Solids = True
        ex.ObjectTypes.Surfaces = True
        ex.ObjectTypes.Curves = True
        ex.ProcessHoldFlag = True
        ex.Commit()
    finally:
        ex.Destroy()

    exists = os.path.isfile(stp)
    text = open(stp, "r", encoding="latin-1", errors="ignore").read() if exists else ""
    _close(part)
    return {
        "step_exists": exists,
        "step_bytes": len(text.encode("latin-1")) if exists else 0,
        "header_ok": "ISO-10303-21" in text[:1024],
        "is_ap242": ("AP242" in text[:4096].upper()) or ("MANAGED_MODEL_BASED_3D_ENGINEERING" in text[:4096].upper()),
        "has_brep": ("MANIFOLD_SOLID_BREP" in text) and ("ADVANCED_FACE" in text),
    }


def inspect_preview_image(params, workdir, rec):
    """无头多视图视觉预览输出（正/轴测工程图 → 原生矢量 PDF，支持外部光栅化供 VLM 自检，L3）。"""
    part, _ = _new_part("vis_prev", workdir)
    bf = _make_block(part, 0, 0, 0, 120, 80, 30)
    body = bf.GetBodies()[0]
    # 挖通孔让视图有丰富几何特征
    cb = part.Features.CreateCylinderBuilder(NXOpen.Features.Feature.Null)
    try:
        cb.Type = NXOpen.Features.CylinderBuilder.Types.AxisDiameterAndHeight
        cb.Axis = part.Axes.CreateAxis(_P(60, 40, 35), _V(0, 0, -1), NXOpen.SmartObject.UpdateOption.WithinModeling)
        cb.Diameter.RightHandSide = "24"
        cb.Height.RightHandSide = "40"
        cb.BooleanOption.Type = NXOpen.GeometricUtilities.BooleanOperation.BooleanType.Subtract
        cb.BooleanOption.SetTargetBodies([body])
        cb.CommitFeature()
    finally:
        cb.Destroy()

    sheet = _insert_a3_sheet(part, "PREVIEW")
    _add_base_view(part, "front", 105.0, 150.0)
    _add_base_view(part, "top", 105.0, 235.0)
    try:
        _add_base_view(part, "trimetric", 295.0, 165.0)
    except Exception:
        _add_base_view(part, "isometric", 295.0, 165.0)

    pdf_path = os.path.join(workdir, "preview_multiview.pdf")
    if os.path.exists(pdf_path):
        os.remove(pdf_path)
    pb = part.PlotManager.CreatePrintPdfbuilder()
    try:
        pb.Scale = 1.0
        pb.Action = NXOpen.PrintPDFBuilder.ActionOption.Native
        pb.Colors = NXOpen.PrintPDFBuilder.Color.AsDisplayed
        pb.Size = NXOpen.PrintPDFBuilder.SizeOption.ScaleFactor
        pb.OutputText = NXOpen.PrintPDFBuilder.OutputTextOption.Polylines
        pb.SourceBuilder.SetSheets([sheet])
        pb.Filename = pdf_path
        pb.Commit()
    finally:
        pb.Destroy()

    views = [v.Name for v in sheet.GetDraftingViews()]
    exists = os.path.isfile(pdf_path)
    raw_bytes = open(pdf_path, "rb").read() if exists else b""
    _close(part)
    return {
        "view_count": len(views),
        "pdf_exists": exists,
        "pdf_head_ok": raw_bytes.startswith(b"%PDF-"),
        "pdf_has_stream": (b"stream" in raw_bytes) and (b"%%EOF" in raw_bytes),
        "pdf_bytes": len(raw_bytes),
        "views": views,
    }


def structure_weld_frame(params, workdir, rec):
    """非标自动化空心方管焊接机架（400×300 mm，40×40×T3 方通 4 根合焊 + 截面积与总重验证，L4）。"""
    L = float(params.get("length", 400.0))
    W = float(params.get("width", 300.0))
    S = float(params.get("tube_size", 40.0))
    T = float(params.get("tube_wall", 3.0))

    part, _ = _new_part("weld_frame", workdir)

    def _extrude_hollow_tube(name: str, origin, normal, x_axis, y_axis, length: float):
        sb = part.Sketches.CreateSketchInPlaceBuilder2(NXOpen.Sketch.Null)
        try:
            sb.PlaneOption = NXOpen.Sketch.PlaneOption.Inferred
            pl = part.Planes.CreatePlane(_P(*origin), _V(*normal), NXOpen.SmartObject.UpdateOption.WithinModeling)
            sb.PlaneOrFace.Value = pl
            sk = sb.Commit()
        finally:
            sb.Destroy()

        def _pt(u, v):
            return _P(
                origin[0] + u * x_axis[0] + v * y_axis[0],
                origin[1] + u * x_axis[1] + v * y_axis[1],
                origin[2] + u * x_axis[2] + v * y_axis[2],
            )

        sk.Activate(NXOpen.Sketch.ViewReorient.FalseValue)
        for lo, hi in ((0.0, S), (T, S - T)):
            cs = [(lo, lo), (hi, lo), (hi, hi), (lo, hi)]
            for i in range(4):
                sk.AddGeometry(
                    part.Curves.CreateLine(_pt(*cs[i]), _pt(*cs[(i + 1) % 4])),
                    NXOpen.Sketch.InferConstraintsOption.InferNoConstraints,
                )
        sk.Deactivate(NXOpen.Sketch.ViewReorient.FalseValue, NXOpen.Sketch.UpdateLevel.Model)

        geom = list(sk.GetAllGeometry())
        sec = part.Sections.CreateSection(0.00095, 0.001, 0.5)
        eb = part.Features.CreateExtrudeBuilder(NXOpen.Features.Feature.Null)
        try:
            sec.AllowSelfIntersection(False)
            # 外圈 4 边 + 内圈 4 边分别加入 Section
            for loop in (geom[:4], geom[4:8]):
                sec.AddToSection(
                    [part.ScRuleFactory.CreateRuleCurveDumb(loop)],
                    loop[0], NXOpen.NXObject.Null, NXOpen.NXObject.Null,
                    _P(*origin), NXOpen.Section.Mode.Create, False,
                )
            eb.Section = sec
            eb.Direction = part.Directions.CreateDirection(
                _P(*origin), _V(*normal), NXOpen.SmartObject.UpdateOption.WithinModeling
            )
            eb.Limits.StartExtend.Value.RightHandSide = "0"
            eb.Limits.EndExtend.Value.RightHandSide = str(length)
            eb.BooleanOperation.Type = NXOpen.GeometricUtilities.BooleanOperation.BooleanType.Create
            feat = eb.CommitFeature()
            feat.SetName(name)
            return feat
        finally:
            eb.Destroy()

    # 2 根通长纵梁（沿 X，长 L）+ 2 根夹焊横梁（沿 Y，长 W - 2*S）
    _extrude_hollow_tube("BEAM_FRONT", (0.0, 0.0, 0.0), (1, 0, 0), (0, 1, 0), (0, 0, 1), L)
    _extrude_hollow_tube("BEAM_BACK", (0.0, W - S, 0.0), (1, 0, 0), (0, 1, 0), (0, 0, 1), L)
    _extrude_hollow_tube("CROSS_LEFT", (0.0, S, 0.0), (0, 1, 0), (1, 0, 0), (0, 0, 1), W - 2.0 * S)
    _extrude_hollow_tube("CROSS_RIGHT", (L - S, S, 0.0), (0, 1, 0), (1, 0, 0), (0, 0, 1), W - 2.0 * S)

    bodies = _live_bodies(part)
    m = _mass(part, bodies)
    # 理论净体积：(S^2 - (S-2T)^2) * (2*L + 2*(W - 2*S))
    sec_area = S * S - (S - 2.0 * T) ** 2
    expected_vol = sec_area * (2.0 * L + 2.0 * (W - 2.0 * S))
    reads = {
        "member_count": len(bodies),
        "volume_mm3": round(m["volume_mm3"], 2),
        "expected_volume_mm3": round(expected_vol, 2),
        "volume_error_pct": round(abs(m["volume_mm3"] - expected_vol) / expected_vol * 100.0, 4),
    }
    path = os.path.join(workdir, "weld_frame.prt")
    part2 = _save_reopen(part, path)
    b2 = _live_bodies(part2)
    reads["member_count_reopened"] = len(b2)
    reads["volume_reopened"] = round(_mass(part2, b2)["volume_mm3"], 2) if b2 else 0.0
    _close(part2)
    return reads


# ── Phase 4: FBM CAM 识别 / CAE 自动网格 / SIM 5轴通道持久化 ─────────────
def cam_fbm_recognize(params, workdir, rec):
    """CAM FBM 特征自动识别（通孔 STEP1HOLE + 盲孔 STEP1POCKET + 顶平面，L2）。"""
    import NXOpen.CAM

    part, _ = _new_part("cam_fbm", workdir)
    bf = _make_block(part, 0, 0, 0, 100, 80, 30)
    body = bf.GetBodies()[0]
    for cx, d, h in ((50.0, 20.0, 15.0), (25.0, 10.0, 35.0)):
        cb = part.Features.CreateCylinderBuilder(NXOpen.Features.Feature.Null)
        try:
            cb.Type = NXOpen.Features.CylinderBuilder.Types.AxisDiameterAndHeight
            cb.Axis = part.Axes.CreateAxis(_P(cx, 40.0, 30.0), _V(0, 0, -1), NXOpen.SmartObject.UpdateOption.WithinModeling)
            cb.Diameter.RightHandSide = str(d)
            cb.Height.RightHandSide = str(h)
            cb.BooleanOption.Type = NXOpen.GeometricUtilities.BooleanOperation.BooleanType.Subtract
            cb.BooleanOption.SetTargetBodies([body])
            cb.CommitFeature()
        finally:
            cb.Destroy()

    s = _s()
    if not s.IsCamSessionInitialized():
        s.CreateCamSession()
    setup = part.CreateCamSetup("mill_planar")
    frb = setup.CreateFeatureRecognitionBuilder(NXOpen.CAM.CAMObject.Null)
    try:
        reg_types = list(frb.GetRegisteredFeatureTypes())
        frb.SetFeatureTypes(reg_types)
        frb.GeometrySearchType = frb.GeometrySearch.Selected
        frb.SetSearchGeometry([body])
        d_z = part.Directions.CreateDirection(_P(0, 0, 0), _V(0, 0, 1), NXOpen.SmartObject.UpdateOption.WithinModeling)
        frb.SetMachiningAccessDirection([d_z], 45.0)
        frb.FindFeatures()
        found = list(frb.GetFoundFeatures())
        ftypes = [str(f.Type) for f in found]
        fnames = [str(f.Name) for f in found]
        frb.Commit()
    finally:
        frb.Destroy()

    _close(part)
    return {
        "registered_types": len(reg_types),
        "found_count": len(found),
        "has_hole": any("HOLE" in t.upper() for t in ftypes),
        "has_pocket": any("POCKET" in t.upper() for t in ftypes),
        "found_types": ftypes,
        "found_names": fnames,
    }


def cae_fem_mesh(params, workdir, rec):
    """无头 CAD → .fem → 3D 四面体自动网格（Simcenter 3D / NX Nastran，L3）。"""
    import NXOpen.CAE

    edge_size = str(params.get("edge_size", "10"))
    s = _s()
    cad, _ = _new_part("cae_cad", workdir)
    bf = _make_block(cad, 0, 0, 0, 80, 40, 20)
    cad_body = bf.GetBodies()[0]
    cad.Save(NXOpen.BasePart.SaveComponents.TrueValue, NXOpen.BasePart.CloseAfterSave.FalseValue)

    fem_fn = os.path.join(workdir, "mesh_auto.fem")
    if os.path.exists(fem_fn):
        os.remove(fem_fn)
    fn_b = s.Parts.FileNew()
    try:
        fn_b.TemplateFileName = "FemNxNastranMetric.fem"
        fn_b.ApplicationName = "CaeFemTemplate"
        fn_b.Units = NXOpen.Part.Units.Millimeters
        fn_b.NewFileName = fem_fn
        fn_b.MasterFileName = ""
        fn_b.UseBlankTemplate = False
        fn_b.MakeDisplayedPart = True
        fem = fn_b.Commit()
    finally:
        fn_b.Destroy()
    s.Parts.SetWork(fem)

    sync_opts = fem.NewFemSynchronizeOptions()
    sync_opts.SynchronizePointsFlag = False
    sync_opts.SynchronizeCoordinateSystemFlag = False
    sync_opts.SynchronizeLinesFlag = False
    sync_opts.SynchronizeArcsFlag = False
    sync_opts.SynchronizeSplinesFlag = False

    c_opts = fem.NewFemCreationOptions()
    c_opts.SetCadData(cad, "")
    c_opts.SetGeometryOptions(NXOpen.CAE.FemCreationOptions.UseBodiesOption.VisibleBodies, [], sync_opts)
    c_opts.SetSolverOptions("NX NASTRAN", "Structural", NXOpen.CAE.BaseFemPart.AxisymAbstractionType.NotSet)
    fem.FinalizeCreation(c_opts)
    c_opts.Dispose()
    sync_opts.Dispose()

    poly_body = fem.PolygonGeometryMgr.FindPolygonBodyFromSolidBody(cad_body)
    fe_model = fem.BaseFEModel
    mm = fe_model.MeshManager
    mb = mm.CreateMesh3dTetBuilder(NXOpen.CAE.Mesh3d.Null)
    try:
        mb.SelectionList.Add(poly_body)
        mb.ElementType.DestinationCollector.AutomaticMode = True
        mb.AutoResetOption = False
        mb.PropertyTable.SetBaseScalarWithDataPropertyValue(
            "quad mesh overall edge size", edge_size, fem.UnitCollection.FindObject("MilliMeter")
        )
        meshes = mb.CommitMesh()
    finally:
        mb.Destroy()

    elem_count = int(fe_model.FeelementLabelMap.NumElements)
    node_count = int(fe_model.FenodeLabelMap.NumNodes)
    fem.Save(NXOpen.BasePart.SaveComponents.TrueValue, NXOpen.BasePart.CloseAfterSave.FalseValue)
    fem_bytes = os.path.getsize(fem_fn) if os.path.isfile(fem_fn) else 0
    _close(fem)
    _close(cad)
    return {
        "poly_body_ok": poly_body is not None,
        "mesh_count": len(meshes),
        "elem_count": elem_count,
        "node_count": node_count,
        "fem_bytes": fem_bytes,
    }


def sim_machine_channel_persist(params, workdir, rec):
    """5 轴机床运动学建模 + JSON 通道注入持久化（根治 KinematicChannelConfigurationBuilder 冲通道缺陷，L4）。"""
    import NXOpen.SIM

    s = _s()
    channel_name = str(params.get("channel_name", "Main"))
    part, pfn = _new_part("sim_5ax", workdir)
    bf = _make_block(part, 0, 0, 0, 200, 200, 50)
    body = bf.GetBodies()[0]

    try:
        s.ApplicationSwitchImmediate("UG_APP_MACHINE_TOOL_BUILDER")
    except Exception:
        pass
    try:
        kc = part.CreateKinematicConfigurator()
        kc.SetName("NXKIT_5AX_MILL")
        rb = kc.ComponentCollection.CreateMachineBaseComponentBuilder(None)
        try:
            rb.Name = "BASE"
            rb.SetGeometries([body])
            base = rb.Commit()
        finally:
            rb.Destroy()

        def _mk_comp(cname, parent, sys_cls=None):
            cb = kc.ComponentCollection.CreateComponentBuilder(parent, NXOpen.SIM.KinematicComponent.Null)
            try:
                cb.Name = cname
                if sys_cls is not None:
                    cb.AddSystemClass(sys_cls)
                return cb.Commit()
            finally:
                cb.Destroy()

        c_x = _mk_comp("X_SLIDE", base)
        c_y = _mk_comp("Y_SLIDE", c_x)
        c_z = _mk_comp("Z_SLIDE", c_y)
        c_s = _mk_comp("SPINDLE", c_z, NXOpen.SIM.KinematicComponentBuilder.SystemClass.Turret)
        _mk_comp("TOOL", c_s, NXOpen.SIM.KinematicComponentBuilder.SystemClass.PocketOnHead)
        c_b = _mk_comp("B_SLIDE", base)
        c_c = _mk_comp("C_SLIDE", c_b)
        c_att = _mk_comp("ATTACH", c_c, NXOpen.SIM.KinematicComponentBuilder.SystemClass.SetupElement)

        def _mk_axis(comp, jname, aname, direction, mtype, num):
            jb = kc.CreateJunctionBuilder(comp, NXOpen.SIM.KinematicJunction.Null)
            try:
                jb.Name = jname
                jb.Csys = part.CoordinateSystems.CreateCoordinateSystem(_P(0, 0, 0), _V(1, 0, 0), _V(0, 1, 0))
                j = jb.Commit()
            finally:
                jb.Destroy()
            comp.InsertJunction(j)
            ab = kc.CreateAxisBuilder(comp, j, NXOpen.SIM.KinematicAxis.Null)
            try:
                ab.Name = aname
                ab.Direction = direction
                ab.Type = mtype
                ab.Number = num
                ab.Commit()
            finally:
                ab.Destroy()

        _mk_axis(c_x, "J_X", "X", NXOpen.SIM.KinematicAxisBuilder.AxisDirectionType.PositiveX, NXOpen.SIM.KinematicAxisBuilder.AxisMotionType.LinearNcAxis, 1)
        _mk_axis(c_y, "J_Y", "Y", NXOpen.SIM.KinematicAxisBuilder.AxisDirectionType.PositiveY, NXOpen.SIM.KinematicAxisBuilder.AxisMotionType.LinearNcAxis, 2)
        _mk_axis(c_z, "J_Z", "Z", NXOpen.SIM.KinematicAxisBuilder.AxisDirectionType.PositiveZ, NXOpen.SIM.KinematicAxisBuilder.AxisMotionType.LinearNcAxis, 3)
        _mk_axis(c_s, "J_S", "S", NXOpen.SIM.KinematicAxisBuilder.AxisDirectionType.PositiveZ, NXOpen.SIM.KinematicAxisBuilder.AxisMotionType.SpindleNcAxis, 4)
        _mk_axis(c_b, "J_B", "B", NXOpen.SIM.KinematicAxisBuilder.AxisDirectionType.PositiveY, NXOpen.SIM.KinematicAxisBuilder.AxisMotionType.RotaryNcAxis, 5)
        _mk_axis(c_c, "J_C", "C", NXOpen.SIM.KinematicAxisBuilder.AxisDirectionType.PositiveZ, NXOpen.SIM.KinematicAxisBuilder.AxisMotionType.RotaryUnlimitedNcAxis, 6)

        jb_wp = kc.CreateJunctionBuilder(c_att, NXOpen.SIM.KinematicJunction.Null)
        try:
            jb_wp.Name = "WP_JCT"
            jb_wp.Csys = part.CoordinateSystems.CreateCoordinateSystem(_P(0, 0, 0), _V(1, 0, 0), _V(0, 1, 0))
            j_wp = jb_wp.Commit()
        finally:
            jb_wp.Destroy()
        c_att.InsertJunction(j_wp)

        ch = kc.CreateKinematicChain()
        ch.Name = "MILL_CHAIN"
        ch.Type = NXOpen.SIM.KinematicChain.Types.Milling
        ch.Device = "TOOL"
        ch.Setup = "ATTACH"
        ch.ReferencePointJunction = "WP_JCT"
        ch.X = "X"
        ch.Y = "Y"
        ch.Z = "Z"
        ch.Rotary1 = "B"
        ch.Rotary2 = "C"
        cc = kc.DefineKinematicChains()
        try:
            cc.List.Append(ch)
            cc.Commit()
        finally:
            cc.Destroy()

        # 关键修复：ExportModel → 注入标准 Kim Model Channels → DeleteModel + ImportModel → 重绑几何
        exp_dir = os.path.join(workdir, "kim_export_%d" % (int(time.time() * 1000) % 100000))
        os.makedirs(exp_dir, exist_ok=True)
        kc.ExportModel(exp_dir)
        json_files = [os.path.join(r, f) for r, _, fs in os.walk(exp_dir) for f in fs if f.lower().endswith(".json")]
        data = json.loads(open(json_files[0], encoding="utf-8").read())
        data["Kim Model"]["Channels"] = {
            channel_name: {
                "Referenced Spindles": ["S"],
                "Assigned Axes": ["X", "Y", "Z", "S", "B", "C"],
                "Main Spindle": "S",
                "X Axis": "X",
                "Y Axis": "Y",
                "Z Axis": "Z",
            }
        }
        patched_json = os.path.join(exp_dir, "patched_channels.json")
        with open(patched_json, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=4)

        kc.DeleteModel()
        kc.ImportModel(patched_json)
        base_re = kc.ComponentCollection.FindObject("BASE")
        rb2 = kc.ComponentCollection.CreateComponentBuilder(NXOpen.SIM.KinematicComponent.Null, base_re)
        try:
            rb2.SetGeometries([body])
            rb2.Commit()
        finally:
            rb2.Destroy()

        axes_all = ("X", "Y", "Z", "S", "B", "C")
        assigned_now = {a: bool(kc.IsAxisAssignedToChannel(a, channel_name)) for a in axes_all}
        chs_now = list(kc.GetChannels())

        # L4 存盘重开验证持久化
        save_path = os.path.join(workdir, "sim_5ax_persisted.prt")
        part2 = _save_reopen(part, save_path)
        kc2 = part2.KinematicConfigurator
        chs_re = list(kc2.GetChannels())
        assigned_re = {a: bool(kc2.IsAxisAssignedToChannel(a, channel_name)) for a in axes_all}
        _close(part2)

        return {
            "channel_count": len(chs_now),
            "all_axes_assigned": all(assigned_now.values()),
            "assigned_count": sum(1 for v in assigned_now.values() if v),
            "channel_count_reopened": len(chs_re),
            "all_axes_assigned_reopened": all(assigned_re.values()),
            "assigned_reopened": assigned_re,
        }
    finally:
        try:
            s.ApplicationSwitchImmediate("UG_APP_GATEWAY")
        except Exception:
            pass
