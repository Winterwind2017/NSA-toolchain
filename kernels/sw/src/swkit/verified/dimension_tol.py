"""只读零件上已经显示的线性尺寸公差。"""

from __future__ import annotations

from typing import Any, Dict, Optional

from ..core.com import val
from ._common import iter_features

SW_TOL_BILATERAL = 2


def _result(tool: str, api: str) -> Dict[str, Any]:
    return {"ok": False, "tool": tool, "api": api, "status": "unverified",
            "detail": {}, "checks": {}}


def _number(value: Any) -> Optional[float]:
    if isinstance(value, (list, tuple)):
        if not value:
            return None
        value = value[0]
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _display_dimensions(feature: Any):
    current = val(feature, "GetFirstDisplayDimension")
    seen = 0
    while current is not None and seen < 50:
        seen += 1
        yield current
        nxt = val(feature, "GetNextDisplayDimension")
        if callable(nxt):
            try:
                nxt = nxt(current)
            except Exception:  # noqa: BLE001
                nxt = None
        if nxt is current:
            break
        current = nxt


def _read_one(display: Any) -> Optional[Dict[str, float]]:
    dimension = val(display, "GetDimension2")
    if callable(dimension):
        try:
            dimension = dimension(0)
        except Exception:  # noqa: BLE001
            return None
    if dimension is None:
        return None
    tol_type = _number(val(dimension, "GetToleranceType"))
    values = val(dimension, "GetToleranceValues")
    system = val(dimension, "GetSystemValue3")
    if callable(system):
        try:
            system = system(1, None)
        except Exception:  # noqa: BLE001
            system = None
    nominal = _number(system)
    if not isinstance(values, (list, tuple)) or len(values) < 2 or nominal is None:
        return None
    upper = _number(values[0])
    lower = _number(values[1])
    if upper is None or lower is None or tol_type is None:
        return None
    return {
        "nominal_mm": round(nominal * 1000.0, 6),
        "upper_mm": round(upper * 1000.0, 6),
        "lower_mm": round(lower * 1000.0, 6),
        "tolerance_type": int(tol_type),
    }


def read_displayed_tolerance(doc: Any, nominal_mm: Optional[float] = None,
                             upper_mm: Optional[float] = None,
                             lower_mm: Optional[float] = None) -> Dict[str, Any]:
    """读零件上已显示的双向线性公差。给定期望值时，三者都必须对上。"""
    out = _result("sw_dimension_tolerance", "IDimension.GetToleranceValues")
    found: list = []
    for feature in iter_features(doc):
        for display in _display_dimensions(feature):
            row = _read_one(display)
            if row is not None and row["tolerance_type"] == SW_TOL_BILATERAL:
                found.append(row)
    chosen = None
    if nominal_mm is None:
        chosen = found[0] if found else None
    else:
        for row in found:
            if abs(row["nominal_mm"] - float(nominal_mm)) <= 0.0001:
                chosen = row
                break
    if chosen is None:
        out["detail"]["error"] = "没有读到双向线性公差"
        out["detail"]["found"] = len(found)
        return out
    out["detail"].update(chosen)
    checks = {
        "bilateral": chosen["tolerance_type"] == SW_TOL_BILATERAL,
        "nominal_read": chosen["nominal_mm"] > 0,
        "deviations_read": True,
    }
    if nominal_mm is not None:
        checks["nominal_matches"] = abs(chosen["nominal_mm"] - float(nominal_mm)) <= 0.0001
    if upper_mm is not None:
        checks["upper_matches"] = abs(chosen["upper_mm"] - float(upper_mm)) <= 0.0001
    if lower_mm is not None:
        checks["lower_matches"] = abs(chosen["lower_mm"] - float(lower_mm)) <= 0.0001
    out["checks"] = checks
    out["ok"] = all(checks.values())
    out["status"] = "verified" if out["ok"] else "unverified"
    return out
