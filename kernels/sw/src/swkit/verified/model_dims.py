"""把模型上已经有的尺寸插入工程图，并复核重叠和尺寸链。

不新建图纸尺寸。插入是否成功只看视图里读回的标注；
尺寸链用实体棱边长度核对，重叠用标注坐标核对。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from ..core.com import none_dispatch, val
from ._common import bodies, com_doc, wrap

SW_IMPORT_ENTIRE_MODEL = 0
SW_INSERT_MARKED_DIMENSIONS = 32768


def _result() -> Dict[str, Any]:
    return {
        "ok": False,
        "tool": "sw_model_dimensions",
        "api": "IDrawingDoc.InsertModelAnnotations3",
        "status": "unverified",
        "detail": {},
        "checks": {},
    }


def _number(value: Any) -> Optional[float]:
    if isinstance(value, (list, tuple)):
        if not value:
            return None
        value = value[0]
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _near(value: float, targets: Sequence[float], tol: float) -> bool:
    return any(abs(value - item) <= tol for item in targets)


def _unique(lengths: Sequence[float], tol: float = 0.05) -> List[float]:
    found: List[float] = []
    for length in lengths:
        if not _near(float(length), found, tol):
            found.append(round(float(length), 3))
    return found


def positions_overlap(points: Sequence[Sequence[float]], tol_mm: float = 2.0) -> bool:
    """两个标注的平面坐标都落在 tol_mm 以内，算重叠。"""
    for index, first in enumerate(points):
        for second in points[index + 1:]:
            if (abs(float(first[0]) - float(second[0])) <= tol_mm
                    and abs(float(first[1]) - float(second[1])) <= tol_mm):
                return True
    return False


def chain_closed(values: Sequence[float], edges_by_axis: Dict[str, Sequence[float]],
                 tol: float = 0.05) -> bool:
    """每条多段棱边的总长必须有对应尺寸，并且总长等于各段之和。

    只标出总长、没有标出其中任何一段，也算链没有闭合。
    """
    if not values:
        return False
    sums = {axis: sum(lengths) for axis, lengths in edges_by_axis.items() if lengths}
    allowed = [length for lengths in edges_by_axis.values() for length in lengths]
    allowed.extend(sums.values())
    if not all(_near(float(value), allowed, tol) for value in values):
        return False
    for lengths in edges_by_axis.values():
        if len(lengths) < 2:
            continue
        total = sum(lengths)
        has_total = _near(total, values, tol)
        has_link = any(_near(length, values, tol) for length in lengths)
        if not (has_total and has_link):
            return False
    return True


def judge_model_dimensions(model_values: Sequence[float],
                           drawing: Sequence[Dict[str, float]],
                           edges_by_axis: Dict[str, Sequence[float]],
                           tol: float = 0.05) -> Dict[str, Any]:
    """只接受模型里已有的尺寸。重叠或尺寸链对不上则为不通过。"""
    values = [float(item["value_mm"]) for item in drawing]
    points = [(float(item["x_mm"]), float(item["y_mm"])) for item in drawing]
    only_model = bool(values) and all(_near(value, model_values, tol) for value in values)
    overlap = positions_overlap(points)
    closed = chain_closed(values, edges_by_axis, tol)
    checks = {
        "only_model_dimensions": only_model,
        "no_overlap": bool(values) and not overlap,
        "chain_closed": closed,
    }
    return {"ok": all(checks.values()), "checks": checks}


def _display_rows(doc: Any) -> List[Dict[str, Any]]:
    rows = []
    seen_names = set()
    feature = val(doc, "FirstFeature")
    seen = 0
    while feature is not None and seen < 200:
        seen += 1
        display = val(feature, "GetFirstDisplayDimension")
        guard = 0
        while display is not None and guard < 30:
            guard += 1
            dimension = val(display, "GetDimension2")
            if callable(dimension):
                try:
                    dimension = dimension(0)
                except Exception:  # noqa: BLE001
                    dimension = None
            system = val(dimension, "GetSystemValue3") if dimension is not None else None
            if callable(system):
                try:
                    system = system(1, None)
                except Exception:  # noqa: BLE001
                    system = None
            nominal = _number(system)
            name = str(val(dimension, "FullName") or "") if dimension is not None else ""
            if nominal is not None and name not in seen_names:
                seen_names.add(name)
                rows.append({"name": name, "value_mm": round(nominal * 1000.0, 3),
                             "display": display})
            nxt = val(feature, "GetNextDisplayDimension")
            if callable(nxt):
                try:
                    nxt = nxt(display)
                except Exception:  # noqa: BLE001
                    nxt = None
            if nxt is display:
                break
            display = nxt
        nxt = val(feature, "GetNextFeature")
        if nxt is feature:
            break
        feature = nxt
    return rows


def _mark_for_drawing(rows: Sequence[Dict[str, Any]]) -> int:
    marked = 0
    for row in rows:
        display = row.get("display")
        if display is None:
            continue
        try:
            display.MarkedForDrawing = True
            marked += 1
        except Exception:  # noqa: BLE001
            continue
    return marked


def _segment_lengths(doc: Any) -> Dict[str, List[float]]:
    """读轮廓草图各段的方向和长度。实体边会把共线的 30 和 50 并成 80。"""
    grouped = {"x": [], "y": [], "z": []}
    feature = val(doc, "FirstFeature")
    seen = 0
    while feature is not None and seen < 80:
        seen += 1
        if str(val(feature, "GetTypeName2")) == "ProfileFeature":
            sketch = val(feature, "GetSpecificFeature2")
            segments = list(val(sketch, "GetSketchSegments") or [])
            if len(segments) >= 4:
                for segment in segments:
                    segment = wrap(segment)
                    start = val(val(segment, "GetStartPoint2"), "GetCoords")
                    if not isinstance(start, (list, tuple)):
                        start = (
                            val(val(segment, "GetStartPoint2"), "X"),
                            val(val(segment, "GetStartPoint2"), "Y"),
                            val(val(segment, "GetStartPoint2"), "Z"),
                        )
                    end = val(val(segment, "GetEndPoint2"), "GetCoords")
                    if not isinstance(end, (list, tuple)):
                        end = (
                            val(val(segment, "GetEndPoint2"), "X"),
                            val(val(segment, "GetEndPoint2"), "Y"),
                            val(val(segment, "GetEndPoint2"), "Z"),
                        )
                    if not (isinstance(start, (list, tuple)) and isinstance(end, (list, tuple))):
                        continue
                    if len(start) < 2 or len(end) < 2:
                        continue
                    delta = [float(end[i]) - float(start[i]) for i in range(min(3, len(start), len(end)))]
                    while len(delta) < 3:
                        delta.append(0.0)
                    span = max(abs(item) for item in delta)
                    if span < 1e-9:
                        continue
                    axis = "xyz"[max(range(3), key=lambda index: abs(delta[index]))]
                    if abs(delta["xyz".index(axis)]) / span < 0.9:
                        continue
                    length = val(segment, "GetLength")
                    mm = float(length) * 1000.0 if isinstance(length, (int, float)) else span * 1000.0
                    grouped[axis].append(mm)
                if any(grouped.values()):
                    return {axis: _unique(lengths) for axis, lengths in grouped.items()}
        nxt = val(feature, "GetNextFeature")
        if nxt is feature:
            break
        feature = nxt
    return _solid_edge_lengths(doc)


def _solid_edge_lengths(doc: Any) -> Dict[str, List[float]]:
    grouped = {"x": [], "y": [], "z": []}
    for body in bodies(doc, 0):
        edges = val(body, "GetEdges") or []
        try:
            edges = list(edges)
        except TypeError:
            continue
        for edge in edges:
            edge = wrap(edge)
            start = val(val(edge, "GetStartVertex"), "GetPoint")
            end = val(val(edge, "GetEndVertex"), "GetPoint")
            if not (isinstance(start, (list, tuple)) and isinstance(end, (list, tuple))):
                continue
            if len(start) < 3 or len(end) < 3:
                continue
            delta = [float(end[i]) - float(start[i]) for i in range(3)]
            span = max(abs(item) for item in delta)
            if span < 1e-9:
                continue
            axis = "xyz"[max(range(3), key=lambda index: abs(delta[index]))]
            if abs(delta["xyz".index(axis)]) / span < 0.9:
                continue
            length = val(edge, "GetLength")
            mm = float(length) * 1000.0 if length not in (None, False) else span * 1000.0
            grouped[axis].append(mm)
    return {axis: _unique(lengths) for axis, lengths in grouped.items()}


def _annotation_dimensions(view: Any) -> List[Dict[str, float]]:
    rows = []
    annotation = val(view, "GetFirstAnnotation3")
    guard = 0
    while annotation is not None and guard < 40:
        guard += 1
        if int(val(annotation, "GetType") or 0) == 4:
            position = val(annotation, "GetPosition") or (0.0, 0.0, 0.0)
            specific = val(annotation, "GetSpecificAnnotation")
            dimension = val(specific, "GetDimension2") if specific is not None else None
            if callable(dimension):
                try:
                    dimension = dimension(0)
                except Exception:  # noqa: BLE001
                    dimension = None
            system = val(dimension, "GetSystemValue3") if dimension is not None else None
            if callable(system):
                try:
                    system = system(1, None)
                except Exception:  # noqa: BLE001
                    system = None
            nominal = _number(system)
            if nominal is not None and isinstance(position, (list, tuple)) and len(position) >= 2:
                rows.append({
                    "value_mm": round(nominal * 1000.0, 3),
                    "x_mm": round(float(position[0]) * 1000.0, 3),
                    "y_mm": round(float(position[1]) * 1000.0, 3),
                })
        nxt = val(annotation, "GetNext3")
        if nxt is annotation:
            break
        annotation = nxt
    return rows


def _first_model_view(doc: Any):
    view = val(doc, "GetFirstView")
    guard = 0
    while view is not None and guard < 30:
        guard += 1
        wrapped = wrap(view)
        if val(wrapped, "Type", 1) != 1:
            return wrapped
        view = val(wrapped, "GetNextView")
    return None


def insert_model_dimensions(drawing: Any) -> Dict[str, Any]:
    """把当前图纸模型视图里、模型上已有的尺寸插进来，再做重叠和尺寸链复核。"""
    out = _result()
    view = _first_model_view(drawing)
    if view is None:
        out["detail"]["error"] = "图纸里没有模型视图"
        return out
    part = val(view, "ReferencedDocument")
    if part is None:
        out["detail"]["error"] = "视图没有参考模型"
        return out
    part = wrap(part)
    model_rows = _display_rows(part)
    marked = _mark_for_drawing(model_rows)
    model_values = [row["value_mm"] for row in model_rows]
    edges = _segment_lengths(part)
    view_name = str(val(view, "Name") or "")
    try:
        drawing.Extension.SelectByID2(
            view_name, "DRAWINGVIEW", 0, 0, 0, False, 0, none_dispatch(), 0)
    except Exception as exc:  # noqa: BLE001
        out["detail"]["error"] = "选中视图失败：%s" % exc
        return out
    _sw, md = com_doc()
    inserted = None
    try:
        inserted = md.QueryInterface(_sw.IDrawingDoc).InsertModelAnnotations3(
            SW_IMPORT_ENTIRE_MODEL, SW_INSERT_MARKED_DIMENSIONS,
            False, False, True, True)
    except KeyError:
        inserted = "unpacked"
    except Exception as exc:  # noqa: BLE001
        out["detail"]["error"] = "插入模型尺寸失败：%s" % exc
        return out
    drawing_rows = _annotation_dimensions(view)
    judged = judge_model_dimensions(model_values, drawing_rows, edges)
    out["checks"] = judged["checks"]
    out["ok"] = judged["ok"]
    out["status"] = "verified" if out["ok"] else "unverified"
    out["detail"].update({
        "view": view_name,
        "marked": marked,
        "model_values_mm": model_values,
        "drawing": drawing_rows,
        "edges_mm": edges,
        "insert_return": None if inserted == "unpacked" else inserted,
    })
    return out
