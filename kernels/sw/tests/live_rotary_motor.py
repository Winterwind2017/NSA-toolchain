"""新建运动算例里的旋转马达。角速度从转子朝向读回，单位 rad/s。"""

from __future__ import annotations

import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pythoncom  # noqa: E402
import win32com.client  # noqa: E402

from swkit.core.com import dispatch, pyw, val  # noqa: E402
from swkit.verified._common import com_doc  # noqa: E402
from swkit.verified.asm_state import DEFAULT_TEMPLATE  # noqa: E402
from swkit.verified.features import extrude, new_part  # noqa: E402
from swkit.verified.motion_motor import create_rotary_motor  # noqa: E402
from swkit.verified.sketch_ops import circle, create_sketch  # noqa: E402

SPEED = 2.0


def say(text: str) -> None:
    print(text, flush=True)


def save_part(doc, path: str) -> None:
    _sw, md = com_doc()
    say("save %s %s" % (os.path.basename(path), md.Extension.SaveAs(path, 0, 1, None, 0, 0)))
    dispatch("SldWorks.Application").CloseDoc(str(val(doc, "GetTitle")))


def make_cylinder(path: str, radius: float, height: float) -> None:
    doc = pyw().Dispatch(new_part())
    create_sketch(doc)
    circle(doc, 0, 0, radius)
    say("extrude %s %s" % (os.path.basename(path), extrude(doc, height).get("ok")))
    save_part(doc, path)


def main() -> int:
    say("start")
    solid = dispatch("SldWorks.Application")
    solid.Visible = True
    if os.environ.get("NSA_CLOSE_TEST_DOCS") == "1":
        solid.CloseAllDocuments(True)
    folder = tempfile.mkdtemp(prefix="nsa-motor-")
    stand_path = os.path.join(folder, "stand.sldprt")
    rotor_path = os.path.join(folder, "rotor.sldprt")
    make_cylinder(stand_path, 10, 40)
    make_cylinder(rotor_path, 18, 12)
    solid.NewDocument(DEFAULT_TEMPLATE, 0, 0.0, 0.0)
    asm = pyw().Dispatch(solid.ActiveDoc)
    title = str(val(asm, "GetTitle"))
    errors = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    warnings = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    for path, z in ((stand_path, 0.0), (rotor_path, 0.04)):
        solid.OpenDoc6(path, 1, 1, "", errors, warnings)
        solid.ActivateDoc3(title, False, 0, errors)
        asm = pyw().Dispatch(solid.ActiveDoc)
        say("insert %s" % os.path.basename(path))
        asm.AddComponent4(path, "", 0, 0, z)
    result = create_rotary_motor(asm, SPEED, 4.0)
    say("ok %s" % result.get("ok"))
    say("checks %s" % result.get("checks"))
    say("detail %s" % result.get("detail"))
    solid.CloseAllDocuments(True)
    return 0 if result.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
