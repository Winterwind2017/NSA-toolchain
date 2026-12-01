"""40 mm 直线，双向公差 +0.02/-0.01，只读回来必须一致。"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from swkit.core.com import dispatch, pyw, val  # noqa: E402
from swkit.verified._common import iter_features  # noqa: E402
from swkit.verified.dimension_tol import read_displayed_tolerance  # noqa: E402
from swkit.verified.features import new_part  # noqa: E402
from swkit.verified.sketch_ops import create_sketch, exit_sketch, line  # noqa: E402


def _show_bilateral(doc) -> None:
    create_sketch(doc)
    line(doc, 0, 0, 40, 0)
    exit_sketch(doc)
    sketch = None
    for feature in iter_features(doc):
        if str(val(feature, "GetTypeName2")) == "ProfileFeature":
            sketch = feature
    specific = val(sketch, "GetSpecificFeature2")
    segment = list(val(specific, "GetSketchSegments") or [])[0]
    segment.Select2(False, 0)
    display = doc.AddDimension2(0.0, 0.01, 0.0)
    dimension = val(display, "GetDimension2")
    if callable(dimension):
        dimension = dimension(0)
    dimension.SetToleranceType(2)
    dimension.SetToleranceValues(0.00002, -0.00001)


def main() -> int:
    app = dispatch("SldWorks.Application")
    app.Visible = True
    if os.environ.get("NSA_CLOSE_TEST_DOCS") == "1":
        app.CloseAllDocuments(True)
    doc = pyw().Dispatch(new_part())
    _show_bilateral(doc)
    read = read_displayed_tolerance(doc, 40.0, 0.02, -0.01)
    print(read.get("ok"))
    print(read.get("checks"))
    print(read.get("detail"))
    return 0 if read.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
