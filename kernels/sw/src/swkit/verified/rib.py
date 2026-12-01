"""筋特征。原生筋看特征树类型和体积，不看 InsertRib 的返回值。"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from ..core.com import none_dispatch, val
from ._common import com_doc

__all__ = ["insert_rib", "judge_rib", "judge_native_rib", "triangular_rib"]

# 直角支架中面草图：(10,40) 到 (50,10)。筋填满 30×40 的直角三角形。
RIB_AREA_MM2 = 0.5 * 30.0 * 40.0
BRACKET_MM3 = 80.0 * 10.0 * 40.0 + 10.0 * 50.0 * 40.0


def judge_rib(features_before: int, features_after: int,
              volume_before: Optional[float], volume_after: Optional[float],
              new_types: Iterable[str]) -> Dict[str, bool]:
    types = [str(name).lower() for name in new_types]
    volume_up = (
        volume_before is not None and volume_after is not None
        and volume_after > volume_before + 0.1
    )
    return {
        "feature_added": features_after == features_before + 1,
        "type_is_rib": any("rib" in name for name in types),
        "volume_up": volume_up,
    }


def feature_rows(doc: Any) -> List[Tuple[str, str]]:
    found = []
    feat = val(doc, "FirstFeature")
    while feat is not None:
        found.append((str(val(feat, "Name") or ""), str(val(feat, "GetTypeName2") or "")))
        feat = val(feat, "GetNextFeature")
    return found


def rib_expected_mm3(thickness_mm: float) -> float:
    return RIB_AREA_MM2 * float(thickness_mm)


def judge_native_rib(types: Sequence[str], bracket_mm3: Optional[float],
                     rib_delta_mm3: Optional[float], thickness_mm: float,
                     reopened_types: Sequence[str], reopened_mm3: Optional[float]) -> Dict[str, bool]:
    """支架体积、筋的增量和重开后的总体积都要和手算一致。"""
    expected = rib_expected_mm3(thickness_mm)
    total = BRACKET_MM3 + expected
    has_rib = any("rib" == str(name).lower() for name in types)
    still = any("rib" == str(name).lower() for name in reopened_types)
    return {
        "bracket_volume": bracket_mm3 is not None and abs(bracket_mm3 - BRACKET_MM3) < 1.0,
        "type_is_rib": has_rib,
        "volume_matches": rib_delta_mm3 is not None and abs(rib_delta_mm3 - expected) < 1.0,
        "persisted": still and reopened_mm3 is not None and abs(reopened_mm3 - total) < 1.0,
    }


def _midplane(doc: Any, depth_mm: float) -> Any:
    depth = float(depth_mm) / 1000.0
    args = [
        True, False, False, 6, 0, depth, 0.0,
        False, False, False, False, 0.0, 0.0,
        False, False, False, False, True, False, True,
        False, False, False,
    ]
    return doc.FeatureManager.FeatureExtrusion3(*args)


def _boss(doc: Any, box: Tuple[float, float, float, float]) -> None:
    from .sketch_ops import create_sketch, exit_sketch, rectangle
    create_sketch(doc)
    rectangle(doc, *box)
    exit_sketch(doc)
    _midplane(doc, 40.0)


def insert_rib(doc: Any, thickness_mm: float = 6.0, two_sided: bool = True,
               reference_edge: int = 0, reverse_thickness: bool = False,
               reverse_material: bool = False) -> Dict[str, Any]:
    """在当前零件上做直角支架，再在中面草图上加原生筋。

    草图要先退出，然后按草图名称选中。选线段时这台机器上筋不会生成。
    InsertRib 成功时返回值仍是 0。
    """
    out: Dict[str, Any] = {
        "ok": False,
        "tool": "sw_rib",
        "api": "IFeatureManager.InsertRib",
        "status": "unverified",
        "detail": {},
        "checks": {},
    }
    if thickness_mm <= 0:
        out["detail"]["error"] = "厚度必须大于 0"
        return out
    from .features import _volume_mm3
    from .sketch_ops import create_sketch, exit_sketch, line
    try:
        _boss(doc, (0, 0, 80, 10))
        _boss(doc, (0, 10, 10, 60))
        bracket = _volume_mm3(doc)
        create_sketch(doc)
        line(doc, 10, 40, 50, 10)
        datum = none_dispatch()
        doc.SketchManager.FullyDefineSketch(
            1, True, 2 | 4 | 512, True, 3, datum, 3, datum, -1, -1)
        exit_sketch(doc)
        sketches = [name for name, kind in feature_rows(doc) if kind == "ProfileFeature"]
        if not sketches:
            out["detail"]["error"] = "没有找到筋草图"
            return out
        selected = doc.Extension.SelectByID2(
            sketches[-1], "SKETCH", 0, 0, 0, False, 0, none_dispatch(), 0)
        _sw, md = com_doc()
        returned = md.FeatureManager.InsertRib(
            bool(two_sided),
            bool(reverse_thickness),
            float(thickness_mm) / 1000.0,
            int(reference_edge),
            bool(reverse_material),
            False,
            False,
            0.0,
            False,
            False,
        )
    except Exception as exc:  # noqa: BLE001
        out["detail"]["error"] = "%s: %s" % (type(exc).__name__, exc)
        return out
    volume_after = _volume_mm3(doc)
    delta = None if bracket is None or volume_after is None else volume_after - bracket
    types = [kind for _name, kind in feature_rows(doc)]
    checks = {
        "bracket_volume": bracket is not None and abs(bracket - BRACKET_MM3) < 1.0,
        "type_is_rib": any(str(kind).lower() == "rib" for kind in types),
        "volume_matches": delta is not None and abs(delta - rib_expected_mm3(thickness_mm)) < 1.0,
    }
    out["checks"] = checks
    out["detail"].update({
        "thickness_mm": float(thickness_mm),
        "sketch": sketches[-1],
        "sketch_selected": bool(selected),
        "returned": str(returned),
        "bracket_mm3": bracket,
        "volume_mm3": volume_after,
        "rib_delta_mm3": delta,
        "expected_rib_mm3": rib_expected_mm3(thickness_mm),
    })
    out["ok"] = all(checks.values())
    if out["ok"]:
        out["status"] = "verified"
    return out


def triangular_rib(doc: Any, base_mm: float = 30.0, height_mm: float = 20.0,
                   length_mm: float = 40.0) -> Dict[str, Any]:
    """直角三角形截面的筋，沿长度拉伸。体积必须等于底×高×长的一半。"""
    out: Dict[str, Any] = {
        "ok": False, "tool": "sw_triangular_rib",
        "api": "Sketch lines + FeatureExtrusion3",
        "status": "unverified", "detail": {}, "checks": {},
    }
    if min(base_mm, height_mm, length_mm) <= 0:
        out["detail"]["error"] = "底、高、长都必须大于 0"
        return out
    from .features import _volume_mm3, extrude
    from .sketch_ops import create_sketch, line
    expected = 0.5 * base_mm * height_mm * length_mm
    try:
        create_sketch(doc)
        line(doc, 0, 0, base_mm, 0)
        line(doc, base_mm, 0, 0, height_mm)
        line(doc, 0, height_mm, 0, 0)
        made = extrude(doc, length_mm)
    except Exception as exc:  # noqa: BLE001
        out["detail"]["error"] = "%s: %s" % (type(exc).__name__, exc)
        return out
    volume = _volume_mm3(doc)
    close = volume is not None and abs(volume - expected) / expected < 0.05
    out["checks"] = {
        "extrude_ok": bool(made.get("ok")),
        "volume_matches": close,
    }
    out["detail"].update({
        "expected_mm3": expected,
        "volume_mm3": volume,
        "native_rib": "原生筋是 sw_rib，这一项只是三角形拉伸",
    })
    out["ok"] = all(out["checks"].values())
    out["status"] = "verified" if out["ok"] else "unverified"
    return out
