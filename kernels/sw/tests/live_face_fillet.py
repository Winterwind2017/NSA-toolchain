"""顶面和侧面之间的面圆角。体积下降量等于方块减去四分之一圆。"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from swkit.core.com import dispatch, pyw  # noqa: E402
from swkit.verified.cnc import face_fillet  # noqa: E402
from swkit.verified.features import new_part  # noqa: E402


def main() -> int:
    dispatch("SldWorks.Application").Visible = True
    doc = pyw().Dispatch(new_part())
    result = face_fillet(doc, 4.0)
    print(result.get("ok"), flush=True)
    print(result.get("checks"), flush=True)
    print(result.get("detail"), flush=True)
    dispatch("SldWorks.Application").CloseAllDocuments(True)
    return 0 if result.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
