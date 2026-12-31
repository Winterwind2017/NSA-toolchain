# -*- coding: utf-8 -*-
"""声明式 Feature Graph → 原生 NX .prt 编译器（支持 UndoMark 事务回滚与拓扑选择器）。

让 Agent 用一份结构化 JSON 描述完整机械零件（基准→草图→拉伸/旋转/孔/倒角/圆角/阵列/
镜像/钣金/属性/表达式/导出），在单个 NX 会话中一次原子执行并返回全量几何读数与体检诊断。
"""

from __future__ import annotations

import importlib
import math
import os
import shutil
import tempfile
from typing import Any

import NXOpen
import NXOpen.Features
import NXOpen.GeometricUtilities

from . import topology as topo_mod


def _P(v):
    return NXOpen.Point3d(float(v[0]), float(v[1]), float(v[2]))


def _V(v):
    return NXOpen.Vector3d(float(v[0]), float(v[1]), float(v[2]))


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


def _mass(part, bodies) -> dict[str, Any]:
    if not bodies:
        return {"volume_mm3": 0.0, "area_mm2": 0.0, "centroid": None}
    u = part.UnitCollection.FindObject("MilliMeter")
    mb = part.MeasureManager.NewMassProperties([u], 0.99, list(bodies))
    c = mb.Centroid
    return {
        "volume_mm3": round(float(mb.Volume), 4),
        "area_mm2": round(float(mb.Area), 4),
        "centroid": [round(float(c.X), 4), round(float(c.Y), 4), round(float(c.Z), 4)],
    }


def _resolve_body(part, nodes: dict[str, Any], body_ref: Any = None):
    if body_ref is not None:
        if isinstance(body_ref, str) and body_ref in nodes:
            obj = nodes[body_ref]
            if hasattr(obj, "GetBodies"):
                bs = list(obj.GetBodies())
                if bs:
                    return bs[0]
            if isinstance(obj, NXOpen.Body):
                return obj
        if isinstance(body_ref, int):
            bs = _live_bodies(part)
            return bs[body_ref]
    bs = _live_bodies(part)
    if not bs:
        raise RuntimeError("Work part has no solid body")
    return bs[0]


def _bool_enum(name: str):
    key = str(name or "create").strip().lower()
    m = {
        "create": NXOpen.Features.Feature.BooleanType.Create,
        "unite": NXOpen.Features.Feature.BooleanType.Unite,
        "subtract": NXOpen.Features.Feature.BooleanType.Subtract,
        "intersect": NXOpen.Features.Feature.BooleanType.Intersect,
    }
    if key not in m:
        raise ValueError("Unsupported boolean op: %r" % name)
    return m[key]


def _geo_bool_enum(name: str):
    key = str(name or "create").strip().lower()
    m = {
        "create": NXOpen.GeometricUtilities.BooleanOperation.BooleanType.Create,
        "unite": NXOpen.GeometricUtilities.BooleanOperation.BooleanType.Unite,
        "subtract": NXOpen.GeometricUtilities.BooleanOperation.BooleanType.Subtract,
        "intersect": NXOpen.GeometricUtilities.BooleanOperation.BooleanType.Intersect,
    }
    if key not in m:
        raise ValueError("Unsupported boolean op: %r" % name)
    return m[key]


def _step_settings_file(fmt: str) -> str | None:
    base = os.environ.get("UGII_BASE_DIR", r"D:\Program Files\Siemens\DesigncenterNX2512")
    mapping = {
        "step203": os.path.join(base, "STEP203UG", "ugstep203.def"),
        "step": os.path.join(base, "STEP214UG", "ugstep214.def"),
        "step214": os.path.join(base, "STEP214UG", "ugstep214.def"),
        "step242": os.path.join(base, "TRANSLATORS", "step242", "ugstep242.def"),
    }
    cand = mapping.get(fmt)
    return cand if (cand and os.path.isfile(cand)) else None


def _needs_ascii_relay(path: str) -> bool:
    return (not path.isascii()) or (" " in path)


def _safe_out_path(workdir: str, raw_path: str, allow_abs: bool = True) -> str:
    if not raw_path or not isinstance(raw_path, str):
        raise ValueError("path must be non-empty string")
    if "\0" in raw_path:
        raise ValueError("path contains null byte")
    if os.path.isabs(raw_path):
        if not allow_abs:
            raise PermissionError("absolute paths are disabled in strict sandbox mode")
        target = os.path.abspath(raw_path)
    else:
        target = os.path.abspath(os.path.join(workdir, raw_path))
    wd = os.path.abspath(workdir)
    # 防止相对路径穿越工作目录
    if not os.path.isabs(raw_path) and os.path.commonpath([wd, target]) != wd:
        raise PermissionError("Relative path escapes workdir: %r" % raw_path)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    return target


def execute_feature_graph(
    spec: dict[str, Any],
    part=None,
    workdir: str | None = None,
    atomic: bool = True,
    allow_abs: bool = True,
) -> dict[str, Any]:
    """编译并执行声明式特征图；任一节点失败时通过 UndoMark 原子回滚。"""
    s = NXOpen.Session.GetSession()
    wd = os.path.abspath(workdir or os.getcwd())
    os.makedirs(wd, exist_ok=True)

    created_part = False
    if part is None:
        pname = str(spec.get("part_name") or "fg_part")
        if not pname.lower().endswith(".prt"):
            pname += ".prt"
        ppath = _safe_out_path(wd, pname, allow_abs=allow_abs)
        if os.path.exists(ppath):
            os.remove(ppath)
        units_str = str(spec.get("units", "mm")).lower()
        units = NXOpen.Part.Units.Inches if units_str in ("in", "inch", "inches") else NXOpen.Part.Units.Millimeters
        part = s.Parts.NewDisplay(ppath, units)
        s.Parts.SetWork(part)
        created_part = True

    features_spec = spec.get("features") or spec.get("nodes") or []
    if not isinstance(features_spec, list):
        raise ValueError("spec.features must be a list")

    mark = s.SetUndoMark(NXOpen.Session.MarkVisibility.Visible, "nxkit_feature_graph") if atomic else None
    nodes: dict[str, Any] = {}
    step_logs: list[dict[str, Any]] = []
    exports: list[dict[str, Any]] = []

    try:
        for idx, node in enumerate(features_spec):
            if not isinstance(node, dict):
                raise ValueError("Feature node #%d must be an object" % idx)
            nid = str(node.get("id") or ("node_%d" % idx))
            op = str(node.get("op") or "").strip().lower()
            if not op:
                raise ValueError("Feature node %r missing 'op'" % nid)

            if op == "block":
                origin = node.get("origin", [0.0, 0.0, 0.0])
                size = node.get("size") or [node.get("length", 100.0), node.get("width", 50.0), node.get("height", 20.0)]
                b = part.Features.CreateBlockFeatureBuilder(NXOpen.Features.Feature.Null)
                try:
                    b.SetOriginAndLengths(_P(origin), str(size[0]), str(size[1]), str(size[2]))
                    bop = node.get("boolean", "create")
                    if str(bop).lower() != "create":
                        tgt = _resolve_body(part, nodes, node.get("target"))
                        b.SetBooleanOperationAndTarget(_bool_enum(bop), tgt)
                    feat = b.CommitFeature()
                    feat.SetName(nid)
                finally:
                    b.Destroy()
                nodes[nid] = feat
                step_logs.append({"id": nid, "op": op, "feature": feat.JournalIdentifier})

            elif op == "cylinder":
                origin = node.get("origin", [0.0, 0.0, 0.0])
                direction = node.get("direction", [0.0, 0.0, 1.0])
                b = part.Features.CreateCylinderBuilder(NXOpen.Features.Feature.Null)
                try:
                    b.Type = NXOpen.Features.CylinderBuilder.Types.AxisDiameterAndHeight
                    b.Axis = part.Axes.CreateAxis(
                        _P(origin), _V(direction), NXOpen.SmartObject.UpdateOption.WithinModeling
                    )
                    b.Diameter.RightHandSide = str(node["diameter"])
                    b.Height.RightHandSide = str(node["height"])
                    bop = node.get("boolean", "create")
                    if str(bop).lower() != "create":
                        tgt = _resolve_body(part, nodes, node.get("target"))
                        b.BooleanOption.Type = _geo_bool_enum(bop)
                        b.BooleanOption.SetTargetBodies([tgt])
                    feat = b.CommitFeature()
                    feat.SetName(nid)
                finally:
                    b.Destroy()
                nodes[nid] = feat
                step_logs.append({"id": nid, "op": op, "feature": feat.JournalIdentifier})

            elif op == "hole":
                tgt = _resolve_body(part, nodes, node.get("target"))
                origin = node["origin"]
                direction = node.get("direction", [0.0, 0.0, -1.0])
                cb = part.Features.CreateCylinderBuilder(NXOpen.Features.Feature.Null)
                try:
                    cb.Type = NXOpen.Features.CylinderBuilder.Types.AxisDiameterAndHeight
                    cb.Axis = part.Axes.CreateAxis(
                        _P(origin), _V(direction), NXOpen.SmartObject.UpdateOption.WithinModeling
                    )
                    cb.Diameter.RightHandSide = str(node["diameter"])
                    cb.Height.RightHandSide = str(node["depth"])
                    cb.BooleanOption.Type = NXOpen.GeometricUtilities.BooleanOperation.BooleanType.Subtract
                    cb.BooleanOption.SetTargetBodies([tgt])
                    feat = cb.CommitFeature()
                    feat.SetName(nid)
                finally:
                    cb.Destroy()
                if node.get("counterbore_diameter") and node.get("counterbore_depth"):
                    cb2 = part.Features.CreateCylinderBuilder(NXOpen.Features.Feature.Null)
                    try:
                        cb2.Type = NXOpen.Features.CylinderBuilder.Types.AxisDiameterAndHeight
                        cb2.Axis = part.Axes.CreateAxis(
                            _P(origin), _V(direction), NXOpen.SmartObject.UpdateOption.WithinModeling
                        )
                        cb2.Diameter.RightHandSide = str(node["counterbore_diameter"])
                        cb2.Height.RightHandSide = str(node["counterbore_depth"])
                        cb2.BooleanOption.Type = NXOpen.GeometricUtilities.BooleanOperation.BooleanType.Subtract
                        cb2.BooleanOption.SetTargetBodies([tgt])
                        cb2.CommitFeature()
                    finally:
                        cb2.Destroy()
                nodes[nid] = feat
                step_logs.append({"id": nid, "op": op, "feature": feat.JournalIdentifier})

            elif op == "sketch":
                plane_name = str(node.get("plane", "XY")).upper()
                offset = float(node.get("offset", 0.0))
                if plane_name == "XY":
                    p_orig, p_norm, p_x, p_y = [0, 0, offset], [0, 0, 1], [1, 0, 0], [0, 1, 0]
                elif plane_name == "XZ":
                    p_orig, p_norm, p_x, p_y = [0, offset, 0], [0, 1, 0], [1, 0, 0], [0, 0, 1]
                elif plane_name == "YZ":
                    p_orig, p_norm, p_x, p_y = [offset, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]
                else:
                    raise ValueError("Unsupported plane: %r" % plane_name)

                def _to3d(u, v):
                    return _P([
                        p_orig[i] + float(u) * p_x[i] + float(v) * p_y[i]
                        for i in range(3)
                    ])

                sb = part.Sketches.CreateSketchInPlaceBuilder2(NXOpen.Sketch.Null)
                try:
                    sb.PlaneOption = NXOpen.Sketch.PlaneOption.Inferred
                    pl = part.Planes.CreatePlane(_P(p_orig), _V(p_norm), NXOpen.SmartObject.UpdateOption.WithinModeling)
                    sb.PlaneOrFace.Value = pl
                    sk = sb.Commit()
                finally:
                    sb.Destroy()
                sk.Activate(NXOpen.Sketch.ViewReorient.FalseValue)
                for ent in node.get("entities") or []:
                    et = str(ent.get("type", "")).lower()
                    if et == "rect":
                        x0, y0 = float(ent.get("x", 0.0)), float(ent.get("y", 0.0))
                        w, h = float(ent["width"]), float(ent["height"])
                        corners = [(x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)]
                        for i in range(4):
                            ln = part.Curves.CreateLine(_to3d(*corners[i]), _to3d(*corners[(i + 1) % 4]))
                            sk.AddGeometry(ln, NXOpen.Sketch.InferConstraintsOption.InferNoConstraints)
                    elif et == "line":
                        ln = part.Curves.CreateLine(_to3d(*ent["start"]), _to3d(*ent["end"]))
                        sk.AddGeometry(ln, NXOpen.Sketch.InferConstraintsOption.InferNoConstraints)
                    elif et == "circle":
                        cx, cy = ent["center"]
                        arc = part.Curves.CreateArc(_to3d(cx, cy), _V(p_x), _V(p_y), float(ent["radius"]), 0.0, 2.0 * math.pi)
                        sk.AddGeometry(arc, NXOpen.Sketch.InferConstraintsOption.InferNoConstraints)
                    elif et == "arc":
                        cx, cy = ent["center"]
                        a0 = math.radians(float(ent.get("start_deg", 0.0)))
                        a1 = math.radians(float(ent.get("end_deg", 180.0)))
                        arc = part.Curves.CreateArc(_to3d(cx, cy), _V(p_x), _V(p_y), float(ent["radius"]), a0, a1)
                        sk.AddGeometry(arc, NXOpen.Sketch.InferConstraintsOption.InferNoConstraints)
                    else:
                        raise ValueError("Unsupported sketch entity type: %r" % et)
                sk.Deactivate(NXOpen.Sketch.ViewReorient.FalseValue, NXOpen.Sketch.UpdateLevel.Model)
                nodes[nid] = sk
                step_logs.append({"id": nid, "op": op, "sketch": sk.Name})

            elif op == "extrude":
                sk = nodes[node["sketch"]]
                geom = list(sk.GetAllGeometry())
                sec = part.Sections.CreateSection(0.00095, 0.001, 0.5)
                eb = part.Features.CreateExtrudeBuilder(NXOpen.Features.Feature.Null)
                try:
                    sec.AllowSelfIntersection(False)
                    sec.AddToSection(
                        [part.ScRuleFactory.CreateRuleCurveDumb(geom)],
                        geom[0], NXOpen.NXObject.Null, NXOpen.NXObject.Null,
                        _P([0, 0, 0]), NXOpen.Section.Mode.Create, False,
                    )
                    eb.Section = sec
                    dvec = node.get("direction", [0.0, 0.0, 1.0])
                    eb.Direction = part.Directions.CreateDirection(
                        _P([0, 0, 0]), _V(dvec), NXOpen.SmartObject.UpdateOption.WithinModeling
                    )
                    eb.Limits.StartExtend.Value.RightHandSide = str(node.get("start", 0.0))
                    eb.Limits.EndExtend.Value.RightHandSide = str(node["end"])
                    if node.get("draft_angle_deg"):
                        eb.Draft.DraftOption = NXOpen.GeometricUtilities.SimpleDraft.SimpleDraftType.SimpleFromStart
                        eb.Draft.FrontDraftAngle.RightHandSide = str(node["draft_angle_deg"])
                    bop = str(node.get("boolean", "create")).lower()
                    eb.BooleanOperation.Type = _geo_bool_enum(bop)
                    if bop != "create":
                        eb.BooleanOperation.SetTargetBodies([_resolve_body(part, nodes, node.get("target"))])
                    feat = eb.CommitFeature()
                    feat.SetName(nid)
                finally:
                    eb.Destroy()
                nodes[nid] = feat
                step_logs.append({"id": nid, "op": op, "feature": feat.JournalIdentifier})

            elif op == "boolean":
                tgt = _resolve_body(part, nodes, node["target"])
                tools = [_resolve_body(part, nodes, t) for t in node["tools"]]
                bb = part.Features.CreateBooleanBuilder(NXOpen.Features.BooleanFeature.Null)
                try:
                    bb.Operation = _bool_enum(node["operation"])
                    bb.Target = tgt
                    bb.RetainTarget = bool(node.get("retain_target", False))
                    bb.RetainTool = bool(node.get("retain_tool", False))
                    bb.Tools.Add(tools)
                    feat = bb.CommitFeature()
                    feat.SetName(nid)
                finally:
                    bb.Destroy()
                nodes[nid] = feat
                step_logs.append({"id": nid, "op": op, "feature": feat.JournalIdentifier})

            elif op == "fillet":
                body = _resolve_body(part, nodes, node.get("body"))
                if node.get("all_edges"):
                    edges = list(body.GetEdges())
                else:
                    res = topo_mod.resolve_topology(
                        body, "edge", node["edge_selector"], unique=bool(node.get("unique", False))
                    )
                    edges = res["objects"]
                eb = part.Features.CreateEdgeBlendBuilder(NXOpen.Features.Feature.Null)
                try:
                    sc = part.ScCollectors.CreateCollector()
                    sc.AddRules([part.ScRuleFactory.CreateRuleEdgeDumb(edges)])
                    eb.AddChainset(sc, str(node["radius"]))
                    feat = eb.CommitFeature()
                    feat.SetName(nid)
                finally:
                    eb.Destroy()
                nodes[nid] = feat
                step_logs.append({"id": nid, "op": op, "edge_count": len(edges), "feature": feat.JournalIdentifier})

            elif op == "chamfer":
                body = _resolve_body(part, nodes, node.get("body"))
                if node.get("all_edges"):
                    edges = list(body.GetEdges())
                else:
                    res = topo_mod.resolve_topology(
                        body, "edge", node["edge_selector"], unique=bool(node.get("unique", False))
                    )
                    edges = res["objects"]
                cb = part.Features.CreateChamferBuilder(NXOpen.Features.Feature.Null)
                try:
                    sc = part.ScCollectors.CreateCollector()
                    sc.AddRules([part.ScRuleFactory.CreateRuleEdgeDumb(edges)])
                    cb.SmartCollector = sc
                    cb.FirstOffset = str(node["distance"])
                    cb.SecondOffset = str(node.get("distance2", node["distance"]))
                    feat = cb.CommitFeature()
                    feat.SetName(nid)
                finally:
                    cb.Destroy()
                nodes[nid] = feat
                step_logs.append({"id": nid, "op": op, "edge_count": len(edges), "feature": feat.JournalIdentifier})

            elif op == "shell":
                body = _resolve_body(part, nodes, node.get("body"))
                res = topo_mod.resolve_topology(
                    body, "face", node["pierce_face_selector"], unique=bool(node.get("unique", True))
                )
                sb = part.Features.CreateShellBuilder(NXOpen.Features.Feature.Null)
                try:
                    sb.DefaultThickness.RightHandSide = str(node["thickness"])
                    sb.RemovedFacesCollector.AddRules([part.ScRuleFactory.CreateRuleFaceDumb(res["objects"])])
                    feat = sb.CommitFeature()
                    feat.SetName(nid)
                finally:
                    sb.Destroy()
                nodes[nid] = feat
                step_logs.append({"id": nid, "op": op, "feature": feat.JournalIdentifier})

            elif op == "delete_body":
                body = _resolve_body(part, nodes, node["body"])
                db = part.Features.CreateDeleteBodyBuilder(NXOpen.Features.DeleteBody.Null)
                try:
                    sc = part.ScCollectors.CreateCollector()
                    sc.AddRules([part.ScRuleFactory.CreateRuleBodyDumb([body])])
                    db.BodyToDelete = sc
                    feat = db.CommitFeature()
                finally:
                    db.Destroy()
                nodes[nid] = feat
                step_logs.append({"id": nid, "op": op, "deleted": True})

            elif op == "sheet_metal_tab":
                sm_mod = importlib.import_module("NXOpen.Features.SheetMetal")

                sk = nodes[node["sketch"]]
                geom = list(sk.GetAllGeometry())
                sec = part.Sections.CreateSection(0.00095, 0.001, 0.5)
                tb = part.Features.SheetmetalManager.CreateTabFeatureBuilder(NXOpen.Features.Feature.Null)
                try:
                    sec.AllowSelfIntersection(False)
                    sec.AddToSection(
                        [part.ScRuleFactory.CreateRuleCurveDumb(geom)],
                        geom[0], NXOpen.NXObject.Null, NXOpen.NXObject.Null,
                        _P([0, 0, 0]), NXOpen.Section.Mode.Create, False,
                    )
                    tb.SetApplicationContext(sm_mod.ApplicationContext.NxSheetMetal)
                    tb.IsSecondary = False
                    tb.Sketch = sk.Feature
                    tb.Section = sec
                    tb.Thickness.RightHandSide = str(node["thickness"])
                    feat = tb.CommitFeature()
                    feat.SetName(nid)
                finally:
                    tb.Destroy()
                    sec.Destroy()
                nodes[nid] = feat
                step_logs.append({"id": nid, "op": op, "feature": feat.JournalIdentifier})

            elif op == "sheet_metal_flange":
                sm_mod = importlib.import_module("NXOpen.Features.SheetMetal")

                body = _resolve_body(part, nodes, node.get("body"))
                res = topo_mod.resolve_topology(body, "edge", node["edge_selector"], unique=True)
                afb = part.Features.SheetmetalManager.CreateAdvancedFlangeBuilder(NXOpen.Features.Feature.Null)
                try:
                    afb.SetApplicationContext(sm_mod.ApplicationContext.NxSheetMetal)
                    afb.Edges.ReplaceRules([part.ScRuleFactory.CreateRuleEdgeDumb(res["objects"])], False)
                    afb.Type = sm_mod.AdvancedFlangeBuilder.Types.ByValue
                    afb.LengthReference = sm_mod.AdvancedFlangeBuilder.LengthReferences.Web
                    afb.Inset = sm_mod.AdvancedFlangeBuilder.Insets.MaterialInside
                    afb.Length.RightHandSide = str(node["length"])
                    afb.Angle.RightHandSide = str(node.get("angle_deg", 90.0))
                    afb.BendOptions.UseGlobalBendRadius = False
                    afb.BendOptions.BendRadius.RightHandSide = str(node.get("bend_radius", 2.0))
                    feat = afb.CommitFeature()
                    feat.SetName(nid)
                finally:
                    afb.Destroy()
                nodes[nid] = feat
                step_logs.append({"id": nid, "op": op, "feature": feat.JournalIdentifier})

            elif op == "set_expression":
                expr = part.Expressions.FindObject(str(node["name"]))
                expr.RightHandSide = str(node["formula"])
                um = s.SetUndoMark(NXOpen.Session.MarkVisibility.Invisible, "expr_update")
                s.UpdateManager.DoUpdate(um)
                step_logs.append({"id": nid, "op": op, "name": expr.Name, "value": float(expr.Value)})

            elif op == "set_attribute":
                val = node["value"]
                title = str(node["title"])
                if isinstance(val, bool):
                    part.SetUserAttribute(title, -1, val, NXOpen.Update.Option.Now)
                elif isinstance(val, int):
                    part.SetUserAttribute(title, -1, val, NXOpen.Update.Option.Now)
                elif isinstance(val, float):
                    part.SetUserAttribute(title, -1, val, NXOpen.Update.Option.Now)
                else:
                    part.SetUserAttribute(title, -1, str(val), NXOpen.Update.Option.Now)
                step_logs.append({"id": nid, "op": op, "title": title})

            elif op == "export":
                fmt = str(node.get("format", "step")).lower()
                out_p = _safe_out_path(wd, node["path"], allow_abs=allow_abs)
                if os.path.exists(out_p):
                    os.remove(out_p)
                if fmt in ("step", "step214", "step203", "step242"):
                    # 必须先保存零件并绑定导出专用 ugstep*.def + LayerMask + ObjectTypes.Solids，
                    # 否则 NX StepCreator 会静默写出仅 2.2 KB 无任何 MANIFOLD_SOLID_BREP 的空壳 STEP！
                    # 若输入或输出路径含中文/空格，经纯 ASCII 临时目录中转防止外部翻译器失败。
                    part.Save(
                        NXOpen.BasePart.SaveComponents.TrueValue,
                        NXOpen.BasePart.CloseAfterSave.FalseValue,
                    )
                    src_prt = str(part.FullPath)
                    relay_dir = None
                    in_eff, out_eff = src_prt, out_p
                    if _needs_ascii_relay(src_prt) or _needs_ascii_relay(out_p):
                        relay_dir = tempfile.mkdtemp(prefix="nxkit_stp_")
                        in_eff = os.path.join(relay_dir, "in_part.prt")
                        out_eff = os.path.join(relay_dir, "out_part.stp")
                        shutil.copy2(src_prt, in_eff)
                    ex = s.DexManager.CreateStepCreator()
                    try:
                        ex.ExportDestination = NXOpen.BaseCreator.ExportDestinationOption.NativeFileSystem
                        ex.ExportFrom = NXOpen.StepCreator.ExportFromOption.ExistingPart
                        ex.InputFile = in_eff
                        ex.OutputFile = out_eff
                        if fmt == "step203":
                            ex.ExportAs = NXOpen.StepCreator.ExportAsOption.Ap203
                        elif fmt == "step242":
                            ex.ExportAs = NXOpen.StepCreator.ExportAsOption.Ap242
                        else:
                            ex.ExportAs = NXOpen.StepCreator.ExportAsOption.Ap214
                        ex.ExportSolidsAndSurfacesAs = NXOpen.StepCreator.ExportSolidsAndSurfacesAsOption.Precise
                        ex.FileSaveFlag = False
                        ex.LayerMask = "1-256"
                        ex.ColorAndLayers = True
                        sfile = _step_settings_file(fmt)
                        if sfile:
                            ex.SettingsFile = sfile
                        ex.ObjectTypes.Solids = True
                        ex.ObjectTypes.Surfaces = True
                        ex.ObjectTypes.Curves = True
                        ex.ProcessHoldFlag = True
                        ex.Commit()
                    finally:
                        ex.Destroy()
                        if relay_dir:
                            if os.path.isfile(out_eff):
                                shutil.move(out_eff, out_p)
                            shutil.rmtree(relay_dir, ignore_errors=True)
                elif fmt == "stl":
                    ex = s.DexManager.CreateStlCreator()
                    try:
                        ex.OutputFile = out_p
                        ex.ExportSelectionBlock.Add(_live_bodies(part))
                        ex.Commit()
                    finally:
                        ex.Destroy()
                elif fmt == "parasolid":
                    ex = s.DexManager.CreateParasolidExporter()
                    try:
                        ex.ExportFrom = NXOpen.ParasolidExporter.ExportFromOption.DisplayedPart
                        ex.ObjectTypes.Solids = True
                        ex.OutputFile = out_p
                        ex.Commit()
                    finally:
                        ex.Destroy()
                else:
                    raise ValueError("Unsupported export format: %r" % fmt)
                exists = os.path.isfile(out_p)
                size = os.path.getsize(out_p) if exists else 0
                has_brep = None
                if exists and fmt.startswith("step"):
                    txt = open(out_p, "r", encoding="latin-1", errors="ignore").read()
                    has_brep = ("MANIFOLD_SOLID_BREP" in txt) and ("ADVANCED_FACE" in txt)
                exports.append({
                    "id": nid,
                    "format": fmt,
                    "path": out_p,
                    "exists": exists,
                    "bytes": size,
                    "has_brep": has_brep,
                })
                step_logs.append({"id": nid, "op": op, "format": fmt, "path": out_p})

            elif op == "measure":
                m = _mass(part, _live_bodies(part))
                step_logs.append({"id": nid, "op": op, "mass": m})

            else:
                raise ValueError("Unsupported feature graph op: %r" % op)

        # 可选保存
        saved_path = None
        if spec.get("save_path"):
            saved_path = _safe_out_path(wd, str(spec["save_path"]), allow_abs=allow_abs)
            if os.path.exists(saved_path):
                os.remove(saved_path)
            part.SaveAs(saved_path)
        elif created_part and bool(spec.get("save", True)):
            part.Save(NXOpen.BasePart.SaveComponents.TrueValue, NXOpen.BasePart.CloseAfterSave.FalseValue)
            saved_path = getattr(part, "FullPath", None)

        bodies = _live_bodies(part)
        m = _mass(part, bodies)
        faces = sum(len(list(b.GetFaces())) for b in bodies)
        edges = sum(len(list(b.GetEdges())) for b in bodies)
        return {
            "ok": True,
            "part_name": getattr(part, "Leaf", str(part.Name)),
            "saved_path": saved_path,
            "body_count": len(bodies),
            "faces": faces,
            "edges": edges,
            "volume_mm3": m["volume_mm3"],
            "area_mm2": m["area_mm2"],
            "centroid": m["centroid"],
            "steps_executed": len(step_logs),
            "steps": step_logs,
            "exports": exports,
        }
    except Exception:
        if atomic and mark is not None:
            try:
                s.UndoToMark(mark, None)
            except Exception:
                pass
        raise
    finally:
        if created_part and bool(spec.get("close_after", False)):
            try:
                part.Close(
                    NXOpen.BasePart.CloseWholeTree.TrueValue,
                    NXOpen.BasePart.CloseModified.CloseModified,
                    None,
                )
            except Exception:
                pass
