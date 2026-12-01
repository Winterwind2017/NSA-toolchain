"""真机验证形位公差框的公共基准、投影公差带高度（PTZ）与框下毫米文字，及保存重开读回。"""

from __future__ import annotations

import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pythoncom  # noqa: E402
import win32com.client  # noqa: E402

from swkit.core.com import dispatch, none_dispatch, pyw, val  # noqa: E402
from swkit.verified._common import com_doc  # noqa: E402
from swkit.verified.drawing import first_model_view, new_drawing  # noqa: E402
from swkit.verified.features import extrude, new_part  # noqa: E402
from swkit.verified.gtol_frame import normalize_frame, set_projected_zone  # noqa: E402
from swkit.verified.sketch_ops import create_sketch, rectangle  # noqa: E402


def _find_gtol():
    _sw, md = com_doc()
    drw = md.QueryInterface(_sw.IDrawingDoc)
    view = drw.GetFirstView
    if callable(view):
        view = view()
    while view is not None:
        v = view.QueryInterface(_sw.IView)
        ann = v.GetFirstAnnotation3
        if callable(ann):
            ann = ann()
        while ann is not None:
            a = ann.QueryInterface(_sw.IAnnotation)
            if int(a.GetType()) == 5:  # swGTol == 5
                spec = a.GetSpecificAnnotation()
                if spec is not None:
                    return spec.QueryInterface(_sw.IGtol)
            nxt = a.GetNext3
            if callable(nxt):
                nxt = nxt()
            if nxt is ann:
                break
            ann = nxt
        nxt_v = v.GetNextView
        if callable(nxt_v):
            nxt_v = nxt_v()
        if nxt_v is view:
            break
        view = nxt_v
    return None


def main() -> int:
    app = dispatch("SldWorks.Application")
    app.Visible = True
    if os.environ.get("NSA_CLOSE_TEST_DOCS") == "1":
        app.CloseAllDocuments(True)
    folder = tempfile.mkdtemp(prefix="nsa-gtol-")
    doc = pyw().Dispatch(new_part())
    create_sketch(doc)
    rectangle(doc, 0, 0, 40, 20)
    extrude(doc, 10)
    part = os.path.join(folder, "nsa-gtol-part.sldprt")
    doc.SaveAs3(part, 0, 1)

    drawing = new_drawing(part)
    print("drawing", drawing.get("ok"), drawing.get("detail"))
    draw = pyw().Dispatch(app.ActiveDoc)
    from swkit.verified import drawing as drawing_mod
    view = first_model_view(draw)
    edges = drawing_mod._view_edges(view) if view is not None else []
    print("edges", len(edges))
    _sw, md = com_doc()
    target = None
    for edge in edges[:6]:
        try:
            edge.Select4(False, none_dispatch())
            target = md.InsertGtol()
        except Exception as exc:  # noqa: BLE001
            print("insert", type(exc).__name__, exc)
            continue
        if target is not None:
            break
    if target is None:
        print("gtol not created")
        app.CloseAllDocuments(True)
        return 1

    made = set_projected_zone(target, "A-B", 12)
    print("zone", made.get("ok"), made.get("checks"), made.get("detail"))

    # 保存工程图、关闭并重开，验证 PTZ 高度与框下文字持久化
    drw_path = os.path.join(folder, "nsa-gtol.slddrw")
    _sw, md = com_doc()
    md.Extension.SaveAs(drw_path, 0, 1, None, 0, 0)
    app.CloseAllDocuments(True)

    errors = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    warnings = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    app.OpenDoc6(drw_path, 3, 1, "", errors, warnings)
    reopened = pyw().Dispatch(app.ActiveDoc)
    _ = reopened
    gtol2 = _find_gtol()
    reopen_checks = {"gtol_found": gtol2 is not None}
    if gtol2 is not None:
        vals = normalize_frame(gtol2.GetFrameValues(1))
        ptz = gtol2.GetPTZHeight2(1, 1)
        below_cnt = int(gtol2.GetBelowFrameTextLineCount())
        below_txt = str(gtol2.GetBelowFrameTextAt(1) or "") if below_cnt >= 1 else ""
        reopen_checks.update({
            "common_datum": "A-B" in "".join(vals),
            "ptz_height_mm": bool(ptz[0]) and str(ptz[1]).strip() == "12",
            "below_frame_count": below_cnt >= 1,
            "below_frame_text": below_txt.strip() == "12 mm",
        })
        print("reopen", reopen_checks, "vals=", vals, "ptz=", ptz, "below=", below_cnt, repr(below_txt))
    app.CloseAllDocuments(True)
    return 0 if made.get("ok") and all(reopen_checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
