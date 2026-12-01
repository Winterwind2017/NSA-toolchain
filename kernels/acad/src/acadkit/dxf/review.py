"""DXF 制图检查报告（离线，不依赖 AutoCAD）。

按 GB/T 图幅与制图规则核查 DXF 图纸，输出结构化 JSON 与可复核 Markdown 报告：
* 单位（$INSUNITS == 4，毫米）与图幅外框（A0–A4 横/竖幅）
* 标题栏框位置/尺寸及必备栏位（图号、名称、比例、单位等）
* 文字字高下限与两两重叠检测（基于 acadkit.textmetrics 独立估算文字框）
* 尺寸数量、有效测量值、手动覆盖假尺寸（不含 `<>` 的强行改字）、图层与期望值核对
* 可选图层线宽核查
* 报告附源文件 SHA-256、规则摘要与逐条实体句柄/坐标证据，支持独立复核。
"""

from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from ..textmetrics import fits_without_overlap, mtext_width, text_width

# GB/T 14689 标准图幅（宽 × 高，横向，单位 mm）
SHEET_SPECS: Dict[str, Tuple[float, float]] = {
    "A0": (1189.0, 841.0),
    "A1": (841.0, 594.0),
    "A2": (594.0, 420.0),
    "A3": (420.0, 297.0),
    "A4": (297.0, 210.0),
}

DEFAULT_RULES: Dict[str, Any] = {
    "sheet_size": "A4",
    "orientation": "landscape",
    "tolerance_mm": 0.5,
    "require_mm_units": True,
    "frame_layers": ["FRAME", "BORDER", "图框"],
    "title_layers": ["TITLE", "TITLEBLOCK", "标题栏"],
    "title_size_mm": None,         # 可选 [w, h]
    "title_anchor_mm": None,       # 可选 [dx, dy]（相对图框左下角）
    "title_fields": ["图号", "名称", "比例", "单位"],
    "min_text_height_mm": 2.5,
    "text_overlap_tol_mm": 0.0,
    "dimension_layers": [],        # 空列表表示不限制尺寸所在图层
    "min_dimensions": 1,
    "forbid_dim_override": True,
    "expected_dimensions_mm": [],
    "dim_tolerance_mm": 0.05,
    "lineweights_mm": {},          # 可选 {"FRAME": 0.50, "TITLE": 0.25}
}


def sheet_dimensions(size: str, orientation: str = "landscape") -> Tuple[float, float]:
    """按图幅代号与方向返回 (宽, 高)（单位 mm）。"""
    key = str(size).upper().strip()
    if key not in SHEET_SPECS:
        raise ValueError(f"不支持的图幅 {size!r}，可选：{sorted(SHEET_SPECS)}")
    w, h = SHEET_SPECS[key]
    ori = str(orientation).lower().strip()
    if ori == "landscape":
        return (max(w, h), min(w, h))
    if ori == "portrait":
        return (min(w, h), max(w, h))
    raise ValueError(f"不支持的图幅方向 {orientation!r}，可选 landscape/portrait")


def file_sha256(path: str | os.PathLike[str]) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _merge_rules(rules: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    merged = dict(DEFAULT_RULES)
    if rules:
        for k, v in rules.items():
            merged[k] = v
    return merged


def _layer_set(names: Iterable[str]) -> set[str]:
    return {str(n).strip().upper() for n in names if str(n).strip()}


def _is_visible(entity: Any, doc: Any) -> bool:
    if int(getattr(entity.dxf, "invisible", 0) or 0) != 0:
        return False
    layer_name = str(getattr(entity.dxf, "layer", "0") or "0")
    try:
        if layer_name in doc.layers:
            layer = doc.layers.get(layer_name)
            if not layer.is_on() or layer.is_frozen():
                return False
    except Exception:  # noqa: BLE001
        pass
    return True


def _iter_visible_entities(doc: Any) -> List[Any]:
    """展开可见模型空间实体（含块引用 INSERT 内的虚拟实体与 ATTRIB）。"""
    msp = doc.modelspace()
    out: List[Any] = []
    for ent in msp:
        if not _is_visible(ent, doc):
            continue
        etype = ent.dxftype()
        if etype == "INSERT":
            # 保留块属性
            try:
                for attrib in ent.attribs:
                    if _is_visible(attrib, doc):
                        out.append(attrib)
            except Exception:  # noqa: BLE001
                pass
            try:
                for sub in ent.virtual_entities():
                    if _is_visible(sub, doc):
                        out.append(sub)
            except Exception:  # noqa: BLE001
                pass
        else:
            out.append(ent)
    return out


def _rect_from_points(pts: Sequence[Tuple[float, float]], tol: float = 0.05) -> Optional[Dict[str, float]]:
    """判断点集是否构成轴对齐矩形，返回 {x, y, w, h}。"""
    # 去掉相邻重复点及首尾闭合点
    cleaned: List[Tuple[float, float]] = []
    for p in pts:
        if not cleaned or math.hypot(p[0] - cleaned[-1][0], p[1] - cleaned[-1][1]) > tol:
            cleaned.append(p)
    if len(cleaned) >= 2 and math.hypot(cleaned[0][0] - cleaned[-1][0],
                                        cleaned[0][1] - cleaned[-1][1]) <= tol:
        cleaned.pop()
    if len(cleaned) != 4:
        return None
    xs = sorted(p[0] for p in cleaned)
    ys = sorted(p[1] for p in cleaned)
    if abs(xs[0] - xs[1]) > tol or abs(xs[2] - xs[3]) > tol:
        return None
    if abs(ys[0] - ys[1]) > tol or abs(ys[2] - ys[3]) > tol:
        return None
    w = xs[2] - xs[0]
    h = ys[2] - ys[0]
    if w <= tol or h <= tol:
        return None
    return {"x": round(xs[0], 4), "y": round(ys[0], 4),
            "w": round(w, 4), "h": round(h, 4)}


def _extract_line_rectangles(lines: Sequence[Any], tol: float = 0.05) -> List[Dict[str, Any]]:
    """从同图层水平/竖直 LINE 集合中识别闭合矩形框。"""
    horiz: List[Tuple[float, float, float, str]] = []  # (y, x1, x2, handle)
    vert: List[Tuple[float, float, float, str]] = []   # (x, y1, y2, handle)
    for ln in lines:
        s = ln.dxf.start
        e = ln.dxf.end
        h = str(getattr(ln.dxf, "handle", ""))
        if abs(s.y - e.y) <= tol and abs(s.x - e.x) > tol:
            horiz.append((0.5 * (s.y + e.y), min(s.x, e.x), max(s.x, e.x), h))
        elif abs(s.x - e.x) <= tol and abs(s.y - e.y) > tol:
            vert.append((0.5 * (s.x + e.x), min(s.y, e.y), max(s.y, e.y), h))

    rects: List[Dict[str, Any]] = []
    for i in range(len(horiz)):
        y1, x1a, x1b, h1 = horiz[i]
        for j in range(i + 1, len(horiz)):
            y2, x2a, x2b, h2 = horiz[j]
            if abs(y1 - y2) <= tol:
                continue
            if abs(x1a - x2a) > tol or abs(x1b - x2b) > tol:
                continue
            ymin, ymax = min(y1, y2), max(y1, y2)
            xmin, xmax = 0.5 * (x1a + x2a), 0.5 * (x1b + x2b)
            left = [vh for vx, vy1, vy2, vh in vert
                    if abs(vx - xmin) <= tol and abs(vy1 - ymin) <= tol and abs(vy2 - ymax) <= tol]
            right = [vh for vx, vy1, vy2, vh in vert
                     if abs(vx - xmax) <= tol and abs(vy1 - ymin) <= tol and abs(vy2 - ymax) <= tol]
            if left and right:
                rects.append({
                    "x": round(xmin, 4),
                    "y": round(ymin, 4),
                    "w": round(xmax - xmin, 4),
                    "h": round(ymax - ymin, 4),
                    "layer": str(getattr(lines[0].dxf, "layer", "0")),
                    "handles": [h1, h2, left[0], right[0]],
                    "source": "lines",
                })
    return rects


def _extract_rectangles(entities: Sequence[Any], layers: Optional[set[str]] = None) -> List[Dict[str, Any]]:
    """提取指定图层上的所有轴对齐矩形框（LWPOLYLINE / POLYLINE / 4 条 LINE）。"""
    rects: List[Dict[str, Any]] = []
    lines_by_layer: Dict[str, List[Any]] = {}

    for ent in entities:
        layer = str(getattr(ent.dxf, "layer", "0") or "0")
        if layers and layer.upper() not in layers:
            continue
        etype = ent.dxftype()
        if etype == "LWPOLYLINE":
            pts = [(float(p[0]), float(p[1])) for p in ent.get_points("xy")]
            is_closed = bool(ent.closed) or (
                len(pts) >= 5 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) <= 0.05
            )
            if is_closed:
                box = _rect_from_points(pts)
                if box:
                    box["layer"] = layer
                    box["handles"] = [str(getattr(ent.dxf, "handle", ""))]
                    box["source"] = "LWPOLYLINE"
                    rects.append(box)
        elif etype == "POLYLINE":
            try:
                pts = [(float(v.dxf.location.x), float(v.dxf.location.y)) for v in ent.vertices]
            except Exception:  # noqa: BLE001
                pts = []
            is_closed = bool(getattr(ent, "is_closed", False)) or (
                len(pts) >= 5 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) <= 0.05
            )
            if is_closed:
                box = _rect_from_points(pts)
                if box:
                    box["layer"] = layer
                    box["handles"] = [str(getattr(ent.dxf, "handle", ""))]
                    box["source"] = "POLYLINE"
                    rects.append(box)
        elif etype == "LINE":
            lines_by_layer.setdefault(layer.upper(), []).append(ent)

    for layer_lines in lines_by_layer.values():
        rects.extend(_extract_line_rectangles(layer_lines))

    # 按几何去重
    unique: List[Dict[str, Any]] = []
    for r in rects:
        if not any(
            abs(r["x"] - u["x"]) < 0.1 and abs(r["y"] - u["y"]) < 0.1
            and abs(r["w"] - u["w"]) < 0.1 and abs(r["h"] - u["h"]) < 0.1
            for u in unique
        ):
            unique.append(r)
    return unique


def _rotate_box_aabb(x0: float, y0: float, x1: float, y1: float,
                     cx: float, cy: float, angle_deg: float) -> Dict[str, float]:
    """把局部矩形 (x0..x1, y0..y1) 绕 (cx, cy) 旋转后取外接轴对齐包围盒。"""
    if abs(angle_deg) < 1e-6:
        return {"x": round(x0, 4), "y": round(y0, 4),
                "w": round(x1 - x0, 4), "h": round(y1 - y0, 4)}
    rad = math.radians(angle_deg)
    ca, sa = math.cos(rad), math.sin(rad)
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    rxs: List[float] = []
    rys: List[float] = []
    for px, py in corners:
        dx, dy = px - cx, py - cy
        rxs.append(cx + dx * ca - dy * sa)
        rys.append(cy + dx * sa + dy * ca)
    return {
        "x": round(min(rxs), 4),
        "y": round(min(rys), 4),
        "w": round(max(rxs) - min(rxs), 4),
        "h": round(max(rys) - min(rys), 4),
    }


def _extract_text_record(ent: Any) -> Optional[Dict[str, Any]]:
    """提取 TEXT / MTEXT / ATTRIB 的纯文本、字高与估算包围盒。"""
    etype = ent.dxftype()
    if etype not in ("TEXT", "MTEXT", "ATTRIB"):
        return None
    handle = str(getattr(ent.dxf, "handle", ""))
    layer = str(getattr(ent.dxf, "layer", "0") or "0")

    if etype in ("TEXT", "ATTRIB"):
        raw = str(getattr(ent.dxf, "text", "") or "")
        plain = raw.strip()
        if not plain:
            return None
        height = float(getattr(ent.dxf, "height", 0.0) or 0.0)
        wf = float(getattr(ent.dxf, "width", 1.0) or 1.0)
        rot = float(getattr(ent.dxf, "rotation", 0.0) or 0.0)
        halign = int(getattr(ent.dxf, "halign", 0) or 0)
        valign = int(getattr(ent.dxf, "valign", 0) or 0)
        ins = ent.dxf.insert
        anchor = ins
        if (halign != 0 or valign != 0) and ent.dxf.hasattr("align_point"):
            ap = ent.dxf.align_point
            if ap is not None:
                anchor = ap
        ax, ay = float(anchor.x), float(anchor.y)
        w = text_width(plain, max(height, 1e-4), width_factor=max(wf, 1e-4)) if height > 0 else 0.0
        h = max(height, 0.0)

        # 水平对齐偏移
        if halign in (1, 4):     # center / middle
            x0 = ax - w * 0.5
        elif halign == 2:        # right
            x0 = ax - w
        else:
            x0 = ax
        # 垂直对齐偏移
        if valign == 2 or halign == 4:   # middle
            y0 = ay - h * 0.5
        elif valign == 3:                # top
            y0 = ay - h
        else:
            y0 = ay
        box = _rotate_box_aabb(x0, y0, x0 + w, y0 + h, ax, ay, rot)
        return {
            "handle": handle,
            "type": etype,
            "layer": layer,
            "text": plain,
            "height": round(height, 4),
            "anchor": [round(ax, 4), round(ay, 4)],
            "box": box,
        }

    # MTEXT
    try:
        plain = str(ent.plain_text() or "").strip()
    except Exception:  # noqa: BLE001
        plain = str(getattr(ent, "text", "") or "").strip()
    if not plain:
        return None
    height = float(getattr(ent.dxf, "char_height", 0.0) or 0.0)
    rot = float(getattr(ent.dxf, "rotation", 0.0) or 0.0)
    ins = ent.dxf.insert
    ax, ay = float(ins.x), float(ins.y)
    info = mtext_width(plain, max(height, 1e-4)) if height > 0 else {"width": 0.0, "height": 0.0}
    w = info["width"]
    h = info["height"]
    ap = int(getattr(ent.dxf, "attachment_point", 1) or 1)
    # 1..3 top, 4..6 middle, 7..9 bottom; col 1 left, 2 center, 3 right
    col = (ap - 1) % 3
    row = (ap - 1) // 3
    if col == 0:
        x0 = ax
    elif col == 1:
        x0 = ax - w * 0.5
    else:
        x0 = ax - w
    if row == 0:
        y0 = ay - h
    elif row == 1:
        y0 = ay - h * 0.5
    else:
        y0 = ay
    box = _rotate_box_aabb(x0, y0, x0 + w, y0 + h, ax, ay, rot)
    return {
        "handle": handle,
        "type": "MTEXT",
        "layer": layer,
        "text": plain,
        "height": round(height, 4),
        "anchor": [round(ax, 4), round(ay, 4)],
        "box": box,
    }


def _box_inside(inner: Dict[str, float], outer: Dict[str, float], tol: float = 0.5) -> bool:
    return (
        inner["x"] >= outer["x"] - tol
        and inner["y"] >= outer["y"] - tol
        and inner["x"] + inner["w"] <= outer["x"] + outer["w"] + tol
        and inner["y"] + inner["h"] <= outer["y"] + outer["h"] + tol
    )


def _point_inside(pt: Sequence[float], box: Dict[str, float], tol: float = 0.5) -> bool:
    return (
        box["x"] - tol <= pt[0] <= box["x"] + box["w"] + tol
        and box["y"] - tol <= pt[1] <= box["y"] + box["h"] + tol
    )


def _extract_dimension_record(ent: Any, doc: Any) -> Optional[Dict[str, Any]]:
    etype = ent.dxftype()
    if etype not in ("DIMENSION", "ARC_DIMENSION", "LARGE_RADIAL_DIMENSION"):
        return None
    handle = str(getattr(ent.dxf, "handle", ""))
    layer = str(getattr(ent.dxf, "layer", "0") or "0")
    raw_text = str(getattr(ent.dxf, "text", "") or "").strip()
    is_override = bool(raw_text) and ("<>" not in raw_text)
    measurement: Optional[float] = None
    try:
        m = ent.get_measurement()
        if isinstance(m, (int, float)) and math.isfinite(float(m)):
            measurement = round(float(m), 4)
    except Exception:  # noqa: BLE001
        measurement = None
    if measurement is None:
        actual = getattr(ent.dxf, "actual_measurement", None)
        if isinstance(actual, (int, float)) and math.isfinite(float(actual)):
            measurement = round(float(actual), 4)
    mid = getattr(ent.dxf, "text_midpoint", None)
    text_pos = [round(float(mid.x), 4), round(float(mid.y), 4)] if mid is not None else None

    # 估算尺寸文字包围盒，用于检测尺寸重叠 / 尺寸压字
    dimtxt = 2.5
    try:
        style_name = str(getattr(ent.dxf, "dimstyle", "Standard") or "Standard")
        if style_name in doc.dimstyles:
            val = float(doc.dimstyles.get(style_name).dxf.get("dimtxt", 2.5))
            if val > 0:
                dimtxt = val
    except Exception:  # noqa: BLE001
        pass
    label = raw_text if raw_text else (f"{measurement:g}" if measurement is not None else "0")
    if "<>" in label and measurement is not None:
        label = label.replace("<>", f"{measurement:g}")
    text_box: Optional[Dict[str, float]] = None
    if text_pos is not None and (abs(text_pos[0]) > 1e-6 or abs(text_pos[1]) > 1e-6):
        w = max(text_width(label, dimtxt), dimtxt)
        h = dimtxt
        text_box = {
            "x": round(text_pos[0] - 0.5 * w, 4),
            "y": round(text_pos[1] - 0.5 * h, 4),
            "w": round(w, 4),
            "h": round(h, 4),
        }
    return {
        "handle": handle,
        "type": etype,
        "layer": layer,
        "text": raw_text,
        "label": label,
        "is_override": is_override,
        "measurement": measurement,
        "text_pos": text_pos,
        "text_box": text_box,
    }


def _match_expected_dimensions(
    expected: Sequence[float],
    actual: Sequence[float],
    tol: float,
) -> Tuple[List[Dict[str, float]], List[float]]:
    pool = list(actual)
    matched: List[Dict[str, float]] = []
    missing: List[float] = []
    for target in expected:
        best_idx: Optional[int] = None
        best_err = tol + 1.0
        for idx, val in enumerate(pool):
            err = abs(val - float(target))
            if err <= tol and err < best_err:
                best_idx = idx
                best_err = err
        if best_idx is not None:
            got = pool.pop(best_idx)
            matched.append({"expected": float(target), "actual": got, "error": round(best_err, 4)})
        else:
            missing.append(float(target))
    return matched, missing


def review_dxf(path: str | os.PathLike[str], rules: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """按图幅与制图规则核查 DXF 文件，返回可复核的检查报告字典。"""
    import ezdxf

    src = Path(path).resolve()
    if not src.is_file():
        raise FileNotFoundError(f"找不到 DXF 文件：{src}")

    cfg = _merge_rules(rules)
    exp_w, exp_h = sheet_dimensions(cfg["sheet_size"], cfg["orientation"])
    tol = float(cfg["tolerance_mm"])
    sha = file_sha256(src)
    size_bytes = src.stat().st_size

    doc = ezdxf.readfile(str(src))
    entities = _iter_visible_entities(doc)
    checks: List[Dict[str, Any]] = []

    def add_check(cid: str, passed: bool, message: str, evidence: Dict[str, Any],
                  severity: str = "error") -> None:
        checks.append({
            "id": cid,
            "passed": bool(passed),
            "severity": severity,
            "message": message,
            "evidence": evidence,
        })

    # 1. 单位检查 ($INSUNITS == 4 → 毫米)
    insunits = int(doc.header.get("$INSUNITS", 0))
    if cfg.get("require_mm_units", True):
        add_check(
            "units_mm",
            insunits == 4,
            "图纸单位为毫米 ($INSUNITS=4)" if insunits == 4 else f"图纸单位非毫米（$INSUNITS={insunits}，期望 4）",
            {"expected": 4, "actual": insunits},
        )

    # 2. 图幅外框检查
    frame_layers = _layer_set(cfg.get("frame_layers") or [])
    frame_rects = _extract_rectangles(entities, frame_layers or None)
    matched_frame: Optional[Dict[str, Any]] = None
    for r in frame_rects:
        if abs(r["w"] - exp_w) <= tol and abs(r["h"] - exp_h) <= tol:
            matched_frame = r
            break
    add_check(
        "sheet_frame",
        matched_frame is not None,
        (
            f"图幅外框符合 {cfg['sheet_size']} {cfg['orientation']} ({exp_w:g}×{exp_h:g} mm)"
            if matched_frame
            else f"图幅外框缺失或尺寸不符：期望 {cfg['sheet_size']} {cfg['orientation']} ({exp_w:g}×{exp_h:g} mm)"
        ),
        {
            "expected_mm": [exp_w, exp_h],
            "tolerance_mm": tol,
            "frame_layers": sorted(frame_layers),
            "matched": matched_frame,
            "candidates": frame_rects,
        },
    )

    # 3. 标题栏框检查
    title_layers = _layer_set(cfg.get("title_layers") or [])
    title_candidates = _extract_rectangles(entities, title_layers or None)
    if matched_frame is not None:
        # 标题栏必须在图框内部，且不能与图框自身同尺寸
        title_in_frame = [
            r for r in title_candidates
            if _box_inside(r, matched_frame, tol=tol)
            and not (abs(r["w"] - matched_frame["w"]) <= tol and abs(r["h"] - matched_frame["h"]) <= tol)
        ]
    else:
        title_in_frame = list(title_candidates)

    title_box: Optional[Dict[str, Any]] = None
    if title_in_frame:
        exp_tsize = cfg.get("title_size_mm")
        if exp_tsize:
            tw, th = float(exp_tsize[0]), float(exp_tsize[1])
            for r in title_in_frame:
                if abs(r["w"] - tw) <= tol and abs(r["h"] - th) <= tol:
                    title_box = r
                    break
        if title_box is None:
            # 优先取面积最大者作为标题栏外框
            title_box = max(title_in_frame, key=lambda r: r["w"] * r["h"])

    title_ok = title_box is not None
    title_problems: List[str] = []
    if title_box is None:
        title_problems.append("未找到标题栏框")
    else:
        exp_tsize = cfg.get("title_size_mm")
        if exp_tsize:
            tw, th = float(exp_tsize[0]), float(exp_tsize[1])
            if abs(title_box["w"] - tw) > tol or abs(title_box["h"] - th) > tol:
                title_ok = False
                title_problems.append(
                    f"标题栏尺寸不符（实测 {title_box['w']:g}×{title_box['h']:g}，期望 {tw:g}×{th:g} mm）"
                )
        exp_anchor = cfg.get("title_anchor_mm")
        if exp_anchor and matched_frame is not None:
            dx = round(title_box["x"] - matched_frame["x"], 4)
            dy = round(title_box["y"] - matched_frame["y"], 4)
            if abs(dx - float(exp_anchor[0])) > tol or abs(dy - float(exp_anchor[1])) > tol:
                title_ok = False
                title_problems.append(
                    f"标题栏定位偏差（相对图框左下角实测 ({dx:g}, {dy:g})，期望 ({exp_anchor[0]:g}, {exp_anchor[1]:g}) mm）"
                )

    add_check(
        "title_block",
        title_ok,
        "标题栏框完整且位置合规" if title_ok else "标题栏异常：" + "；".join(title_problems),
        {
            "title_layers": sorted(title_layers),
            "title_box": title_box,
            "candidates": title_in_frame,
            "problems": title_problems,
        },
    )

    # 4. 提取全部可见文字（TEXT / MTEXT / ATTRIB）
    texts = [rec for ent in entities if (rec := _extract_text_record(ent)) is not None]

    # 4a. 标题栏必备字段
    req_fields = [str(f).strip() for f in (cfg.get("title_fields") or []) if str(f).strip()]
    if req_fields:
        if title_box is None:
            title_texts: List[Dict[str, Any]] = []
            missing_fields = list(req_fields)
        else:
            title_texts = [
                t for t in texts
                if _point_inside(t["anchor"], title_box, tol=tol)
                or _point_inside(
                    (t["box"]["x"] + 0.5 * t["box"]["w"], t["box"]["y"] + 0.5 * t["box"]["h"]),
                    title_box,
                    tol=tol,
                )
            ]
            joined = "\n".join(t["text"] for t in title_texts)
            joined_upper = joined.upper()
            missing_fields = [f for f in req_fields if f.upper() not in joined_upper]
        add_check(
            "title_fields",
            len(missing_fields) == 0,
            (
                f"标题栏必备字段齐全（{len(req_fields)}/{len(req_fields)}）"
                if not missing_fields
                else f"标题栏缺少字段：{', '.join(missing_fields)}"
            ),
            {
                "required": req_fields,
                "missing": missing_fields,
                "found_texts": [
                    {"handle": t["handle"], "text": t["text"], "anchor": t["anchor"]}
                    for t in title_texts
                ],
            },
        )

    # 4b. 最小字高检查
    min_h = float(cfg.get("min_text_height_mm", 2.5))
    small_texts = [
        {"handle": t["handle"], "text": t["text"], "height": t["height"], "layer": t["layer"]}
        for t in texts
        if t["height"] <= 0 or t["height"] + 1e-6 < min_h
    ]
    add_check(
        "text_height",
        len(small_texts) == 0,
        (
            f"全部 {len(texts)} 处文字字高均 >= {min_h:g} mm"
            if not small_texts
            else f"存在 {len(small_texts)} 处文字字高小于 {min_h:g} mm"
        ),
        {"min_height_mm": min_h, "total_texts": len(texts), "undersized": small_texts},
    )

    # 4c. 文字两两重叠检查（用 acadkit.textmetrics.fits_without_overlap）
    overlap_tol = float(cfg.get("text_overlap_tol_mm", 0.0))
    boxes = [t["box"] for t in texts]
    overlap_idx = fits_without_overlap(boxes, tol=overlap_tol)
    overlaps = [
        {
            "a_handle": texts[i]["handle"],
            "a_text": texts[i]["text"],
            "a_box": texts[i]["box"],
            "b_handle": texts[j]["handle"],
            "b_text": texts[j]["text"],
            "b_box": texts[j]["box"],
        }
        for i, j in overlap_idx
    ]
    add_check(
        "text_overlap",
        len(overlaps) == 0,
        (
            f"全部 {len(texts)} 处文字无重叠"
            if not overlaps
            else f"检测到 {len(overlaps)} 对文字重叠"
        ),
        {"tolerance_mm": overlap_tol, "overlap_count": len(overlaps), "pairs": overlaps},
    )

    # 5. 尺寸标注检查
    dims = [rec for ent in entities if (rec := _extract_dimension_record(ent, doc)) is not None]
    min_dims = int(cfg.get("min_dimensions", 1))
    dim_layers = _layer_set(cfg.get("dimension_layers") or [])

    invalid_meas = [d for d in dims if d["measurement"] is None or d["measurement"] <= 0]
    wrong_layer_dims = (
        [d for d in dims if d["layer"].upper() not in dim_layers]
        if dim_layers else []
    )
    dims_ok = (len(dims) >= min_dims) and (not invalid_meas) and (not wrong_layer_dims)
    dim_msgs: List[str] = []
    if len(dims) < min_dims:
        dim_msgs.append(f"尺寸数量不足（实测 {len(dims)}，要求 >= {min_dims}）")
    if invalid_meas:
        dim_msgs.append(f"{len(invalid_meas)} 处尺寸测量值无效或 <= 0")
    if wrong_layer_dims:
        dim_msgs.append(f"{len(wrong_layer_dims)} 处尺寸不在指定图层 {sorted(dim_layers)}")

    add_check(
        "dimensions",
        dims_ok,
        f"尺寸标注有效（共 {len(dims)} 处）" if dims_ok else "尺寸问题：" + "；".join(dim_msgs),
        {
            "count": len(dims),
            "min_required": min_dims,
            "dimension_layers": sorted(dim_layers),
            "invalid_measurements": invalid_meas,
            "wrong_layer": wrong_layer_dims,
            "measurements": [
                {"handle": d["handle"], "layer": d["layer"], "value": d["measurement"], "text": d["text"]}
                for d in dims
            ],
        },
    )

    # 5b. 禁止假尺寸（手动强行覆盖文字而不含 <>）
    if cfg.get("forbid_dim_override", True):
        overrides = [d for d in dims if d["is_override"]]
        add_check(
            "dimension_overrides",
            len(overrides) == 0,
            (
                "未发现手动覆盖假尺寸"
                if not overrides
                else f"发现 {len(overrides)} 处手动覆盖尺寸文字（不含 <>）"
            ),
            {"override_count": len(overrides), "overrides": overrides},
        )

    # 5c. 尺寸文字重叠检测（尺寸-尺寸 及 尺寸-注释）
    dim_box_items = [
        {"kind": "dimension", "handle": d["handle"], "label": d["label"], "box": d["text_box"]}
        for d in dims
        if d["text_box"] is not None
    ]
    text_box_items = [
        {"kind": "text", "handle": t["handle"], "label": t["text"], "box": t["box"]}
        for t in texts
    ]
    dim_overlaps: List[Dict[str, Any]] = []
    if dim_box_items:
        combined = dim_box_items + text_box_items
        n_dims = len(dim_box_items)
        for i, j in fits_without_overlap([it["box"] for it in combined], tol=overlap_tol):
            if i < n_dims or j < n_dims:
                a, b = combined[i], combined[j]
                dim_overlaps.append({
                    "a_kind": a["kind"],
                    "a_handle": a["handle"],
                    "a_label": a["label"],
                    "a_box": a["box"],
                    "b_kind": b["kind"],
                    "b_handle": b["handle"],
                    "b_label": b["label"],
                    "b_box": b["box"],
                })
    add_check(
        "dimension_overlap",
        len(dim_overlaps) == 0,
        (
            "尺寸文字与注释均无重叠"
            if not dim_overlaps
            else f"检测到 {len(dim_overlaps)} 处尺寸文字重叠"
        ),
        {"overlap_count": len(dim_overlaps), "pairs": dim_overlaps},
    )

    # 5c. 期望尺寸值核对
    expected_dims = [float(v) for v in (cfg.get("expected_dimensions_mm") or [])]
    if expected_dims:
        dim_tol = float(cfg.get("dim_tolerance_mm", 0.05))
        valid_vals = [float(d["measurement"]) for d in dims if d["measurement"] is not None and d["measurement"] > 0]
        matched_dims, missing_dims = _match_expected_dimensions(expected_dims, valid_vals, dim_tol)
        add_check(
            "expected_dimensions",
            len(missing_dims) == 0,
            (
                f"期望尺寸全部匹配（{len(matched_dims)}/{len(expected_dims)}）"
                if not missing_dims
                else f"缺少期望尺寸：{missing_dims}"
            ),
            {
                "tolerance_mm": dim_tol,
                "matched": matched_dims,
                "missing": missing_dims,
            },
        )

    # 6. 可选图层线宽核查
    lw_rules = cfg.get("lineweights_mm") or {}
    if lw_rules:
        lw_issues: List[Dict[str, Any]] = []
        lw_actual: Dict[str, Optional[float]] = {}
        for lname, exp_lw in lw_rules.items():
            actual_lw: Optional[float] = None
            for layer in doc.layers:
                if layer.dxf.name.upper() == str(lname).upper():
                    raw_lw = int(getattr(layer.dxf, "lineweight", -3))
                    actual_lw = round(raw_lw / 100.0, 2) if raw_lw >= 0 else None
                    break
            lw_actual[str(lname)] = actual_lw
            if actual_lw is None or abs(actual_lw - float(exp_lw)) > 0.02:
                lw_issues.append({"layer": str(lname), "expected_mm": float(exp_lw), "actual_mm": actual_lw})
        add_check(
            "layer_lineweights",
            len(lw_issues) == 0,
            "图层线宽符合规范" if not lw_issues else f"{len(lw_issues)} 个图层线宽不符",
            {"expected_mm": lw_rules, "actual_mm": lw_actual, "mismatches": lw_issues},
        )

    failed_checks = [c for c in checks if not c["passed"]]
    ok = len(failed_checks) == 0
    return {
        "ok": ok,
        "status": "pass" if ok else "fail",
        "source": {
            "path": str(src),
            "filename": src.name,
            "size_bytes": size_bytes,
            "sha256": sha,
        },
        "sheet": {
            "size": cfg["sheet_size"],
            "orientation": cfg["orientation"],
            "expected_mm": [exp_w, exp_h],
            "actual_mm": [matched_frame["w"], matched_frame["h"]] if matched_frame else None,
        },
        "summary": {
            "total_checks": len(checks),
            "passed": len(checks) - len(failed_checks),
            "failed": len(failed_checks),
            "entities": len(entities),
            "texts": len(texts),
            "dimensions": len(dims),
        },
        "rules": cfg,
        "checks": checks,
        "issues": [
            {
                "id": c["id"],
                "severity": c["severity"],
                "message": c["message"],
                "evidence": c["evidence"],
            }
            for c in failed_checks
        ],
    }


def render_markdown(report: Dict[str, Any]) -> str:
    """将检查报告渲染为可复核的 Markdown 文档。"""
    src = report["source"]
    sheet = report["sheet"]
    summ = report["summary"]
    lines = [
        "# DXF 制图检查报告",
        "",
        f"- **结论**: `{'PASS' if report['ok'] else 'FAIL'}`（通过 {summ['passed']}/{summ['total_checks']} 项，失败 {summ['failed']} 项）",
        f"- **图纸文件**: `{src['filename']}`（{src['size_bytes']} bytes）",
        f"- **SHA-256**: `{src['sha256']}`",
        f"- **目标图幅**: `{sheet['size']} {sheet['orientation']}`（期望 {sheet['expected_mm'][0]:g}×{sheet['expected_mm'][1]:g} mm）",
        f"- **统计**: 可见实体 {summ['entities']} · 文字 {summ['texts']} · 尺寸 {summ['dimensions']}",
        "",
        "## 检查明细",
        "",
        "| 检查项 | 结果 | 说明 |",
        "|---|---|---|",
    ]
    for c in report["checks"]:
        mark = "PASS" if c["passed"] else "FAIL"
        lines.append(f"| `{c['id']}` | **{mark}** | {c['message']} |")

    if report["issues"]:
        lines.extend(["", "## 失败项证据（可复核）", ""])
        for issue in report["issues"]:
            lines.append(f"### `{issue['id']}` — {issue['message']}")
            lines.append("```json")
            lines.append(json.dumps(issue["evidence"], ensure_ascii=False, indent=2))
            lines.append("```")
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def write_report(report: Dict[str, Any], out_dir: str | os.PathLike[str],
                 stem: str = "dxf_review_report") -> Dict[str, str]:
    """将报告写成 JSON 与 Markdown 文件，返回路径与摘要哈希。"""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"
    md_path = out / f"{stem}.md"
    json_text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    md_text = render_markdown(report)
    json_path.write_text(json_text, encoding="utf-8")
    md_path.write_text(md_text, encoding="utf-8")
    return {
        "json": str(json_path),
        "markdown": str(md_path),
        "json_sha256": hashlib.sha256(json_text.encode("utf-8")).hexdigest(),
        "markdown_sha256": hashlib.sha256(md_text.encode("utf-8")).hexdigest(),
    }
