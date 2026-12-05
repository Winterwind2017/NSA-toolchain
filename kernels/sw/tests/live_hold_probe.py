"""保持线圆角。先写 HoldLines，计数必须是 1，再看圆角有没有停在那条边上。"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from swkit.core.com import dispatch, none_dispatch, pyw, val  # noqa: E402
from swkit.verified._common import bodies, com_doc, faces_of, wrap  # noqa: E402
from swkit.verified.features import _volume_mm3, extrude, new_part  # noqa: E402
from swkit.verified.sketch_ops import create_sketch, exit_sketch, line, rectangle  # noqa: E402


def say(text: str) -> None:
    print(text, flush=True)


def profiles(doc):
    names = []
    feat = val(doc, "FirstFeature")
    while feat is not None:
        if str(val(feat, "GetTypeName2") or "") == "ProfileFeature":
            names.append(str(val(feat, "Name") or ""))
        feat = val(feat, "GetNextFeature")
    return names


def face_box(face):
    normal = list(val(wrap(face), "Normal") or [])
    box = list(val(wrap(face), "GetBox") or [])
    return normal, box


def main() -> int:
    solid = dispatch("SldWorks.Application")
    solid.Visible = True
    try:
        doc = pyw().Dispatch(new_part())
        create_sketch(doc)
        rectangle(doc, 0, 0, 60, 50)
        say("extrude %s" % extrude(doc, 16).get("ok"))
        before = profiles(doc)
        create_sketch(doc)
        say("line %s" % line(doc, 0, 46, 60, 46).get("ok"))
        exit_sketch(doc)
        fresh = [name for name in profiles(doc) if name not in before]
        top = None
        for body in bodies(doc, 0):
            for face in faces_of(body):
                normal, box = face_box(face)
                if len(normal) >= 3 and float(normal[2]) > 0.9:
                    top = face
        say("select %s %s" % (
            doc.Extension.SelectByID2(fresh[-1], "SKETCH", 0, 0, 0, False, 4, none_dispatch(), 0),
            top.Select2(True, 1)))
        say("project %s" % doc.InsertSplitLineProject(True, True))
        outer = side = hold = None
        for body in bodies(doc, 0):
            for face in faces_of(body):
                normal, box = face_box(face)
                if len(normal) < 3 or len(box) < 6:
                    continue
                y0, y1 = float(box[1]), float(box[4])
                z0, z1 = float(box[2]), float(box[5])
                if float(normal[2]) > 0.9 and abs(z0 - 0.016) < 1e-4 and y0 > 0.04:
                    outer = face
                    say("outer y %s %s" % (round(y0, 4), round(y1, 4)))
                if float(normal[1]) > 0.9 and y0 > 0.04:
                    side = face
            for edge in list(val(wrap(body), "GetEdges") or []):
                pts = []
                good = True
                for vertex in (val(edge, "GetStartVertex"), val(edge, "GetEndVertex")):
                    raw = val(vertex, "GetPoint") if vertex is not None else None
                    if raw is None:
                        good = False
                        break
                    pts.append(tuple(float(item) for item in list(raw)[:3]))
                if good and abs(pts[0][1] - 0.046) < 1e-4 and abs(pts[1][1] - 0.046) < 1e-4:
                    hold = edge
        say("found %s %s %s" % (outer is not None, side is not None, hold is not None))
        if outer is None or side is None or hold is None:
            return 2
        import pythoncom
        import win32com.client
        data = doc.FeatureManager.CreateDefinition(1)
        say("init %s" % data.Initialize(2))
        data.DefaultRadius = 0.004
        say("faces %s %s" % (
            data.SetFaces(1, win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_DISPATCH, [outer])),
            data.SetFaces(2, win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_DISPATCH, [side]))))
        say("face counts %s %s" % (data.GetFaceCount(1), data.GetFaceCount(2)))
        data.HoldLines = (hold,)
        count = data.GetHoldLineCount
        if callable(count):
            count = count()
        say("tuple_count %s" % count)
        if int(count or 0) == 1:
            feature = doc.FeatureManager.CreateFeature(data)
            say("from_data %s" % feature)
            return 0 if feature is not None else 2
        sw, md = com_doc()
        doc.ClearSelection2(True)
        outer.Select2(False, 0)
        outer_ct = md.SelectionManager.GetSelectedObject6(1, -1).QueryInterface(sw.IFace2)
        doc.ClearSelection2(True)
        side.Select2(False, 0)
        side_ct = md.SelectionManager.GetSelectedObject6(1, -1).QueryInterface(sw.IFace2)
        doc.ClearSelection2(True)
        hold.Select2(False, 0)
        hold_ct = md.SelectionManager.GetSelectedObject6(1, -1).QueryInterface(sw.IEdge)
        from comtypes.automation import VARIANT
        ct = md.FeatureManager.CreateDefinition(1).QueryInterface(sw.ISimpleFilletFeatureData2)
        say("ct init %s" % ct.Initialize(2))
        ct.DefaultRadius = 0.004
        try:
            say("ct set %s %s" % (ct.SetFaces(1, VARIANT((outer_ct,))), ct.SetFaces(2, VARIANT((side_ct,)))))
            say("ct counts %s %s" % (ct.GetFaceCount(1), ct.GetFaceCount(2)))
        except Exception as exc:  # noqa: BLE001
            say("ct faces %s" % exc)
            return 2
        try:
            ct.HoldLines = VARIANT((hold_ct,))
            say("ct hold %s" % ct.GetHoldLineCount())
        except Exception as exc:  # noqa: BLE001
            say("ct hold %s" % exc)
        if int(ct.GetHoldLineCount() or 0) == 1:
            feature = md.FeatureManager.CreateFeature(ct)
            say("ct feature %s" % feature)
            return 0 if feature is not None else 2
        try:
            from comtypes import IDispatch, POINTER
            row = (POINTER(IDispatch) * 1)()
            row[0] = hold_ct.QueryInterface(IDispatch)
            say("iset %s" % ct.ISetHoldLines(1, row))
            say("iset count %s" % ct.GetHoldLineCount())
        except Exception as exc:  # noqa: BLE001
            say("iset %s" % exc)
            return 2
        if int(ct.GetHoldLineCount() or 0) != 1:
            return 2
        feature = md.FeatureManager.CreateFeature(ct)
        say("iset feature %s volume %s" % (feature, round(_volume_mm3(doc) or -1, 3)))
        return 0 if feature is not None else 2
    finally:
        solid.CloseAllDocuments(True)


if __name__ == "__main__":
    raise SystemExit(main())
