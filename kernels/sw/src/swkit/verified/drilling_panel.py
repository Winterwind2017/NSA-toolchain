"""四孔矩形板：读孔心，并给出未确认的基准候选。"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..core.com import val
from ._common import bodies, faces_of, wrap

Point = Tuple[float, float]


def _result() -> Dict[str, Any]:
    return {"ok": False, "tool": "sw_drilling_panel",
            "api": "ISurface.CylinderParams + IFace2.Normal",
            "status": "unverified", "detail": {}, "checks": {}}


def panel_from_geometry(cylinders: Sequence[Dict[str, float]],
                        planes: Sequence[Dict[str, Any]],
                        expected_centers: Optional[Sequence[Point]] = None) -> Dict[str, Any]:
    """孔型和公差一律标成未确认。基准只是候选。"""
    holes: List[Dict[str, Any]] = []
    for item in cylinders:
        center = (round(float(item["x_mm"]), 3), round(float(item["y_mm"]), 3))
        if any(abs(center[0] - old["x_mm"]) < 0.05 and abs(center[1] - old["y_mm"]) < 0.05
               for old in holes):
            continue
        holes.append({
            "x_mm": center[0],
            "y_mm": center[1],
            "diameter_mm": round(float(item["diameter_mm"]), 3),
            "hole_type_confirmed": False,
            "tolerance_confirmed": False,
        })
    candidates = []
    for axis, index in (("X", 0), ("Y", 1)):
        matching = []
        for plane in planes:
            normal = plane["normal"]
            if abs(float(normal[index])) < 0.9:
                continue
            if abs(float(normal[2])) > 0.5:
                continue
            matching.append(plane)
        if not matching:
            continue
        chosen = min(matching, key=lambda plane: float(plane["center_mm"][index]))
        candidates.append({
            "kind": "planar_face",
            "axis": axis,
            "position_mm": round(float(chosen["center_mm"][index]), 3),
            "confirmed": False,
        })
    matched = True
    if expected_centers is not None:
        pending = list(holes)
        for x_mm, y_mm in expected_centers:
            hit = None
            for hole in pending:
                if abs(hole["x_mm"] - x_mm) <= 0.05 and abs(hole["y_mm"] - y_mm) <= 0.05:
                    hit = hole
                    break
            if hit is None:
                matched = False
                break
            pending.remove(hit)
        matched = matched and not pending and len(holes) == len(list(expected_centers))
    checks = {
        "four_holes": len(holes) == 4,
        "centers_match": matched if expected_centers is not None else len(holes) == 4,
        "datum_candidates": len(candidates) >= 2,
        "hole_type_unconfirmed": all(not hole["hole_type_confirmed"] for hole in holes),
        "tolerance_unconfirmed": all(not hole["tolerance_confirmed"] for hole in holes),
        "datum_unconfirmed": all(not item["confirmed"] for item in candidates) and len(candidates) >= 2,
    }
    out = _result()
    out["checks"] = checks
    out["detail"] = {"holes": holes, "datum_candidates": candidates}
    out["ok"] = all(checks.values())
    out["status"] = "verified" if out["ok"] else "unverified"
    return out


def _face_records(doc: Any) -> Tuple[List[Dict[str, float]], List[Dict[str, Any]]]:
    cylinders: List[Dict[str, float]] = []
    planes: List[Dict[str, Any]] = []
    for body in bodies(doc, 0):
        for face in faces_of(body):
            face_w = wrap(face)
            surf = val(face_w, "GetSurface")
            if surf is None:
                continue
            if bool(val(surf, "IsCylinder")):
                params = list(val(surf, "CylinderParams") or [])
                box = list(val(face_w, "GetBox") or [])
                if len(params) < 7 or len(box) < 6:
                    continue
                cylinders.append({
                    "x_mm": (float(box[0]) + float(box[3])) / 2.0 * 1000.0,
                    "y_mm": (float(box[1]) + float(box[4])) / 2.0 * 1000.0,
                    "diameter_mm": abs(float(params[6])) * 2000.0,
                })
            elif bool(val(surf, "IsPlane")):
                normal = list(val(face_w, "Normal") or [])
                box = list(val(face_w, "GetBox") or [])
                if len(normal) < 3 or len(box) < 6:
                    continue
                planes.append({
                    "normal": (float(normal[0]), float(normal[1]), float(normal[2])),
                    "center_mm": (
                        (float(box[0]) + float(box[3])) / 2.0 * 1000.0,
                        (float(box[1]) + float(box[4])) / 2.0 * 1000.0,
                        (float(box[2]) + float(box[5])) / 2.0 * 1000.0,
                    ),
                })
    return cylinders, planes


def read_drilling_panel(doc: Any, expected_centers: Optional[Sequence[Point]] = None) -> Dict[str, Any]:
    """从实体读四孔板。孔型和公差保持未确认。"""
    cylinders, planes = _face_records(doc)
    return panel_from_geometry(cylinders, planes, expected_centers)
