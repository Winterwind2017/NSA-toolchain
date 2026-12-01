"""模型尺寸进入工程图：只插入已有尺寸，重叠或尺寸链不对则不通过。"""

from __future__ import annotations

import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from swkit.core.com import dispatch, none_dispatch, pyw, val  # noqa: E402
from swkit.verified._common import com_doc  # noqa: E402
from swkit.verified.drawing import new_drawing  # noqa: E402
from swkit.verified.features import extrude, new_part  # noqa: E402
from swkit.verified.model_dims import insert_model_dimensions  # noqa: E402
from swkit.verified.sketch_ops import app, create_sketch, exit_sketch  # noqa: E402


def say(text: str) -> None:
    print(text, flush=True)


def main() -> int:
    say("start")
    doc = pyw().Dispatch(new_part())
    create_sketch(doc)
    for start, end in (((0, 0), (30, 0)), ((30, 0), (80, 0)), ((80, 0), (80, 40)),
                       ((80, 40), (30, 40)), ((30, 40), (0, 40)), ((0, 40), (0, 0))):
        app().sketch_line(start, end)
    sketch = val(doc.SketchManager, "ActiveSketch")
    wanted = {30.0: 1, 50.0: 1, 40.0: 1}
    doc.ClearSelection2(True)
    for seg in list(val(sketch, "GetSketchSegments") or []):
        length = float(val(seg, "GetLength") or 0.0) * 1000.0
        key = min(wanted, key=lambda item: abs(item - length))
        if abs(key - length) < 0.2 and wanted[key] > 0:
            seg.Select2(True, 0)
            wanted[key] -= 1
    datum = none_dispatch()
    say("define %s" % doc.SketchManager.FullyDefineSketch(
        2, True, 2 | 4 | 512, True, 3, datum, 3, datum, -1, -1))
    say("exit %s" % exit_sketch(doc).get("ok"))
    say("extrude %s" % extrude(doc, 10).get("ok"))
    folder = tempfile.mkdtemp(prefix="nsa-dim-")
    path = os.path.join(folder, "plate.sldprt")
    _sw, md = com_doc()
    md.Extension.SaveAs(path, 0, 1, None, 0, 0)
    say("drawing %s" % new_drawing(path).get("ok"))
    drawing = pyw().Dispatch(dispatch("SldWorks.Application").ActiveDoc)
    result = insert_model_dimensions(drawing)
    say("ok %s" % result.get("ok"))
    say("checks %s" % result.get("checks"))
    say("drawing %s" % result.get("detail", {}).get("drawing"))
    say("edges %s" % result.get("detail", {}).get("edges_mm"))
    say("model %s" % result.get("detail", {}).get("model_values_mm"))
    say("error %s" % result.get("detail", {}).get("error"))
    dispatch("SldWorks.Application").CloseAllDocuments(True)
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
