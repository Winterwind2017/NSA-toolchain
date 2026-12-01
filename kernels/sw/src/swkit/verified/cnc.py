"""CNC 圆角与减重。几何与读回为判据，不看 API 返回值。"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..core.com import none_dispatch, val
from ._common import bodies, com_doc, faces_of, wrap

__all__ = [
    "face_fillet", "fillet_drop_mm3", "judge_face_fillet",
    "judge_setback", "setback_fillet",
    "judge_semantic_fillet", "semantic_edge_fillet",
    "judge_pocket_slot", "pocket_and_slot",
    "judge_variable_fillet", "variable_fillet",
    "judge_hold_line_fillet", "hold_line_fillet",
]

PLATE_MM = (80.0, 40.0, 20.0)


def fillet_drop_mm3(length_mm: float, radius_mm: float) -> float:
    """直角边上圆角去掉的体积：长度乘以方块减去四分之一圆。"""
    return float(length_mm) * float(radius_mm) ** 2 * (1.0 - math.pi / 4.0)


def judge_face_fillet(type_code: Optional[int], radius_mm: float,
                      read_radius_m: Optional[float], volume_before: Optional[float],
                      volume_after: Optional[float], edge_mm: float) -> Dict[str, bool]:
    expected = fillet_drop_mm3(edge_mm, radius_mm)
    delta = None
    if volume_before is not None and volume_after is not None:
        delta = volume_before - volume_after
    radius_ok = read_radius_m is not None and abs(float(read_radius_m) * 1000.0 - radius_mm) < 0.05
    return {
        "face_type": type_code == 2,
        "radius_mm": radius_ok,
        "volume_drop": delta is not None and abs(delta - expected) < 1.0,
    }


def _extreme_face(doc: Any, axis: int, sign: float) -> Any:
    chosen = None
    score = -1e9
    for body in bodies(doc, 0):
        for face in faces_of(body):
            normal = list(val(wrap(face), "Normal") or [])
            box = list(val(wrap(face), "GetBox") or [])
            if len(normal) < 3 or len(box) < 6:
                continue
            if float(normal[axis]) * sign < 0.9:
                continue
            mid = (float(box[axis]) + float(box[axis + 3])) / 2.0
            if mid * sign > score:
                score = mid * sign
                chosen = face
    return chosen


def _fillet_definition(doc: Any) -> Tuple[Optional[int], Optional[float]]:
    feat = val(doc, "FirstFeature")
    while feat is not None:
        if "fillet" in str(val(feat, "GetTypeName2") or "").lower():
            definition = val(feat, "GetDefinition")
            return val(definition, "Type"), val(definition, "DefaultRadius")
        feat = val(feat, "GetNextFeature")
    return None, None


def face_fillet(doc: Any, radius_mm: float = 4.0) -> Dict[str, Any]:
    """在当前零件上做 80×40×20 的板，再在顶面和侧面之间加面圆角。"""
    out: Dict[str, Any] = {
        "ok": False, "tool": "sw_face_fillet",
        "api": "CreateDefinition(swFmFillet) + Initialize(swFaceFillet) + SetFaces",
        "status": "unverified", "detail": {}, "checks": {},
    }
    if radius_mm <= 0 or radius_mm >= min(PLATE_MM[1], PLATE_MM[2]):
        out["detail"]["error"] = "半径必须大于 0，并且小于板的宽和高"
        return out
    from .features import _volume_mm3, extrude
    from .sketch_ops import create_sketch, rectangle
    length, width, height = PLATE_MM
    try:
        create_sketch(doc)
        rectangle(doc, 0, 0, length, width)
        made = extrude(doc, height)
        if not made.get("ok"):
            out["detail"]["error"] = "底板没有生成"
            return out
        before = _volume_mm3(doc)
        top = _extreme_face(doc, 2, 1.0)
        side = _extreme_face(doc, 1, 1.0)
        if top is None or side is None:
            out["detail"]["error"] = "没有找到顶面或侧面"
            return out
        top.Select2(False, 2)
        side.Select2(True, 4)
        data = doc.FeatureManager.CreateDefinition(1)
        if data is None or not data.Initialize(2):
            out["detail"]["error"] = "面圆角定义没有初始化"
            return out
        data.DefaultRadius = float(radius_mm) / 1000.0
        import pythoncom
        import win32com.client
        data.SetFaces(1, win32com.client.VARIANT(
            pythoncom.VT_ARRAY | pythoncom.VT_DISPATCH, [top]))
        data.SetFaces(2, win32com.client.VARIANT(
            pythoncom.VT_ARRAY | pythoncom.VT_DISPATCH, [side]))
        doc.FeatureManager.CreateFeature(data)
    except Exception as exc:  # noqa: BLE001
        out["detail"]["error"] = "%s: %s" % (type(exc).__name__, exc)
        return out
    after = _volume_mm3(doc)
    type_code, radius = _fillet_definition(doc)
    checks = judge_face_fillet(type_code, radius_mm, radius, before, after, length)
    out["checks"] = checks
    out["detail"].update({
        "radius_mm": float(radius_mm),
        "type": type_code,
        "radius_read_m": radius,
        "volume_before_mm3": before,
        "volume_after_mm3": after,
        "expected_drop_mm3": round(fillet_drop_mm3(length, radius_mm), 3),
    })
    out["ok"] = all(checks.values())
    if out["ok"]:
        out["status"] = "verified"
    return out


def judge_setback(distances_m, distance_mm: float, volume_before: Optional[float],
                  volume_after: Optional[float]) -> Dict[str, bool]:
    values = [float(item) * 1000.0 for item in list(distances_m or [])]
    return {
        "three_distances": len(values) == 3 and all(abs(item - distance_mm) < 0.05 for item in values),
        "volume_drop": (
            volume_before is not None and volume_after is not None
            and volume_after < volume_before - 1.0
        ),
    }


def _corner_edges(doc: Any, corner: Tuple[float, float, float]):
    vertex = None
    gap = 1e9
    edges = []
    pool = []
    for body in bodies(doc, 0):
        for edge in list(val(wrap(body), "GetEdges") or []):
            pool.append(edge)
            for end in (val(edge, "GetStartVertex"), val(edge, "GetEndVertex")):
                raw = val(end, "GetPoint") if end is not None else None
                if raw is None:
                    continue
                point = tuple(float(item) for item in list(raw)[:3])
                dist = sum((point[i] - corner[i]) ** 2 for i in range(3)) ** 0.5
                if dist < gap:
                    gap = dist
                    vertex = end
    if vertex is None:
        return None, []
    origin = tuple(float(item) for item in list(val(vertex, "GetPoint"))[:3])
    for edge in pool:
        for end in (val(edge, "GetStartVertex"), val(edge, "GetEndVertex")):
            raw = val(end, "GetPoint") if end is not None else None
            if raw is None:
                continue
            point = tuple(float(item) for item in list(raw)[:3])
            if sum((point[i] - origin[i]) ** 2 for i in range(3)) ** 0.5 < 1e-6:
                edges.append(edge)
                break
    return vertex, edges[:3]


def _read_setback(doc: Any, feature: Any):
    import pythoncom
    import win32com.client
    definition = val(feature, "GetDefinition")
    if definition is None or not definition.AccessSelections(doc, none_dispatch()):
        return []
    vertices = definition.GetSetbackVertices
    if callable(vertices):
        vertices = vertices()
    if not vertices:
        return []
    holder = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_VARIANT, None)
    return list(definition.GetSetbackVertexDistance(list(vertices)[0], holder) or [])


def setback_fillet(doc: Any, radius_mm: float = 3.0, distance_mm: float = 2.0) -> Dict[str, Any]:
    """在 40×30×20 板的一个角上做退刀圆角，再读回三条边上的距离。"""
    out: Dict[str, Any] = {
        "ok": False, "tool": "sw_setback_fillet",
        "api": "FeatureFillet3 corner setback + GetSetbackVertexDistance",
        "status": "unverified", "detail": {}, "checks": {},
    }
    if radius_mm <= 0 or distance_mm <= 0:
        out["detail"]["error"] = "半径和退刀距离都必须大于 0"
        return out
    from .features import _volume_mm3, extrude
    from .sketch_ops import create_sketch, rectangle
    try:
        create_sketch(doc)
        rectangle(doc, 0, 0, 40, 30)
        made = extrude(doc, 20)
        if not made.get("ok"):
            out["detail"]["error"] = "底板没有生成"
            return out
        before = _volume_mm3(doc)
        vertex, edges = _corner_edges(doc, (0.04, 0.03, 0.02))
        if vertex is None or len(edges) != 3:
            out["detail"]["error"] = "角上没有三条边"
            out["detail"]["edges"] = len(edges)
            return out
        doc.ClearSelection2(True)
        for index, edge in enumerate(edges):
            edge.Select2(index > 0, 1)
        vertex.Select2(True, 0)
        import pythoncom
        import win32com.client
        distances = win32com.client.VARIANT(
            pythoncom.VT_ARRAY | pythoncom.VT_R8, [float(distance_mm) / 1000.0] * 3)
        feature = doc.FeatureManager.FeatureFillet3(
            35, float(radius_mm) / 1000.0, 0.0, 0.0, 0, 0, 0,
            0, 0, 0, distances, 0, 0, 0)
        after = _volume_mm3(doc)
        read = _read_setback(doc, feature)
    except Exception as exc:  # noqa: BLE001
        out["detail"]["error"] = "%s: %s" % (type(exc).__name__, exc)
        return out
    checks = judge_setback(read, distance_mm, before, after)
    out["checks"] = checks
    out["detail"].update({
        "distance_mm": float(distance_mm),
        "radius_mm": float(radius_mm),
        "distances_m": [round(float(item), 6) for item in read],
        "volume_before_mm3": before,
        "volume_after_mm3": after,
    })
    out["ok"] = all(checks.values())
    if out["ok"]:
        out["status"] = "verified"
    return out


def _edge_endpoints(edge: Any) -> Optional[Tuple[Tuple[float, float, float], Tuple[float, float, float]]]:
    sv = val(edge, "GetStartVertex")
    ev = val(edge, "GetEndVertex")
    if sv is None or ev is None:
        return None
    p1 = list(val(sv, "GetPoint") or [])
    p2 = list(val(ev, "GetPoint") or [])
    if len(p1) < 3 or len(p2) < 3:
        return None
    return (float(p1[0]), float(p1[1]), float(p1[2])), (float(p2[0]), float(p2[1]), float(p2[2]))


def _line_edge_axis(edge: Any) -> Tuple[Optional[int], float]:
    curve = val(edge, "GetCurve")
    if curve is None or not bool(val(curve, "IsLine")):
        return None, 0.0
    pts = _edge_endpoints(edge)
    if pts is None:
        return None, 0.0
    p1, p2 = pts
    delta = [p2[i] - p1[i] for i in range(3)]
    length = sum(x * x for x in delta) ** 0.5
    if length < 1e-9:
        return None, 0.0
    for idx in range(3):
        if abs(delta[idx]) / length > 0.99:
            return idx, length * 1000.0
    return None, length * 1000.0


def judge_semantic_fillet(axis_index: int, radius_mm: float, edge_length_mm: float,
                          volume_before: Optional[float], volume_after: Optional[float],
                          cylinders_by_axis: Dict[int, int],
                          sharp_by_axis: Dict[int, int]) -> Dict[str, bool]:
    expected = 4.0 * fillet_drop_mm3(edge_length_mm, radius_mm)
    delta = None
    if volume_before is not None and volume_after is not None:
        delta = volume_before - volume_after
    others = [idx for idx in (0, 1, 2) if idx != axis_index]
    return {
        "volume_drop": delta is not None and abs(delta - expected) < 1.0,
        "target_cylinders": (
            cylinders_by_axis.get(axis_index) == 4
            and all(cylinders_by_axis.get(idx, 0) == 0 for idx in others)
        ),
        "other_axes_sharp": (
            sharp_by_axis.get(axis_index, 0) == 0
            and all(sharp_by_axis.get(idx, 0) == 4 for idx in others)
        ),
    }


def semantic_edge_fillet(doc: Any, axis: str = "z", radius_mm: float = 4.0) -> Dict[str, Any]:
    """在 80×40×20 板上只圆指定方向的 4 条边，其余两个方向的边保持 90° 尖角。"""
    out: Dict[str, Any] = {
        "ok": False, "tool": "sw_semantic_fillet",
        "api": "Edge direction filter + FeatureFillet3(Options=2)",
        "status": "unverified", "detail": {}, "checks": {},
    }
    axis_map = {"x": 0, "y": 1, "z": 2}
    key = str(axis).strip().lower()
    if key not in axis_map:
        out["detail"]["error"] = "axis 只能是 x / y / z"
        return out
    axis_idx = axis_map[key]
    dims = PLATE_MM
    other_min = min(dims[i] for i in (0, 1, 2) if i != axis_idx)
    if radius_mm <= 0 or radius_mm * 2.0 >= other_min:
        out["detail"]["error"] = "半径必须大于 0 且小于垂直方向板宽的一半"
        return out
    from .features import _volume_mm3, extrude
    from .sketch_ops import create_sketch, rectangle
    try:
        create_sketch(doc)
        rectangle(doc, 0, 0, dims[0], dims[1])
        made = extrude(doc, dims[2])
        if not made.get("ok"):
            out["detail"]["error"] = "底板没有生成"
            return out
        before = _volume_mm3(doc)
        doc.ClearSelection2(True)
        picked = 0
        for body in bodies(doc, 0):
            for edge in list(val(wrap(body), "GetEdges") or []):
                ax, _length = _line_edge_axis(edge)
                if ax == axis_idx and edge.Select2(picked > 0, 0):
                    picked += 1
        if picked != 4:
            out["detail"]["error"] = "目标方向应选中 4 条边，实际 %d" % picked
            return out
        _sw, md = com_doc()
        md.FeatureManager.FeatureFillet3(
            2, float(radius_mm) / 1000.0, 0.0, 0.0, 0, 0, 0,
            None, None, None, None, None, None, None)
        after = _volume_mm3(doc)
        cyl_axes = {0: 0, 1: 0, 2: 0}
        for body in bodies(doc, 0):
            for face in faces_of(body):
                surf = val(wrap(face), "GetSurface")
                if surf is not None and bool(val(surf, "IsCylinder")):
                    params = list(val(surf, "CylinderParams") or [])
                    if len(params) >= 7:
                        r_mm = float(params[6]) * 1000.0
                        if abs(r_mm - float(radius_mm)) < 0.05:
                            for idx in range(3):
                                if abs(float(params[3 + idx])) > 0.99:
                                    cyl_axes[idx] += 1
        sharp_axes = {0: 0, 1: 0, 2: 0}
        for body in bodies(doc, 0):
            for edge in list(val(wrap(body), "GetEdges") or []):
                ax, _length = _line_edge_axis(edge)
                if ax is None:
                    continue
                adj = list(val(edge, "GetTwoAdjacentFaces2") or [])
                if len(adj) == 2:
                    s0 = val(wrap(adj[0]), "GetSurface")
                    s1 = val(wrap(adj[1]), "GetSurface")
                    if s0 is not None and s1 is not None and bool(val(s0, "IsPlane")) and bool(val(s1, "IsPlane")):
                        n0 = list(val(wrap(adj[0]), "Normal") or [])
                        n1 = list(val(wrap(adj[1]), "Normal") or [])
                        if len(n0) >= 3 and len(n1) >= 3:
                            dot = abs(sum(float(n0[i]) * float(n1[i]) for i in range(3)))
                            if dot < 0.01:
                                sharp_axes[ax] += 1
    except Exception as exc:  # noqa: BLE001
        out["detail"]["error"] = "%s: %s" % (type(exc).__name__, exc)
        return out
    checks = judge_semantic_fillet(
        axis_idx, float(radius_mm), dims[axis_idx], before, after, cyl_axes, sharp_axes)
    out["checks"] = checks
    out["detail"].update({
        "axis": key,
        "radius_mm": float(radius_mm),
        "picked_edges": picked,
        "volume_before_mm3": before,
        "volume_after_mm3": after,
        "expected_drop_mm3": round(4.0 * fillet_drop_mm3(dims[axis_idx], radius_mm), 3),
        "cylinders_by_axis": cyl_axes,
        "sharp_edges_by_axis": sharp_axes,
    })
    out["ok"] = all(checks.values())
    if out["ok"]:
        out["status"] = "verified"
    return out


def judge_pocket_slot(plate_mm3: float, after_pocket_mm3: Optional[float],
                      after_slot_mm3: Optional[float],
                      pocket_mm3: float, slot_mm3: float,
                      slot_cylinders: int) -> Dict[str, bool]:
    pocket_ok = (
        after_pocket_mm3 is not None
        and abs((plate_mm3 - after_pocket_mm3) - pocket_mm3) < 1.0
    )
    slot_ok = (
        after_pocket_mm3 is not None and after_slot_mm3 is not None
        and abs((after_pocket_mm3 - after_slot_mm3) - slot_mm3) < 1.0
    )
    total_ok = (
        after_slot_mm3 is not None
        and abs(after_slot_mm3 - (plate_mm3 - pocket_mm3 - slot_mm3)) < 1.0
    )
    return {
        "pocket_volume": pocket_ok,
        "slot_volume": slot_ok,
        "total_volume": total_ok,
        "slot_ends": int(slot_cylinders) >= 2,
    }


def pocket_and_slot(doc: Any, pocket_depth_mm: float = 8.0,
                    slot_width_mm: float = 12.0, slot_span_mm: float = 20.0) -> Dict[str, Any]:
    """在 100×60×20 板上切一个 30×20 盲减重口袋和一个贯穿长圆槽，按体积核对空腔。"""
    out: Dict[str, Any] = {
        "ok": False, "tool": "sw_pocket_slot",
        "api": "CreateCornerRectangle + CreateSketchSlot + FeatureCut4",
        "status": "unverified", "detail": {}, "checks": {},
    }
    plate_l, plate_w, plate_h = 100.0, 60.0, 20.0
    if not (0.5 < pocket_depth_mm < plate_h):
        out["detail"]["error"] = "口袋深度必须大于 0.5 且小于板厚 20 mm"
        return out
    if slot_width_mm <= 1.0 or slot_span_mm <= 1.0 or slot_width_mm >= 28.0 or slot_span_mm + slot_width_mm >= 50.0:
        out["detail"]["error"] = "长圆槽尺寸超出右侧安全区域"
        return out
    from .cuts import cut_extrude
    from .features import _volume_mm3, extrude
    from .sketch_ops import create_sketch, exit_sketch, rectangle
    plate_vol = plate_l * plate_w * plate_h
    pocket_vol = 30.0 * 20.0 * float(pocket_depth_mm)
    radius = float(slot_width_mm) / 2.0
    slot_vol = (float(slot_span_mm) * float(slot_width_mm) + math.pi * radius * radius) * plate_h
    try:
        create_sketch(doc)
        rectangle(doc, 0, 0, plate_l, plate_w)
        if not extrude(doc, plate_h).get("ok"):
            out["detail"]["error"] = "底板没有生成"
            return out
        v0 = _volume_mm3(doc)

        # 盲减重口袋：x∈[10,40], y∈[20,40]
        top = _extreme_face(doc, 2, 1.0)
        if top is None:
            out["detail"]["error"] = "没有找到顶面"
            return out
        doc.ClearSelection2(True)
        top.Select2(False, 0)
        doc.SketchManager.InsertSketch(True)
        rectangle(doc, 10, 20, 40, 40)
        exit_sketch(doc)
        cut_extrude(doc, float(pocket_depth_mm), through_all=False)
        v1 = _volume_mm3(doc)

        # 贯穿长圆槽：中心在 (70, 30)
        top = _extreme_face(doc, 2, 1.0)
        doc.ClearSelection2(True)
        top.Select2(False, 0)
        doc.SketchManager.InsertSketch(True)
        x1 = (70.0 - float(slot_span_mm) / 2.0) / 1000.0
        x2 = (70.0 + float(slot_span_mm) / 2.0) / 1000.0
        y = 30.0 / 1000.0
        doc.SketchManager.CreateSketchSlot(
            0, 0, float(slot_width_mm) / 1000.0,
            x1, y, 0.0,
            x2, y, 0.0,
            0.0, 0.0, 0.0,
            1, False,
        )
        exit_sketch(doc)
        cut_extrude(doc, plate_h, through_all=True)
        v2 = _volume_mm3(doc)

        slot_cyls = 0
        for body in bodies(doc, 0):
            for face in faces_of(body):
                surf = val(wrap(face), "GetSurface")
                if surf is not None and bool(val(surf, "IsCylinder")):
                    params = list(val(surf, "CylinderParams") or [])
                    if len(params) >= 7 and abs(float(params[6]) * 1000.0 - radius) < 0.05:
                        slot_cyls += 1
    except Exception as exc:  # noqa: BLE001
        out["detail"]["error"] = "%s: %s" % (type(exc).__name__, exc)
        return out
    checks = judge_pocket_slot(v0 or plate_vol, v1, v2, pocket_vol, slot_vol, slot_cyls)
    out["checks"] = checks
    out["detail"].update({
        "plate_mm3": v0,
        "after_pocket_mm3": v1,
        "after_slot_mm3": v2,
        "expected_pocket_mm3": round(pocket_vol, 3),
        "expected_slot_mm3": round(slot_vol, 3),
        "expected_final_mm3": round(plate_vol - pocket_vol - slot_vol, 3),
        "slot_cylinders": slot_cyls,
    })
    out["ok"] = all(checks.values())
    if out["ok"]:
        out["status"] = "verified"
    return out


def judge_variable_fillet(type_name: str, start_mm: float, end_mm: float,
                          read_ends_mm: Sequence[float],
                          expected_controls: Sequence[Tuple[float, float]],
                          read_controls: Sequence[Tuple[float, float]],
                          volume_before: Optional[float], volume_after: Optional[float],
                          edge_mm: float) -> Dict[str, bool]:
    ends = sorted(float(x) for x in read_ends_mm)
    target_ends = sorted((float(start_mm), float(end_mm)))
    ends_ok = (
        len(ends) == 2
        and abs(ends[0] - target_ends[0]) < 0.05
        and abs(ends[1] - target_ends[1]) < 0.05
        and abs(ends[1] - ends[0]) > 0.1
    )
    ctrl_ok = len(read_controls) == len(expected_controls) and all(
        abs(float(rl) - float(el) * 100.0) < 0.5 and abs(float(rr) - float(er)) < 0.05
        for (el, er), (rl, rr) in zip(expected_controls, read_controls)
    )
    low = fillet_drop_mm3(edge_mm, min(start_mm, end_mm))
    high = fillet_drop_mm3(edge_mm, max(start_mm, end_mm))
    delta = None if volume_before is None or volume_after is None else volume_before - volume_after
    return {
        "type_is_var_fillet": str(type_name) == "VarFillet",
        "end_radii": ends_ok,
        "control_points": ctrl_ok,
        "volume_between": delta is not None and low < delta < high,
    }


def variable_fillet(doc: Any, start_mm: float = 2.0, end_mm: float = 5.0) -> Dict[str, Any]:
    """60×30×16 板的单条顶边做可变半径圆角（options=7，绝不走 0/1）。读回两端半径与中间控制点。"""
    out: Dict[str, Any] = {
        "ok": False, "tool": "sw_variable_fillet",
        "api": "FeatureFillet3(Options=7, Ftyp=1) + IVariableFilletFeatureData2",
        "status": "unverified", "detail": {}, "checks": {},
    }
    if min(start_mm, end_mm) <= 0 or max(start_mm, end_mm) >= 12.0 or abs(start_mm - end_mm) < 0.2:
        out["detail"]["error"] = "两端半径必须为正、小于 12 mm 且互不相等"
        return out
    from .features import _volume_mm3, extrude
    from .sketch_ops import create_sketch, rectangle
    import pythoncom
    import win32com.client

    controls = (
        (0.25, round(start_mm + 0.25 * (end_mm - start_mm), 3)),
        (0.50, round(start_mm + 0.50 * (end_mm - start_mm), 3)),
        (0.75, round(start_mm + 0.75 * (end_mm - start_mm), 3)),
    )
    try:
        create_sketch(doc)
        rectangle(doc, 0, 0, 60, 30)
        if not extrude(doc, 16).get("ok"):
            out["detail"]["error"] = "底板没有生成"
            return out
        before = _volume_mm3(doc)
        target = None
        for body in bodies(doc, 0):
            for edge in list(val(wrap(body), "GetEdges") or []):
                pts = _edge_endpoints(edge)
                if pts is None:
                    continue
                a, b = pts
                if (abs(abs(a[0] - b[0]) - 0.060) < 1e-4
                        and abs(a[1] - 0.030) < 1e-4 and abs(b[1] - 0.030) < 1e-4
                        and abs(a[2] - 0.016) < 1e-4 and abs(b[2] - 0.016) < 1e-4):
                    target = edge
                    break
        if target is None:
            out["detail"]["error"] = "没有找到 60 mm 顶边"
            return out
        a, b = _edge_endpoints(target)
        doc.ClearSelection2(True)
        target.Select2(False, 1)
        for frac, _r in controls:
            xyz = [a[i] + frac * (b[i] - a[i]) for i in range(3)]
            doc.Extension.SelectByID2(
                "", "POINTREF", xyz[0], xyz[1], xyz[2], True, 256, none_dispatch(), 0)
        radii = win32com.client.VARIANT(
            pythoncom.VT_ARRAY | pythoncom.VT_R8, [float(start_mm) / 1000.0, float(end_mm) / 1000.0])
        pt_radii = win32com.client.VARIANT(
            pythoncom.VT_ARRAY | pythoncom.VT_R8, [float(r) / 1000.0 for _f, r in controls])
        # Options = Propagate(1) + Uniform(2) + VarRadiusType(4) = 7（禁止 0/1）
        feature = doc.FeatureManager.FeatureFillet3(
            7, 0.0, 0.0, 0.0, 1, 0, 0, radii, 0, 0, 0, pt_radii, 0, 0)
        after = _volume_mm3(doc)
        type_name = "" if feature is None else str(val(feature, "GetTypeName2") or "")
        read_ends: List[float] = []
        read_controls: List[Tuple[float, float]] = []
        defn = None if feature is None else val(feature, "GetDefinition")
        if defn is not None and defn.AccessSelections(doc, none_dispatch()):
            try:
                fe = defn.GetFilletEdgeAtIndex(0)
                if fe is not None:
                    for vtx in (val(fe, "GetStartVertex"), val(fe, "GetEndVertex")):
                        if vtx is not None:
                            read_ends.append(round(float(defn.GetRadius(vtx)) * 1000.0, 4))
                cnt = int(val(defn, "GetControlPointsCount") or 0)
                for idx in range(cnt):
                    loc = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_R8, 0.0)
                    ed = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_DISPATCH, None)
                    rad = float(defn.GetControlPointRadiusAtIndex(idx, loc, ed)) * 1000.0
                    read_controls.append((round(float(loc.value), 3), round(rad, 4)))
            finally:
                try:
                    defn.ReleaseSelectionAccess()
                except Exception:
                    pass
    except Exception as exc:  # noqa: BLE001
        out["detail"]["error"] = "%s: %s" % (type(exc).__name__, exc)
        return out
    checks = judge_variable_fillet(
        type_name, start_mm, end_mm, read_ends, controls, read_controls, before, after, 60.0)
    out["checks"] = checks
    out["detail"].update({
        "type_name": type_name,
        "start_mm": float(start_mm),
        "end_mm": float(end_mm),
        "read_ends_mm": read_ends,
        "read_controls": [{"loc_pct": loc, "radius_mm": rad} for loc, rad in read_controls],
        "volume_before_mm3": before,
        "volume_after_mm3": after,
        "volume_drop_mm3": None if before is None or after is None else round(before - after, 3),
    })
    out["ok"] = all(checks.values())
    if out["ok"]:
        out["status"] = "verified"
    return out


def judge_hold_line_fillet(type_code: Optional[int], hold_line_count: int,
                           offset_mm: float, edge_mm: float,
                           volume_before: Optional[float], volume_after: Optional[float],
                           inner_top_max_y_mm: Optional[float],
                           plate_width_mm: float = 50.0) -> Dict[str, bool]:
    expected = fillet_drop_mm3(edge_mm, offset_mm)
    delta = None if volume_before is None or volume_after is None else volume_before - volume_after
    boundary = plate_width_mm - offset_mm
    return {
        "face_type": type_code == 2,
        "hold_line_count": int(hold_line_count) == 1,
        "volume_matches_offset": delta is not None and abs(delta - expected) < 2.0,
        "stops_at_hold_line": inner_top_max_y_mm is not None and abs(inner_top_max_y_mm - boundary) < 0.05,
    }


def hold_line_fillet(doc: Any, offset_mm: float = 6.0) -> Dict[str, Any]:
    """在 60×50×16 板顶面投影保持线（距 +Y 边 offset_mm），用 mark 2/4/32 与 options=16 做保持线圆角。

    故意把 R1 写成 2 mm（与 offset_mm 不同），只有圆角真正停在保持线上，体积下降才会对齐 offset_mm。
    """
    out: Dict[str, Any] = {
        "ok": False, "tool": "sw_hold_line_fillet",
        "api": "InsertSplitLineProject + FeatureFillet3(Options=16, Ftyp=2, marks 2/4/32)",
        "status": "unverified", "detail": {}, "checks": {},
    }
    if not (3.0 <= offset_mm <= 12.0):
        out["detail"]["error"] = "保持线距离必须在 3 到 12 mm 之间"
        return out
    from .features import _volume_mm3, extrude
    from .sketch_ops import create_sketch, exit_sketch, line, rectangle
    plate_l, plate_w, plate_h = 60.0, 50.0, 16.0
    hold_y = plate_w - float(offset_mm)
    hold_y_m = hold_y / 1000.0
    try:
        create_sketch(doc)
        rectangle(doc, 0, 0, plate_l, plate_w)
        if not extrude(doc, plate_h).get("ok"):
            out["detail"]["error"] = "底板没有生成"
            return out
        create_sketch(doc)
        line(doc, 0, hold_y, plate_l, hold_y)
        active = val(doc.SketchManager, "ActiveSketch")
        sk_name = str(val(active, "Name") or "草图2")
        exit_sketch(doc)
        top = _extreme_face(doc, 2, 1.0)
        if top is None:
            out["detail"]["error"] = "没有找到顶面"
            return out
        doc.ClearSelection2(True)
        doc.Extension.SelectByID2(sk_name, "SKETCH", 0, 0, 0, False, 4, none_dispatch(), 0)
        top.Select2(True, 1)
        _sw, md = com_doc()
        md.InsertSplitLineProject(True, True)
        before = _volume_mm3(doc)

        outer_top = side = hold_edge = None
        for body in bodies(doc, 0):
            for f in faces_of(body):
                box = list(val(wrap(f), "GetBox") or [])
                if len(box) < 6:
                    continue
                if abs(float(box[2]) - 0.016) < 1e-4 and abs(float(box[5]) - 0.016) < 1e-4:
                    if abs(float(box[1]) - hold_y_m) < 1e-4 and abs(float(box[4]) - 0.050) < 1e-4:
                        outer_top = f
                if abs(float(box[1]) - 0.050) < 1e-4 and abs(float(box[4]) - 0.050) < 1e-4:
                    side = f
            for e in list(val(wrap(body), "GetEdges") or []):
                pts = _edge_endpoints(e)
                if pts is None:
                    continue
                a, b = pts
                if (abs(abs(a[0] - b[0]) - 0.060) < 1e-4
                        and abs(a[1] - hold_y_m) < 1e-4 and abs(b[1] - hold_y_m) < 1e-4
                        and abs(a[2] - 0.016) < 1e-4 and abs(b[2] - 0.016) < 1e-4):
                    hold_edge = e
        if outer_top is None or side is None or hold_edge is None:
            out["detail"]["error"] = "分割后的顶面条带、侧面或保持线未找到"
            return out

        doc.ClearSelection2(True)
        outer_top.Select2(False, 2)
        side.Select2(True, 4)
        hold_edge.Select2(True, 32)
        # 故意给不同的 R1 (2 mm)，证明最终半径由保持线决定而不是 R1
        dummy_r = 0.002 if abs(offset_mm - 2.0) > 0.5 else 0.001
        feature = doc.FeatureManager.FeatureFillet3(
            16, dummy_r, 0.0, 0.0, 2, 0, 0,
            0, 0, 0, 0, 0, 0, 0)
        after = _volume_mm3(doc)
        type_code = None
        hlc = 0
        if feature is not None:
            defn = val(feature, "GetDefinition")
            if defn is not None:
                type_code = val(defn, "Type")
                hlc = int(val(defn, "GetHoldLineCount") or 0)
        inner_max_y = None
        for body in bodies(doc, 0):
            for f in faces_of(body):
                box = list(val(wrap(f), "GetBox") or [])
                normal = list(val(wrap(f), "Normal") or [])
                if len(box) >= 6 and len(normal) >= 3 and float(normal[2]) > 0.9:
                    if abs(float(box[2]) - 0.016) < 1e-4 and abs(float(box[5]) - 0.016) < 1e-4:
                        inner_max_y = round(float(box[4]) * 1000.0, 3)
    except Exception as exc:  # noqa: BLE001
        out["detail"]["error"] = "%s: %s" % (type(exc).__name__, exc)
        return out
    checks = judge_hold_line_fillet(
        type_code, hlc, offset_mm, plate_l, before, after, inner_max_y, plate_w)
    out["checks"] = checks
    out["detail"].update({
        "offset_mm": float(offset_mm),
        "dummy_r1_mm": round(dummy_r * 1000.0, 3),
        "type": type_code,
        "hold_line_count": hlc,
        "inner_top_max_y_mm": inner_max_y,
        "expected_boundary_y_mm": round(hold_y, 3),
        "volume_before_mm3": before,
        "volume_after_mm3": after,
        "volume_drop_mm3": None if before is None or after is None else round(before - after, 3),
        "expected_drop_mm3": round(fillet_drop_mm3(plate_l, offset_mm), 3),
    })
    out["ok"] = all(checks.values())
    if out["ok"]:
        out["status"] = "verified"
    return out

