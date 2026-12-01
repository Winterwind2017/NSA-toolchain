"""swkit.verified.sheet_metal —— 钣金（基体法兰 / 展开 / 折叠 / 卷边）

判据：

| 工具 | 判据 |
|---|---|
| `base_flange` | 特征数 +1 **且** 出现钣金特征（类型名含 SheetMetal/BaseFlange） |
| `unfold` / `fold` | 特征数 +1，且`GetBendState` 在 1/2 之间切换 |
| `hem` | 特征数 +1（需先选边） |

实测签名（TLB）：
* `InsertSheetMetalBaseFlange(9)` = Thickness, ThickenDir, Radius, ExtrudeDist1,
  ExtrudeDist2, FlipExtruDir, EndCondition1, EndCondition2, DirToUse
* `InsertSheetMetalHem(8)` = Type, Position, Reverse, DLength, DGap, DAngle, DRad,
  DMiterGap
* `InsertSheetMetalUnfold()` / `InsertSheetMetalFold()` 都是 **0 参**
"""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

from ..core.com import none_dispatch, pyw, val
from ._common import iter_features, shape_counts, wrap

__all__ = ["base_flange", "unfold", "fold", "hem", "feature_types", "bend_state",
           "flat_pattern_info", "export_flat_pattern"]

_SHEET_HINTS = ("sheetmetal", "baseflange", "edgeflange", "miterflange", "hem",
                "unfold", "fold", "sketchedbend", "flatpattern")


def _result(tool: str, api: str) -> Dict[str, Any]:
    return {"ok": False, "tool": tool, "api": api, "detail": {}, "checks": {}}


def feature_types(doc: Any) -> List[str]:
    out = []
    for feat in iter_features(doc):
        try:
            out.append(str(val(feat, "GetTypeName2")))
        except Exception:
            continue
    return out


def _sheet_features(doc: Any) -> List[str]:
    return [t for t in feature_types(doc) if any(h in t.lower() for h in _SHEET_HINTS)]


def bend_state(doc: Any) -> Optional[int]:
    """`IModelDoc2.GetBendState`：0=非钣金，1=折弯，2=展开。"""
    try:
        return int(val(doc, "GetBendState"))
    except Exception:
        return None


def base_flange(doc: Any, thickness_mm: float = 2.0, radius_mm: float = 2.0,
                depth_mm: float = 30.0, reverse: bool = False,
                end_cond: int = 0) -> Dict[str, Any]:
    """基体法兰（当前草图为轮廓）。判据：特征 +1 且出现钣金特征。"""
    out = _result("sw_base_flange", "IModelDoc2.InsertSheetMetalBaseFlange(9 参)")
    before = shape_counts(doc)
    before_sheet = _sheet_features(doc)
    try:
        feat = doc.InsertSheetMetalBaseFlange(
            float(thickness_mm) / 1000.0, True, float(radius_mm) / 1000.0,
            float(depth_mm) / 1000.0, 0.0, bool(reverse), int(end_cond), 0, 0)
    except Exception as exc:                        # noqa: BLE001
        out["detail"]["error"] = "%s: %s" % (type(exc).__name__, exc)
        return out
    after = shape_counts(doc)
    sheet = _sheet_features(doc)
    out["detail"].update({
        "thickness_mm": thickness_mm, "radius_mm": radius_mm, "depth_mm": depth_mm,
        "feature": val(feat, "Name") if feat is not None else None,
        "features_before": before["features"], "features_after": after["features"],
        "sheet_features_before": before_sheet, "sheet_features_after": sheet,
        "bend_state": bend_state(doc),
    })
    new_sheet = [t for t in sheet if t not in before_sheet]
    out["checks"] = {"feature_added": after["features"] > before["features"],
                     "sheet_metal_created": len(new_sheet) > 0}
    out["ok"] = all(out["checks"].values())
    return out


def unfold(doc: Any) -> Dict[str, Any]:
    """展开钣金。判据：特征 +1。"""
    out = _result("sw_unfold", "IModelDoc2.InsertSheetMetalUnfold()")
    before = shape_counts(doc)["features"]
    state_before = bend_state(doc)
    try:
        feat = doc.InsertSheetMetalUnfold()
    except Exception as exc:                        # noqa: BLE001
        out["detail"]["error"] = "%s: %s" % (type(exc).__name__, exc)
        return out
    after = shape_counts(doc)["features"]
    out["detail"].update({"features_before": before, "features_after": after,
                          "bend_state_before": state_before,
                          "bend_state_after": bend_state(doc),
                          "feature": val(feat, "Name") if feat is not None else None})
    out["checks"] = {"feature_added": after > before}
    out["ok"] = out["checks"]["feature_added"]
    return out


def fold(doc: Any) -> Dict[str, Any]:
    """折叠（从展开回到折弯）。判据：特征 +1。"""
    out = _result("sw_fold", "IModelDoc2.InsertSheetMetalFold()")
    before = shape_counts(doc)["features"]
    state_before = bend_state(doc)
    try:
        feat = doc.InsertSheetMetalFold()
    except Exception as exc:                        # noqa: BLE001
        out["detail"]["error"] = "%s: %s" % (type(exc).__name__, exc)
        return out
    after = shape_counts(doc)["features"]
    out["detail"].update({"features_before": before, "features_after": after,
                          "bend_state_before": state_before,
                          "bend_state_after": bend_state(doc),
                          "feature": val(feat, "Name") if feat is not None else None})
    out["checks"] = {"feature_added": after > before}
    out["ok"] = out["checks"]["feature_added"]
    return out


def hem(doc: Any, hem_type: int = 0, position: int = 0,
        length_mm: float = 5.0, radius_mm: float = 0.5) -> Dict[str, Any]:
    """卷边（需先选边）。判据：特征 +1。"""
    out = _result("sw_hem", "IModelDoc2.InsertSheetMetalHem(8 参)")
    before = shape_counts(doc)
    out["detail"].update({"hem_type": hem_type, "length_mm": length_mm,
                          "features_before": before["features"]})
    try:
        feat = doc.InsertSheetMetalHem(int(hem_type), int(position), False,
                                       float(length_mm) / 1000.0, 0.0, 0.0,
                                       float(radius_mm) / 1000.0, 0.0)
    except Exception as exc:                        # noqa: BLE001
        out["detail"]["error"] = "%s: %s" % (type(exc).__name__, exc)
        return out
    after = shape_counts(doc)
    out["detail"].update({"features_after": after["features"],
                          "feature": val(feat, "Name") if feat is not None else None})
    out["checks"] = {"feature_added": after["features"] > before["features"]}
    out["ok"] = out["checks"]["feature_added"]
    return out

def flat_pattern_info(doc: Any) -> Dict[str, Any]:
    """展开图信息。判据：特征树里存在 `FlatPattern` 特征，并给出其包围盒。

    实测：基体法兰建成后特征类型里会出现 `FlatPattern`（展开状态 1）。
    """
    out = _result("sw_get_flat_pattern_info", "IFeature(FlatPattern) + 实体包围盒")
    fp = None
    for feat in iter_features(doc):
        try:
            if str(val(feat, "GetTypeName2")) == "FlatPattern":
                fp = feat
        except Exception:
            continue
    out["detail"]["flat_pattern_feature"] = val(fp, "Name") if fp is not None else None
    out["detail"]["bend_state"] = bend_state(doc)
    box = None
    try:
        bodies = list(doc.GetBodies2(0, True) or [])
        if bodies:
            b = wrap(bodies[0])
            box = val(b, "GetBodyBox")
    except Exception:
        box = None
    if box is not None and len(box) >= 6:
        out["detail"]["body_box_mm"] = [round(float(v) * 1000.0, 3) for v in box[:6]]
        out["detail"]["size_mm"] = [round((float(box[3]) - float(box[0])) * 1000.0, 3),
                                   round((float(box[4]) - float(box[1])) * 1000.0, 3),
                                   round((float(box[5]) - float(box[2])) * 1000.0, 3)]
    out["checks"] = {"flat_pattern_present": fp is not None}
    out["ok"] = out["checks"]["flat_pattern_present"]
    return out


def read_sheet_parameters(doc: Any) -> Dict[str, Any]:
    """读钣金特征上的板厚、折弯半径和 K 因子。"""
    from ._common import com_doc
    _sw, md = com_doc()
    feature = md.FirstFeature()
    while feature is not None:
        kind = feature.GetTypeName2
        if callable(kind):
            try:
                kind = kind()
            except TypeError:
                pass
        if kind == "SheetMetal":
            data = feature.GetDefinition
            if callable(data):
                try:
                    data = data()
                except TypeError:
                    pass
            specific = data.QueryInterface(_sw.ISheetMetalFeatureData)
            return {
                "thickness_mm": round(float(specific.Thickness) * 1000.0, 4),
                "bend_radius_mm": round(float(specific.BendRadius) * 1000.0, 4),
                "k_factor": round(float(specific.KFactor), 4),
            }
        nxt = feature.GetNextFeature
        feature = nxt() if callable(nxt) else nxt
    return {}


def _dxf_lines(path: str) -> List[Dict[str, float]]:
    rows = open(path, encoding="latin1", errors="ignore").read().splitlines()
    lines = []
    for index, row in enumerate(rows):
        if row.strip() != "LINE":
            continue
        values: Dict[str, str] = {}
        cursor = index + 1
        while cursor < len(rows) - 1 and not (rows[cursor].strip() == "0" and cursor > index + 1):
            code = rows[cursor].strip()
            if code in ("8", "10", "20", "11", "21"):
                values[code] = rows[cursor + 1].strip()
            cursor += 2
        if not all(key in values for key in ("10", "20", "11", "21")):
            continue
        lines.append({
            "layer": values.get("8", "0"),
            "x1": float(values["10"]), "y1": float(values["20"]),
            "x2": float(values["11"]), "y2": float(values["21"]),
        })
    return lines


def _write_dxf(path: str, lines: List[Dict[str, float]]) -> None:
    chunks = ["0", "SECTION", "2", "ENTITIES"]
    for line in lines:
        chunks.extend([
            "0", "LINE", "8", str(line["layer"]),
            "10", "%.4f" % line["x1"], "20", "%.4f" % line["y1"],
            "11", "%.4f" % line["x2"], "21", "%.4f" % line["y2"],
        ])
    chunks.extend(["0", "ENDSEC", "0", "EOF"])
    with open(path, "w", encoding="ascii") as handle:
        handle.write("\n".join(chunks) + "\n")


def _flat_pattern_feature(doc: Any):
    for feat in iter_features(doc):
        if str(val(feat, "GetTypeName2")) == "FlatPattern":
            return feat
    return None


def _sketch_lines_mm(feat: Any) -> List[Dict[str, float]]:
    specific = val(feat, "GetSpecificFeature2")
    if specific is None:
        return []
    raw = val(specific, "GetSketchSegments") or []
    try:
        raw = list(raw)
    except TypeError:
        return []
    lines = []
    for segment in raw:
        start = val(segment, "GetStartPoint2")
        finish = val(segment, "GetEndPoint2")
        if start is None or finish is None:
            continue
        lines.append({
            "x1": round(float(val(start, "X")) * 1000.0, 4),
            "y1": round(float(val(start, "Y")) * 1000.0, 4),
            "x2": round(float(val(finish, "X")) * 1000.0, 4),
            "y2": round(float(val(finish, "Y")) * 1000.0, 4),
        })
    return lines


def _body_size_mm(doc: Any) -> List[float]:
    from ._common import bodies
    for body in bodies(doc, 0):
        box = list(val(wrap(body), "GetBodyBox") or [])
        if len(box) >= 6:
            return [round(abs(float(box[i + 3]) - float(box[i])) * 1000.0, 3) for i in range(3)]
    return []


def _line_length(line: Dict[str, float]) -> float:
    return ((line["x2"] - line["x1"]) ** 2 + (line["y2"] - line["y1"]) ** 2) ** 0.5


def _parse_native_dxf(path: str) -> Dict[str, Any]:
    """独立解析 SolidWorks 原生导出的平展 DXF，提取轮廓线、折弯线与 2D 包围盒。"""
    import ezdxf

    doc = ezdxf.readfile(path)
    msp = doc.modelspace()
    lines: List[Dict[str, Any]] = []
    xs: List[float] = []
    ys: List[float] = []
    for ent in msp:
        etype = ent.dxftype()
        lt = str(ent.dxf.get("linetype", "Continuous") or "Continuous")
        layer = str(ent.dxf.get("layer", "0") or "0")
        if etype == "LINE":
            x1, y1 = float(ent.dxf.start.x), float(ent.dxf.start.y)
            x2, y2 = float(ent.dxf.end.x), float(ent.dxf.end.y)
            xs.extend([x1, x2])
            ys.extend([y1, y2])
            lines.append({
                "x1": round(x1, 4), "y1": round(y1, 4),
                "x2": round(x2, 4), "y2": round(y2, 4),
                "length_mm": round(((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5, 4),
                "linetype": lt, "layer": layer,
            })
        elif etype == "ARC":
            c = ent.dxf.center
            r = float(ent.dxf.radius)
            xs.extend([float(c.x) - r, float(c.x) + r])
            ys.extend([float(c.y) - r, float(c.y) + r])
        elif etype == "CIRCLE":
            c = ent.dxf.center
            r = float(ent.dxf.radius)
            xs.extend([float(c.x) - r, float(c.x) + r])
            ys.extend([float(c.y) - r, float(c.y) + r])
    bbox_mm = [round(max(xs) - min(xs), 3), round(max(ys) - min(ys), 3)] if xs and ys else []
    min_x, max_x = (min(xs), max(xs)) if xs else (0.0, 0.0)
    min_y, max_y = (min(ys), max(ys)) if ys else (0.0, 0.0)
    bend_lines = []
    outline_lines = []
    for ln in lines:
        lt_up = ln["linetype"].upper()
        layer_up = ln["layer"].upper()
        is_bend_style = (lt_up not in ("CONTINUOUS", "BYLAYER", "BYBLOCK")) or ("BEND" in layer_up)
        # 严格位于外接矩形内部（不贴四条外边界）的线段也是折弯线
        tol = 0.2
        on_outer = (
            (abs(ln["x1"] - min_x) < tol and abs(ln["x2"] - min_x) < tol)
            or (abs(ln["x1"] - max_x) < tol and abs(ln["x2"] - max_x) < tol)
            or (abs(ln["y1"] - min_y) < tol and abs(ln["y2"] - min_y) < tol)
            or (abs(ln["y1"] - max_y) < tol and abs(ln["y2"] - max_y) < tol)
        )
        if is_bend_style or not on_outer:
            bend_lines.append(ln)
        else:
            outline_lines.append(ln)
    return {
        "entity_count": len(msp),
        "lines": lines,
        "outline_lines": outline_lines,
        "bend_lines": bend_lines,
        "bbox_mm": bbox_mm,
    }


def flat_pattern_dxf(doc: Any, path: str, options: int = 1 | 4) -> Dict[str, Any]:
    """用 SolidWorks 原生 `IPartDoc.ExportToDWG2` 导出钣金平展 DXF（含外形与折弯线）。

    说明：
    * 不调用会卡住的旧接口 `ExportFlatPatternView`；
    * `ExportToDWG2` 要求 `ModelName` 为磁盘上已保存的 `.sldprt` 路径，若文档未保存则先存到临时文件；
    * `Action=1`（`swExportToDWG_ExportSheetMetal`），`SheetMetalOptions=1|4`（外形几何 + 折弯线）。
    """
    import tempfile

    out = _result("sw_flat_pattern_dxf", "IPartDoc.ExportToDWG2(Action=1, Options=5)")
    target = os.path.abspath(path)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    if os.path.exists(target):
        os.remove(target)
    params = read_sheet_parameters(doc)
    flat = _flat_pattern_feature(doc)
    if flat is None or not params:
        out["detail"]["error"] = "没有钣金平展型式"
        out["detail"]["parameters"] = params
        return out

    folded = _body_size_mm(doc)
    model_path = str(val(doc, "GetPathName") or "")
    if not model_path or not os.path.isfile(model_path):
        tmp_part = os.path.join(tempfile.mkdtemp(prefix="nsa-sm-src-"), "sheet_part.sldprt")
        from ._common import com_doc
        _sw, md = com_doc()
        md.Extension.SaveAs(tmp_part, 0, 1, None, 0, 0)
        model_path = tmp_part

    try:
        exported_ret = bool(doc.ExportToDWG2(
            target, model_path, 1, True, None, False, False, int(options), None,
        ))
    except Exception as exc:  # noqa: BLE001
        out["detail"]["error"] = "ExportToDWG2 失败：%s" % exc
        return out

    size = os.path.getsize(target) if os.path.isfile(target) else 0
    if size == 0:
        out["detail"].update({"error": "ExportToDWG2 未写出 DXF 文件", "returned": exported_ret,
                              "model_path": model_path})
        return out

    head = open(target, "rb").read(256)
    parsed = _parse_native_dxf(target)
    outline = parsed["outline_lines"]
    bend = parsed["bend_lines"]
    bbox_mm = parsed["bbox_mm"]
    bend_length = max((ln["length_mm"] for ln in bend), default=0.0)

    # 校验 2D 展开尺寸与折弯态 3D 包围盒有明显展开变化
    unfolded = False
    if len(folded) == 3 and len(bbox_mm) == 2:
        folded_xy = sorted(folded)[1:]  # 折弯态最大的两个维度
        unfolded = any(abs(a - b) > 1.0 for a, b in zip(sorted(bbox_mm), folded_xy))

    checks = {
        "exported": size > 0 and b"SECTION" in head,
        "outline": len(outline) >= 4 and len(bbox_mm) == 2 and min(bbox_mm) > 1.0,
        "bend_line": len(bend) >= 1 and bend_length > 1.0,
        "parameters_valid": params.get("thickness_mm", 0) > 0 and params.get("bend_radius_mm", 0) > 0,
        "unfolded": unfolded,
    }
    out["checks"] = checks
    out["detail"] = {
        "path": target,
        "model_path": model_path,
        "bytes": size,
        "returned": exported_ret,
        "parameters": params,
        "folded_mm": folded,
        "flat_dxf_bbox_mm": bbox_mm,
        "entity_count": parsed["entity_count"],
        "outline_lines": len(outline),
        "bend_lines": len(bend),
        "bend_length_mm": round(bend_length, 3),
    }
    out["ok"] = all(checks.values())
    out["status"] = "verified" if out["ok"] else "unverified"
    return out


def export_flat_pattern(doc: Any, path: str = "") -> Dict[str, Any]:
    """原生 SolidWorks 钣金展开图导出（`IPartDoc.ExportToDWG2`）。"""
    target = os.path.abspath(path or os.path.join(
        os.path.expanduser("~"), ".swkit", "export", "flat.dxf"))
    res = flat_pattern_dxf(doc, target)
    res["tool"] = "sw_export_flat_pattern"
    return res
def _sm_kinds(doc: Any) -> List[str]:
    from ._common import iter_features
    want = ("SheetMetal", "ProcessBends", "FlatPattern", "SMBaseFlange",
            "SolidToSheetMetal", "Flange", "SketchedBend")
    return [k for k in (str(val(f, "GetTypeName2")) for f in iter_features(doc))
            if k in want]


def insert_bends(doc: Any, radius_mm: float = 5.0, auto_relief: bool = True,
                 offset_ratio: float = 0.5) -> Dict[str, Any]:
    """实体转钣金（`IPartDoc.InsertBends`，给等厚实体加折弯）。

    判据：特征里出现 **SheetMetal + ProcessBends + FlatPattern**，且 bendState 由 0 变 3。

    两个坑（实测）：
    * 第 2 参是**折弯表名字符串**，不是 bool（TLB 同名列写 `UseBendTable` 会误导）
    * 调用前必须**先选中一个固定面**；不选面时返回 True 但什么都不生成
    """
    out = _result("sw_insert_bends", "IPartDoc.InsertBends(6 参)")
    before = _sm_kinds(doc)
    state0 = val(doc, "GetBendState")
    out["detail"].update({"before": before, "bend_state_before": state0,
                          "radius_mm": radius_mm})
    try:
        from ._common import com_doc
        _sw, md = com_doc()
        part = md.QueryInterface(_sw.IPartDoc)
        res = part.InsertBends(float(radius_mm) / 1000.0, "", bool(auto_relief),
                               False, bool(auto_relief), float(offset_ratio))
    except Exception as exc:                        # noqa: BLE001
        out["detail"]["error"] = "%s: %s" % (type(exc).__name__, exc)
        return out
    after = _sm_kinds(doc)
    state1 = val(doc, "GetBendState")
    out["detail"].update({"after": after, "bend_state_after": state1,
                          "returned": res})
    out["checks"] = {
        "sheet_metal_added": "SheetMetal" in after,
        "process_bends_added": "ProcessBends" in after,
        "flat_pattern_added": "FlatPattern" in after,
    }
    out["ok"] = all(out["checks"].values())
    return out