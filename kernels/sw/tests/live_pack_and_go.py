"""两零件装配改名后重开：配合还在，旧文件不变，零件能单独打开。"""

from __future__ import annotations

import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pythoncom  # noqa: E402
import win32com.client  # noqa: E402

from swkit.core.com import dispatch, pyw, val  # noqa: E402
from swkit.verified._common import com_app  # noqa: E402
from swkit.verified.asm_state import DEFAULT_TEMPLATE  # noqa: E402
from swkit.verified.features import extrude, new_part  # noqa: E402
from swkit.verified.pack_go import pack_and_go  # noqa: E402
from swkit.verified.sketch_ops import app, create_sketch  # noqa: E402


def say(text: str) -> None:
    print(text, flush=True)


def save_active(path: str) -> None:
    from swkit.verified._common import com_doc
    _sw, md = com_doc()
    say("save %s %s" % (os.path.basename(path), md.Extension.SaveAs(path, 0, 1, None, 0, 0)))


def make_block(path: str) -> None:
    doc = pyw().Dispatch(new_part())
    create_sketch(doc)
    app().sketch_rectangle((0, 0), (20, 20), "corner")
    say("block extrude %s" % extrude(doc, 20).get("ok"))
    save_active(path)
    dispatch("SldWorks.Application").CloseDoc(str(val(doc, "GetTitle")))


def main() -> int:
    solid = dispatch("SldWorks.Application")
    solid.Visible = True
    if os.environ.get("NSA_CLOSE_TEST_DOCS") == "1":
        solid.CloseAllDocuments(True)
    # 注意：SolidWorks 2025 的原生 IPackAndGo 会过滤位于 %TEMP% 下的子零件，
    # 因此真机验收使用用户目录下的普通工作目录并在结束时清理。
    import shutil
    import uuid
    folder = os.path.join(os.path.expanduser("~"), ".swkit", "live_pack_" + uuid.uuid4().hex[:8])
    os.makedirs(folder, exist_ok=True)
    try:
        part_a = os.path.join(folder, "block_a.sldprt")
        part_b = os.path.join(folder, "block_b.sldprt")
        asm = os.path.join(folder, "pair.sldasm")
        make_block(part_a)
        make_block(part_b)
        _sw, application = com_app()
        application.NewDocument(DEFAULT_TEMPLATE, 0, 0.0, 0.0)
        doc = pyw().Dispatch(solid.ActiveDoc)
        errors = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
        warnings = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
        title = str(val(doc, "GetTitle"))
        for label, path, z in (("a", part_a, 0.0), ("b", part_b, 0.02)):
            solid.OpenDoc6(path, 1, 1, "", errors, warnings)
            solid.ActivateDoc3(title, False, 0, errors)
            doc = pyw().Dispatch(solid.ActiveDoc)
            say("insert %s %s" % (label, doc.AddComponent4(path, "", 0.0, 0.0, z)))
        picked = []
        for comp in list(doc.GetComponents(False) or []):
            bodies = list(comp.GetBodies2(0) or [])
            if not bodies:
                continue
            for face in list(val(bodies[0], "GetFaces") or []):
                box = list(val(face, "GetBox") or [])
                normal = list(val(face, "Normal") or [])
                if len(box) < 6 or len(normal) < 3 or abs(float(normal[2])) < 0.9:
                    continue
                mid = (float(box[2]) + float(box[5])) / 2.0
                picked.append((abs(mid - 0.02), face))
        picked = [face for _dist, face in sorted(picked, key=lambda item: item[0])[:2]]
        doc.ClearSelection2(True)
        selected = [bool(face.Select2(index > 0, 1)) for index, face in enumerate(picked)]
        say("faces %s" % selected)
        err = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
        # swMateCOINCIDENT 是 0。1 是同心，两个平面配不起来。
        mate = doc.AddMate3(0, 0, False, 0.0, 0.0, 0.0, 1.0, 1.0, 0.0, 0.0, 0.0, False, err)
        say("mate %s err %s" % (mate, err.value))
        for name in ("block_a", "block_b"):
            solid.CloseDoc(name)
        solid.ActivateDoc3(title, False, 0, errors)
        doc = pyw().Dispatch(solid.ActiveDoc)
        doc.ForceRebuild3(False)
        asm_errors = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
        asm_warnings = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
        say("save asm %s" % doc.SaveAs4(asm, 0, 1 | 4, asm_errors, asm_warnings))
        destination = os.path.join(folder, "gone")
        result = pack_and_go(doc, destination, "renamed_")
        say("ok %s engine=%s count=%s statuses=%s" % (
            result.get("ok"),
            result.get("detail", {}).get("engine"),
            result.get("detail", {}).get("pack_and_go_count"),
            result.get("detail", {}).get("pack_and_go_statuses"),
        ))
        say("checks %s" % result.get("checks"))
        say("mates %s -> %s" % (
            result.get("detail", {}).get("mates_before"),
            result.get("detail", {}).get("mates_after")))
        say("paths %s" % result.get("detail", {}).get("component_paths"))
        say("types %s" % result.get("detail", {}).get("part_types"))
        say("error %s" % result.get("detail", {}).get("error"))
        solid.CloseAllDocuments(True)
        native = result.get("detail", {}).get("engine") == "native_pack_and_go"
        return 0 if result.get("ok") and native else 1
    finally:
        solid.CloseAllDocuments(True)
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
