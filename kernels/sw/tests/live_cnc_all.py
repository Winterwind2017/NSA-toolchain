"""第 13 项其余四小项的真机验收：按方向选边、口袋和长圆槽、单边可变半径、保持线圆角。"""

from __future__ import annotations

import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pythoncom  # noqa: E402
import win32com.client  # noqa: E402

from swkit.core.com import dispatch, none_dispatch, pyw, val  # noqa: E402
from swkit.verified._common import com_doc  # noqa: E402
from swkit.verified.cnc import (  # noqa: E402
    hold_line_fillet, pocket_and_slot, semantic_edge_fillet, variable_fillet,
)
from swkit.verified.features import _volume_mm3, new_part  # noqa: E402


def say(msg: str) -> None:
    print(msg, flush=True)


def save_and_reopen(solid, prefix: str):
    folder = tempfile.mkdtemp(prefix=prefix)
    path = os.path.join(folder, "part.sldprt")
    _sw, md = com_doc()
    md.Extension.SaveAs(path, 0, 1, None, 0, 0)
    solid.CloseAllDocuments(True)
    errors = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    warnings = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    solid.OpenDoc6(path, 1, 1, "", errors, warnings)
    return pyw().Dispatch(solid.ActiveDoc)


def main() -> int:
    solid = dispatch("SldWorks.Application")
    solid.Visible = True
    all_ok = True
    try:
        # 1. 按语义选边
        doc = pyw().Dispatch(new_part())
        r1 = semantic_edge_fillet(doc, axis="z", radius_mm=4.0)
        say("semantic ok=%s checks=%s" % (r1["ok"], r1["checks"]))
        say("semantic detail=%s" % r1["detail"])
        all_ok = all_ok and bool(r1["ok"])

        # 2. 减重口袋和长圆槽
        doc = pyw().Dispatch(new_part())
        r2 = pocket_and_slot(doc, pocket_depth_mm=8.0, slot_width_mm=12.0, slot_span_mm=20.0)
        say("pocket_slot ok=%s checks=%s" % (r2["ok"], r2["checks"]))
        say("pocket_slot detail=%s" % r2["detail"])
        all_ok = all_ok and bool(r2["ok"])

        # 3. 单边可变半径 + 保存重开复核
        doc = pyw().Dispatch(new_part())
        r3 = variable_fillet(doc, start_mm=2.0, end_mm=5.0)
        say("variable ok=%s checks=%s" % (r3["ok"], r3["checks"]))
        say("variable detail=%s" % r3["detail"])
        var_reopen_ok = False
        if r3["ok"]:
            reopened = save_and_reopen(solid, "nsa-var-")
            v_re = _volume_mm3(reopened)
            feat = val(reopened, "FirstFeature")
            ends_re = []
            while feat is not None:
                if str(val(feat, "GetTypeName2") or "") == "VarFillet":
                    defn = val(feat, "GetDefinition")
                    if defn is not None and defn.AccessSelections(reopened, none_dispatch()):
                        fe = defn.GetFilletEdgeAtIndex(0)
                        for vtx in (val(fe, "GetStartVertex"), val(fe, "GetEndVertex")):
                            ends_re.append(round(float(defn.GetRadius(vtx)) * 1000.0, 3))
                        defn.ReleaseSelectionAccess()
                feat = val(feat, "GetNextFeature")
            var_reopen_ok = (
                sorted(ends_re) == [2.0, 5.0]
                and v_re is not None and abs(v_re - r3["detail"]["volume_after_mm3"]) < 0.5
            )
            say("variable reopen ok=%s ends=%s vol=%.3f" % (var_reopen_ok, ends_re, v_re or -1))
        all_ok = all_ok and bool(r3["ok"]) and var_reopen_ok

        # 4. 保持线圆角 + 保存重开复核
        doc = pyw().Dispatch(new_part())
        r4 = hold_line_fillet(doc, offset_mm=6.0)
        say("hold_line ok=%s checks=%s" % (r4["ok"], r4["checks"]))
        say("hold_line detail=%s" % r4["detail"])
        hl_reopen_ok = False
        if r4["ok"]:
            reopened = save_and_reopen(solid, "nsa-hl-")
            v_re = _volume_mm3(reopened)
            feat = val(reopened, "FirstFeature")
            hlc_re = 0
            while feat is not None:
                if "fillet" in str(val(feat, "GetTypeName2") or "").lower():
                    defn = val(feat, "GetDefinition")
                    if defn is not None:
                        hlc_re = int(val(defn, "GetHoldLineCount") or 0)
                feat = val(feat, "GetNextFeature")
            hl_reopen_ok = (
                hlc_re == 1
                and v_re is not None and abs(v_re - r4["detail"]["volume_after_mm3"]) < 0.5
            )
            say("hold_line reopen ok=%s hlc=%s vol=%.3f" % (hl_reopen_ok, hlc_re, v_re or -1))
        all_ok = all_ok and bool(r4["ok"]) and hl_reopen_ok
        say("ALL_OK=%s" % all_ok)
        return 0 if all_ok else 2
    finally:
        solid.CloseAllDocuments(True)


if __name__ == "__main__":
    raise SystemExit(main())
