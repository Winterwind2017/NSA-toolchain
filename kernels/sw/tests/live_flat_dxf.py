"""折弯钣金的平展草图导出 DXF，重开后板厚、半径、K 因子不变。"""

from __future__ import annotations

import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pythoncom  # noqa: E402
import win32com.client  # noqa: E402

from swkit.core.com import dispatch, pyw  # noqa: E402
from swkit.verified._common import com_doc  # noqa: E402
from swkit.verified.features import new_part  # noqa: E402
from swkit.verified.sheet_metal import (
    base_flange, flat_pattern_dxf, read_sheet_parameters,
)  # noqa: E402
from swkit.verified.sketch_ops import app, create_sketch, exit_sketch, rectangle  # noqa: E402


def say(text: str) -> None:
    print(text, flush=True)


def build() :
    doc = pyw().Dispatch(new_part())
    create_sketch(doc)
    rectangle(doc, 0, 0, 100, 60)
    exit_sketch(doc)
    if not base_flange(doc, 2, 2, 30).get("ok"):
        return None
    from swkit.verified._common import bodies, faces_of, wrap
    from swkit.core.com import val
    face = None
    height = -1e9
    for body in bodies(doc, 0):
        for item in faces_of(body):
            normal = list(val(wrap(item), "Normal") or [])
            box = list(val(wrap(item), "GetBox") or [])
            if len(normal) < 3 or len(box) < 6 or abs(float(normal[2])) < 0.9:
                continue
            z = (float(box[2]) + float(box[5])) / 2.0
            if z > height:
                height = z
                face = item
    if face is None or not face.Select2(False, 0):
        return None
    doc.SketchManager.InsertSketch(True)
    app().sketch_line((0, 30), (100, 30))
    exit_sketch(doc)
    doc.InsertSheetMetal3dBend(90.0, 0.002, False, 1)
    return doc


def main() -> int:
    say("start")
    solid = dispatch("SldWorks.Application")
    solid.Visible = True
    if os.environ.get("NSA_CLOSE_TEST_DOCS") == "1":
        solid.CloseAllDocuments(True)
    doc = build()
    if doc is None:
        say("build failed")
        return 1
    before = read_sheet_parameters(doc)
    folder = tempfile.mkdtemp(prefix="nsa-flat-")
    part = os.path.join(folder, "bent.sldprt")
    _sw, md = com_doc()
    md.Extension.SaveAs(part, 0, 1, None, 0, 0)
    path = os.path.join(folder, "flat.dxf")
    result = flat_pattern_dxf(doc, path)
    say("ok %s" % result.get("ok"))
    say("checks %s" % result.get("checks"))
    say("detail %s" % result.get("detail"))
    title = doc.GetTitle
    solid.CloseDoc(str(title() if callable(title) else title))
    errors = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    warnings = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    solid.OpenDoc6(part, 1, 1, "", errors, warnings)
    reopened = pyw().Dispatch(solid.ActiveDoc)
    after = read_sheet_parameters(reopened)
    say("params %s -> %s" % (before, after))
    solid.CloseAllDocuments(True)
    same = before == after and bool(before)
    return 0 if result.get("ok") and same else 1


if __name__ == "__main__":
    raise SystemExit(main())
