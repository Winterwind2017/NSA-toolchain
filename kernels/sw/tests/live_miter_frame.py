"""200×120 的矩形框，四根构件端部 45°，清单读出数量、长度和角度。"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from swkit.core.com import dispatch, pyw  # noqa: E402
from swkit.verified.features import new_part  # noqa: E402
from swkit.verified.sketch_ops import create_sketch, exit_sketch, line  # noqa: E402
from swkit.verified.weldment import insert_weldment, mitered_frame, structural_member  # noqa: E402
from swkit.weldment_library import default_profile  # noqa: E402


def main() -> int:
    found = default_profile()
    if not found:
        print("no profile")
        return 2
    app = dispatch("SldWorks.Application")
    app.Visible = True
    if os.environ.get("NSA_CLOSE_TEST_DOCS") == "1":
        app.CloseAllDocuments(True)
    doc = pyw().Dispatch(new_part())
    insert_weldment(doc)
    create_sketch(doc)
    line(doc, 0, 0, 200, 0)
    line(doc, 200, 0, 200, 120)
    line(doc, 200, 120, 0, 120)
    line(doc, 0, 120, 0, 0)
    exit_sketch(doc)
    member = structural_member(doc, found["path"], "")
    made = mitered_frame(doc)
    print("member", member.get("ok"), member.get("detail", {}).get("volume_mm3"))
    print(made.get("ok"))
    print(made.get("checks"))
    print(made.get("detail"))
    rows = made.get("detail", {}).get("items") or []
    lengths = sorted(row["length_mm"] for row in rows)
    good = made.get("ok") and lengths == [140.0, 220.0]
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())
