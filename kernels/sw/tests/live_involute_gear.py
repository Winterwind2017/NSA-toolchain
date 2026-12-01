"""m=2、z=24、齿宽 10、轴孔 10 的渐开线齿轮。齿顶圆和孔径必须读回。"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from swkit.core.com import dispatch, pyw  # noqa: E402
from swkit.verified.features import new_part  # noqa: E402
from swkit.verified.shapes import involute_gear  # noqa: E402


def main() -> int:
    app = dispatch("SldWorks.Application")
    app.Visible = True
    if os.environ.get("NSA_CLOSE_TEST_DOCS") == "1":
        app.CloseAllDocuments(True)
    doc = pyw().Dispatch(new_part())
    made = involute_gear(doc, 2.0, 24, 10.0, 10.0)
    print(made.get("ok"))
    print(made.get("checks"))
    detail = dict(made.get("detail") or {})
    detail.pop("blank", None)
    print(detail)
    return 0 if made.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
