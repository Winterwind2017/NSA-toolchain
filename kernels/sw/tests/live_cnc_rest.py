"""按方向选边，以及口袋加长圆槽。两件各用一个新零件。"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from swkit.core.com import dispatch, pyw  # noqa: E402
from swkit.verified.cnc import direction_fillet, weight_relief  # noqa: E402
from swkit.verified.features import new_part  # noqa: E402


def run(name, fn) -> bool:
    doc = pyw().Dispatch(new_part())
    result = fn(doc)
    print(name, result.get("ok"), flush=True)
    print(result.get("checks"), flush=True)
    print(result.get("detail"), flush=True)
    return bool(result.get("ok"))


def main() -> int:
    dispatch("SldWorks.Application").Visible = True
    direction = run("direction", direction_fillet)
    relief = run("relief", weight_relief)
    dispatch("SldWorks.Application").CloseAllDocuments(True)
    return 0 if direction and relief else 2


if __name__ == "__main__":
    raise SystemExit(main())
