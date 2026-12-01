"""100×80×10 的板，四孔中心必须读回，基准只是候选。"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from swkit.core.com import dispatch, none_dispatch, pyw, val  # noqa: E402
from swkit.verified._common import iter_features  # noqa: E402
from swkit.verified.cuts import cut_extrude  # noqa: E402
from swkit.verified.drilling_panel import read_drilling_panel  # noqa: E402
from swkit.verified.features import extrude, new_part  # noqa: E402
from swkit.verified.sketch_ops import circle, create_sketch, rectangle  # noqa: E402

CENTERS = ((20.0, 20.0), (80.0, 20.0), (20.0, 60.0), (80.0, 60.0))


def _hole(doc, x_mm: float, y_mm: float) -> None:
    doc.ClearSelection2(True)
    picked = doc.Extension.SelectByID2(
        "", "FACE", 0.05, 0.04, 0.01, False, 0, none_dispatch(), 0)
    if not picked:
        raise RuntimeError("顶面没有选中")
    doc.SketchManager.InsertSketch(True)
    drawn = circle(doc, x_mm, y_mm, 4.0)
    doc.SketchManager.InsertSketch(True)
    if not drawn.get("ok"):
        raise RuntimeError("孔圆没画上")
    names = [str(val(feature, "Name")) for feature in iter_features(doc)]
    doc.ClearSelection2(True)
    doc.Extension.SelectByID2(names[-1], "SKETCH", 0, 0, 0, False, 0, none_dispatch(), 0)
    cut = cut_extrude(doc, 10.0)
    if not cut.get("ok"):
        raise RuntimeError("孔没有切除: %s" % cut.get("detail"))


def main() -> int:
    app = dispatch("SldWorks.Application")
    app.Visible = True
    if os.environ.get("NSA_CLOSE_TEST_DOCS") == "1":
        app.CloseAllDocuments(True)
    doc = pyw().Dispatch(new_part())
    create_sketch(doc)
    rectangle(doc, 0, 0, 100, 80)
    extrude(doc, 10)
    for center in CENTERS:
        _hole(doc, center[0], center[1])
    read = read_drilling_panel(doc, CENTERS)
    print(read.get("ok"))
    print(read.get("checks"))
    print(read.get("detail"))
    return 0 if read.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
