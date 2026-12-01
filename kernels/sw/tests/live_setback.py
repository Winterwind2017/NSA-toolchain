"""角点退刀圆角。三条距离都要读回给定毫米值，体积同时下降。"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from swkit.core.com import dispatch, pyw  # noqa: E402
from swkit.verified.cnc import setback_fillet  # noqa: E402
from swkit.verified.features import new_part  # noqa: E402


def main() -> int:
    dispatch("SldWorks.Application").Visible = True
    doc = pyw().Dispatch(new_part())
    result = setback_fillet(doc, 3.0, 2.0)
    print(result.get("ok"), flush=True)
    print(result.get("checks"), flush=True)
    print(result.get("detail"), flush=True)
    dispatch("SldWorks.Application").CloseAllDocuments(True)
    return 0 if result.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
