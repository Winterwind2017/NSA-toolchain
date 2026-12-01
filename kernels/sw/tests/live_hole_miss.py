"""80×50×12 的板，圆孔朝空气切一次。体积不变，并且没有第二次切除。"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from swkit.core.com import dispatch, pyw  # noqa: E402
from swkit.verified.cuts import missed_circle_cut  # noqa: E402
from swkit.verified.features import extrude, new_part  # noqa: E402
from swkit.verified.sketch_ops import create_sketch, rectangle  # noqa: E402


def main() -> int:
    app = dispatch("SldWorks.Application")
    app.Visible = True
    if os.environ.get("NSA_CLOSE_TEST_DOCS") == "1":
        app.CloseAllDocuments(True)
    doc = pyw().Dispatch(new_part())
    create_sketch(doc)
    rectangle(doc, 0, 0, 80, 50)
    extrude(doc, 12)
    made = missed_circle_cut(doc, 40, 25, 12, 5, 12)
    print(made.get("ok"))
    print(made.get("checks"))
    print(made.get("detail"))
    return 0 if made.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
