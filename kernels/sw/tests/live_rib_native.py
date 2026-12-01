"""直角支架上的原生筋：体积等于手算，保存重开后特征还在。"""

from __future__ import annotations

import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pythoncom  # noqa: E402
import win32com.client  # noqa: E402

from swkit.core.com import dispatch, pyw  # noqa: E402
from swkit.verified._common import com_doc  # noqa: E402
from swkit.verified.features import _volume_mm3, new_part  # noqa: E402
from swkit.verified.rib import (  # noqa: E402
    BRACKET_MM3, feature_rows, insert_rib, judge_native_rib, rib_expected_mm3,
)


def say(text: str) -> None:
    print(text, flush=True)


def main() -> int:
    say("start")
    solid = dispatch("SldWorks.Application")
    solid.Visible = True
    doc = pyw().Dispatch(new_part())
    made = insert_rib(doc, 6.0, True)
    say("ok %s" % made.get("ok"))
    say("checks %s" % made.get("checks"))
    say("detail %s" % made.get("detail"))
    if not made.get("ok"):
        solid.CloseAllDocuments(True)
        return 2
    folder = tempfile.mkdtemp(prefix="nsa-rib-")
    path = os.path.join(folder, "rib.sldprt")
    _sw, md = com_doc()
    say("save %s" % md.Extension.SaveAs(path, 0, 1, None, 0, 0))
    solid.CloseAllDocuments(True)
    errors = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    warnings = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    solid.OpenDoc6(path, 1, 1, "", errors, warnings)
    reopened = pyw().Dispatch(solid.ActiveDoc)
    kinds = [kind for _name, kind in feature_rows(reopened)]
    volume = _volume_mm3(reopened)
    checks = judge_native_rib(
        ["Rib"], BRACKET_MM3, rib_expected_mm3(6.0), 6.0, kinds, volume)
    say("reopen %s volume %s" % (checks, round(volume or -1, 3)))
    solid.CloseAllDocuments(True)
    return 0 if checks["persisted"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
