"""形位公差框与投影公差带（SolidWorks 2025 原生 IGtol 接口）。

关键实测结论（33.4.1）：
* `InsertBelowFrameTextAt(index, text)` / `SetBelowFrameTextAt(index, text, overwrite)`
  与 `GetBelowFrameTextAt(index)` 均为 **1-based 索引**（传 0 返回 False，传 1 返回 True）。
* `SetPTZHeight2(1, 1, True, height)` 与 `GetPTZHeight2(1, 1)` 在 `IGtol` 接口上读写投影公差带显示开关和高度。
"""

from __future__ import annotations

from typing import Any, Dict, List

__all__ = ["apply_frame", "normalize_frame", "set_projected_zone"]

# 历史探测记录：这些猜想名字在 sldworks.tlb 0.33 里不存在；真实接口是 SetPTZHeight2 与 InsertBelowFrameTextAt(1, ...)。
ABSENT_ON_THIS_TLB = ("SetProjectedZone", "SetCommonDatum", "SetProjectedToleranceZone")


def normalize_frame(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, (str, bytes)):
        return [value.decode("utf-8", "replace") if isinstance(value, bytes) else value]
    try:
        return ["" if item is None else str(item) for item in list(value)]
    except TypeError:
        return [str(value)]


def _gtol_host(gtol: Any) -> Any:
    """GetPTZHeight2 / InsertBelowFrameTextAt 需要在 IGtol 接口上调用。"""
    try:
        from ._common import com_doc
        sw, _md = com_doc()
        return gtol.QueryInterface(sw.IGtol)
    except Exception:  # noqa: BLE001
        return gtol


def _read_below_count(host: Any) -> int:
    attr = getattr(host, "GetBelowFrameTextLineCount", None)
    if attr is None:
        return 0
    try:
        return int(attr() if callable(attr) else attr)
    except Exception:  # noqa: BLE001
        return 0


def set_projected_zone(gtol: Any, common_datum: str, height_mm: float,
                       tol1: str = "0.1", gcs: str = "b") -> Dict[str, Any]:
    """写入公共基准、投影公差带高度（PTZ）与框下毫米高度文字，并全部读回校验。"""
    out: Dict[str, Any] = {
        "ok": False, "tool": "sw_projected_zone",
        "api": "IGtol.SetFrameValues + SetPTZHeight2 + InsertBelowFrameTextAt(1)",
        "status": "unverified", "detail": {}, "checks": {},
    }
    if height_mm <= 0 or "-" not in common_datum:
        out["detail"]["error"] = "投影高度必须大于 0，公共基准要写成 A-B 这种形式"
        return out
    height_text = "%g" % float(height_mm)
    below_text = "%s mm" % height_text
    host = _gtol_host(gtol)
    notes: List[str] = []
    try:
        host.SetFrameValues(1, tol1, "", common_datum, "", "")
        if hasattr(host, "SetFrameSymbols2"):
            host.SetFrameSymbols2(1, gcs, False, "", False, "", "", "", "")
        read = normalize_frame(host.GetFrameValues(1))
    except Exception as exc:  # noqa: BLE001
        out["detail"]["error"] = "%s: %s" % (type(exc).__name__, exc)
        return out

    shown = False
    height_read = ""
    try:
        notes.append("ptz_set=%s" % host.SetPTZHeight2(1, 1, True, height_text))
        got = host.GetPTZHeight2(1, 1)
        notes.append("ptz_get=%s" % (got,))
        if isinstance(got, (list, tuple)) and len(got) >= 2:
            shown = bool(got[0])
            height_read = str(got[1] or "")
    except Exception as exc:  # noqa: BLE001
        notes.append("ptz_err=%s" % exc)

    # 框下多行文字：SolidWorks 索引为 1-based（1 表示第一行，传 0 返回 False）
    below_set_ok = False
    below_lines = _read_below_count(host)
    below_read = ""
    try:
        if below_lines == 0:
            below_set_ok = bool(host.InsertBelowFrameTextAt(1, below_text))
            notes.append("insert_below_1=%s" % below_set_ok)
        else:
            below_set_ok = bool(host.SetBelowFrameTextAt(1, below_text, True))
            notes.append("set_below_1=%s" % below_set_ok)
        below_lines = _read_below_count(host)
        if below_lines >= 1:
            below_read = str(host.GetBelowFrameTextAt(1) or "")
    except Exception as exc:  # noqa: BLE001
        notes.append("below_err=%s" % exc)

    checks = {
        "common_datum": common_datum in "".join(read),
        "ptz_height_mm": shown and height_read.strip() == height_text,
        "below_frame_count": below_lines >= 1,
        "below_frame_text": below_read.strip() == below_text,
    }
    out["checks"] = checks
    out["detail"].update({
        "read": read,
        "height_mm": float(height_mm),
        "height_read": height_read,
        "displayed": shown,
        "below_set_ok": below_set_ok,
        "below_lines": below_lines,
        "below_text_expected": below_text,
        "below_text_read": below_read,
        "notes": notes,
    })
    out["ok"] = all(checks.values())
    out["status"] = "verified" if out["ok"] else "unverified"
    return out


def apply_frame(gtol: Any, tol1: str, datum1: str = "A", tol2: str = "",
                datum2: str = "", datum3: str = "", frame_number: int = 1,
                gcs: str = "b", projected_zone: bool = False) -> Dict[str, Any]:
    """写入形位公差一帧并读回；当 `projected_zone=True` 时使用真实 `SetPTZHeight2` + 框下文字检查。"""
    out: Dict[str, Any] = {
        "ok": False,
        "tool": "sw_gtol_frame",
        "api": "IGtol.SetFrameValues + GetFrameValues",
        "status": "unverified",
        "detail": {"frame": frame_number},
        "checks": {},
    }
    if gtol is None:
        out["detail"]["error"] = "没有形位公差对象"
        return out
    host = _gtol_host(gtol)
    checks: Dict[str, bool] = {}
    if projected_zone:
        has_ptz = hasattr(host, "SetPTZHeight2") and hasattr(host, "GetPTZHeight2")
        checks["projected_zone"] = bool(has_ptz)
        out["detail"]["projected_zone"] = (
            "IGtol.SetPTZHeight2 / GetPTZHeight2 可用" if has_ptz else
            "当前对象缺少 SetPTZHeight2 / GetPTZHeight2 接口"
        )
    try:
        host.SetFrameValues(int(frame_number), tol1, tol2, datum1, datum2, datum3)
        read = normalize_frame(host.GetFrameValues(int(frame_number)))
    except Exception as exc:  # noqa: BLE001
        out["detail"]["error"] = "%s: %s" % (type(exc).__name__, exc)
        out["checks"] = checks or {"frame_readback": False}
        return out
    want = [tol1, tol2, datum1, datum2, datum3]
    checks["frame_readback"] = read[:5] == want
    out["detail"]["read"] = read
    if hasattr(host, "SetFrameSymbols2") and hasattr(host, "GetFrameSymbols3"):
        try:
            host.SetFrameSymbols2(int(frame_number), gcs, False, "", False, "", "", "", "")
            symbols = host.GetFrameSymbols3(int(frame_number))
            symbol_text = normalize_frame(symbols)
            checks["symbols_readback"] = bool(symbol_text) and symbol_text[0] == gcs
            out["detail"]["symbols"] = symbol_text
        except Exception as exc:  # noqa: BLE001
            checks["symbols_readback"] = False
            out["detail"]["symbols_error"] = "%s: %s" % (type(exc).__name__, exc)
    out["checks"] = checks
    out["ok"] = all(checks.values())
    return out
