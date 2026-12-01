"""筋、焊件、形位公差框、窗口预览的离线判据。不启动 SolidWorks。"""

from __future__ import annotations

import os

from swkit.api.advanced import SolidWorksAdvanced
from swkit.preview import choose_window, write_bmp
from swkit.registry import REGISTRY
from swkit.verified.gtol_frame import apply_frame
from swkit.verified.rib import judge_rib
from swkit.verified.weldment import judge_feature, structural_member


class _Doc:
    def __init__(self):
        self.features = []

    def __iter__(self):
        return iter(self.features)


class _Feat:
    def __init__(self, kind):
        self.kind = kind

    def GetTypeName2(self):
        return self.kind

    def Name(self):
        return self.kind


def test_registry_splits_live_results_from_open_gaps():
    verified = ("sw_insert_weldment", "sw_structural_member", "sw_spur_gear",
                "sw_sprocket", "sw_involute_gear", "sw_hole_miss",
                "sw_dimension_tolerance", "sw_drilling_panel", "sw_mitered_frame",
                "sw_weldment_cut_list", "sw_flat_pattern_dxf", "sw_export_flat_pattern",
                "sw_pack_and_go",
                "sw_model_dimensions", "sw_rotary_motor",
                "sw_triangular_rib", "sw_rib", "sw_face_fillet", "sw_setback_fillet",
                "sw_semantic_fillet", "sw_pocket_slot", "sw_variable_fillet",
                "sw_hold_line_fillet", "sw_spring",
                "sw_fillet_two_radii", "sw_full_round", "sw_projected_zone",
                "sw_preview_frame", "sw_preview_burst", "sw_preview_workbench",
                "sw_inproc_addin")
    for name in verified:
        entry = REGISTRY[name]
        assert entry.status == "verified"
        assert entry.implemented is True
        assert "33.4.1" in entry.evidence
    for name in ("sw_gtol_frame",):
        entry = REGISTRY[name]
        assert entry.status == "unverified"
        assert entry.implemented is False
        assert entry.evidence


def test_cnc_semantic_pocket_variable_and_hold_line_judges():
    from swkit.verified.cnc import (
        fillet_drop_mm3, judge_hold_line_fillet, judge_pocket_slot,
        judge_semantic_fillet, judge_variable_fillet,
    )
    # 按语义选边
    drop_z = 4.0 * fillet_drop_mm3(20.0, 4.0)
    ok_sem = judge_semantic_fillet(2, 4.0, 20.0, 64000.0, 64000.0 - drop_z, {0: 0, 1: 0, 2: 4}, {0: 4, 1: 4, 2: 0})
    assert all(ok_sem.values())
    bad_sem = judge_semantic_fillet(2, 4.0, 20.0, 64000.0, 64000.0 - drop_z, {0: 1, 1: 0, 2: 4}, {0: 3, 1: 4, 2: 0})
    assert bad_sem["target_cylinders"] is False
    assert bad_sem["other_axes_sharp"] is False

    # 减重口袋与长圆槽
    ok_ps = judge_pocket_slot(120000.0, 115200.0, 108138.053, 4800.0, 7061.947, 2)
    assert all(ok_ps.values())
    bad_ps = judge_pocket_slot(120000.0, 115200.0, 115200.0, 4800.0, 7061.947, 0)
    assert bad_ps["slot_volume"] is False
    assert bad_ps["slot_ends"] is False

    # 单边可变半径
    ctrls = ((0.25, 2.75), (0.50, 3.5), (0.75, 4.25))
    read_c = ((25.0, 2.75), (50.0, 3.5), (75.0, 4.25))
    ok_var = judge_variable_fillet("VarFillet", 2.0, 5.0, [2.0, 5.0], ctrls, read_c, 28800.0, 28632.532, 60.0)
    assert all(ok_var.values())
    same_end = judge_variable_fillet("VarFillet", 2.0, 5.0, [2.0, 2.0], ctrls, read_c, 28800.0, 28632.532, 60.0)
    assert same_end["end_radii"] is False

    # 保持线圆角
    ok_hl = judge_hold_line_fillet(2, 1, 6.0, 60.0, 48000.0, 47536.109, 44.005, 50.0)
    assert all(ok_hl.values())
    no_hl = judge_hold_line_fillet(2, 0, 6.0, 60.0, 48000.0, 47948.496, 44.0, 50.0)
    assert no_hl["hold_line_count"] is False
    assert no_hl["volume_matches_offset"] is False


def test_setback_judge_requires_three_equal_distances():
    from swkit.verified.cnc import judge_setback
    good = judge_setback((0.002, 0.002, 0.002), 2.0, 24000.0, 23824.809)
    assert all(good.values())
    short = judge_setback((0.002, 0.002), 2.0, 24000.0, 23824.809)
    assert short["three_distances"] is False
    still = judge_setback((0.002, 0.002, 0.002), 2.0, 24000.0, 24000.0)
    assert still["volume_drop"] is False


def test_face_fillet_judge_matches_the_quarter_circle():
    from swkit.verified.cnc import fillet_drop_mm3, judge_face_fillet
    drop = fillet_drop_mm3(80.0, 4.0)
    good = judge_face_fillet(2, 4.0, 0.004, 64000.0, 64000.0 - drop, 80.0)
    assert all(good.values())
    edge = judge_face_fillet(0, 4.0, 0.004, 64000.0, 64000.0 - drop, 80.0)
    assert edge["face_type"] is False
    flat = judge_face_fillet(2, 4.0, 0.004, 64000.0, 64000.0, 80.0)
    assert flat["volume_drop"] is False


def test_native_rib_judge_requires_the_triangle_volume():
    from swkit.verified.rib import judge_native_rib
    good = judge_native_rib(["Rib"], 52000.0, 3600.0, 6.0, ["Rib"], 55600.0)
    assert all(good.values())
    missed = judge_native_rib(["Extrusion"], 52000.0, 0.0, 6.0, ["Extrusion"], 52000.0)
    assert missed["type_is_rib"] is False
    assert missed["volume_matches"] is False
    assert missed["persisted"] is False
    lost = judge_native_rib(["Rib"], 52000.0, 3600.0, 6.0, ["Extrusion"], 55600.0)
    assert lost["persisted"] is False


def test_rib_judge_needs_type_and_volume():
    good = judge_rib(4, 5, 1000.0, 1200.0, ["Rib"])
    assert all(good.values())
    no_volume = judge_rib(4, 5, 1000.0, 1000.0, ["Rib"])
    assert no_volume["volume_up"] is False
    wrong_type = judge_rib(4, 5, 1000.0, 1200.0, ["Boss"])
    assert wrong_type["type_is_rib"] is False


def test_weldment_refuses_missing_profile_and_fake_cut_list(tmp_path):
    doc = type("Doc", (), {})()
    missing = structural_member(doc, str(tmp_path / "no-such.sldlfp"))
    assert missing["ok"] is False
    assert missing["checks"]["profile_exists"] is False

    added = judge_feature(2, 4, ["WeldmentFeature"], "weldment")
    assert added["feature_added"] and added["type_matches"]

    class Empty:
        def FirstFeature(self):
            return None

    # read_cut_list uses iter_features, which needs FirstFeature/GetNextFeature.
    # 这里只锁住高层 API：没有文档时示例类不再编方管。
    listed = SolidWorksAdvanced(type("App", (), {"_log": lambda *a, **k: None})()).weldment_cut_list()
    assert listed == []
    assert not os.path.exists(str(tmp_path / "no-such.sldlfp"))


def test_full_round_picks_the_thin_pair():
    class Face:
        def __init__(self, box):
            self.GetBox = box

    faces = [
        Face((0, 0, 0, 0.001, 0.02, 0.03)),
        Face((0.079, 0, 0, 0.08, 0.02, 0.03)),
        Face((0, 0, 0, 0.08, 0.001, 0.03)),
        Face((0, 0.019, 0, 0.08, 0.02, 0.03)),
        Face((0, 0, 0, 0.08, 0.02, 0.001)),
        Face((0, 0, 0.029, 0.08, 0.02, 0.03)),
    ]
    from swkit.verified.shapes import _full_round_faces
    picked = _full_round_faces(faces)
    assert picked is not None
    _side1, center, _side2, distance = picked
    assert 0.015 < distance < 0.025
    assert center.GetBox[4] - center.GetBox[1] > 0.015


def test_projected_zone_reads_back_the_millimeter_height():
    class Gtol:
        def __init__(self):
            self.values = None
            self.display = False
            self.height = ""
            self.below = []

        def SetFrameValues(self, frame, tol1, tol2, d1, d2, d3):
            self.values = [tol1, tol2, d1, d2, d3]

        def GetFrameValues(self, frame):
            return list(self.values)

        def SetPTZHeight2(self, frame, tol_number, display, height):
            self.display = bool(display)
            self.height = height
            return True

        def GetPTZHeight2(self, frame, tol_number):
            return (self.display, self.height, True)

        def InsertBelowFrameTextAt(self, index, text):
            if index < 1:
                return False
            self.below.insert(index - 1, text)
            return True

        def SetBelowFrameTextAt(self, index, text, overwrite):
            if index < 1 or index > len(self.below):
                return False
            self.below[index - 1] = text
            return True

        def GetBelowFrameTextAt(self, index):
            return self.below[index - 1] if 1 <= index <= len(self.below) else ""

        def GetBelowFrameTextLineCount(self):
            return len(self.below)

    from swkit.verified.gtol_frame import set_projected_zone
    made = set_projected_zone(Gtol(), "A-B", 12)
    assert made["ok"] is True
    assert made["checks"]["ptz_height_mm"] is True
    assert made["checks"]["below_frame_count"] is True
    assert made["checks"]["below_frame_text"] is True
    assert made["detail"]["height_read"] == "12"
    assert made["detail"]["below_text_read"] == "12 mm"

    class SymbolOnly(Gtol):
        def SetPTZHeight2(self, frame, tol_number, display, height):
            self.display = True
            self.height = "P"
            return True

    blocked = set_projected_zone(SymbolOnly(), "A-B", 12)
    assert blocked["ok"] is False
    assert blocked["checks"]["ptz_height_mm"] is False

    class NoBelow(Gtol):
        def InsertBelowFrameTextAt(self, index, text):
            return False

    no_below = set_projected_zone(NoBelow(), "A-B", 12)
    assert no_below["ok"] is False
    assert no_below["checks"]["below_frame_count"] is False
    assert no_below["checks"]["below_frame_text"] is False


def test_gtol_frame_reads_back_and_rejects_projected_zone():
    class Gtol:
        def __init__(self):
            self.values = None
            self.symbols = None

        def SetFrameValues(self, frame, tol1, tol2, d1, d2, d3):
            self.values = [tol1, tol2, d1, d2, d3]

        def GetFrameValues(self, frame):
            return list(self.values)

        def SetFrameSymbols2(self, frame, gcs, *rest):
            self.symbols = [gcs]

        def GetFrameSymbols3(self, frame):
            return list(self.symbols)

    ok = apply_frame(Gtol(), "0.1", "A", gcs="b")
    assert ok["ok"] is True
    assert ok["checks"]["frame_readback"] is True
    blocked = apply_frame(Gtol(), "0.1", "A", projected_zone=True)
    assert blocked["ok"] is False
    assert blocked["checks"]["projected_zone"] is False


def test_drilling_panel_does_not_confirm_hole_type():
    from swkit.verified.drilling_panel import panel_from_geometry
    cylinders = [
        {"x_mm": 20, "y_mm": 20, "diameter_mm": 8},
        {"x_mm": 80, "y_mm": 20, "diameter_mm": 8},
        {"x_mm": 20, "y_mm": 60, "diameter_mm": 8},
        {"x_mm": 80, "y_mm": 60, "diameter_mm": 8},
    ]
    planes = [
        {"normal": (1, 0, 0), "center_mm": (0, 40, 5)},
        {"normal": (1, 0, 0), "center_mm": (100, 40, 5)},
        {"normal": (0, 1, 0), "center_mm": (50, 0, 5)},
        {"normal": (0, 0, 1), "center_mm": (50, 40, 10)},
    ]
    panel = panel_from_geometry(cylinders, planes, ((20, 20), (80, 20), (20, 60), (80, 60)))
    assert panel["ok"] is True
    assert panel["detail"]["datum_candidates"][0]["position_mm"] == 0
    assert all(not hole["hole_type_confirmed"] for hole in panel["detail"]["holes"])
    assert all(not hole["tolerance_confirmed"] for hole in panel["detail"]["holes"])
    assert all(not item["confirmed"] for item in panel["detail"]["datum_candidates"])


def test_model_dimension_review_rejects_overlap_and_a_bad_chain():
    from swkit.verified.model_dims import judge_model_dimensions
    edges = {"x": [30.0, 50.0], "y": [40.0], "z": []}
    model = [80.0, 30.0, 40.0, 10.0]
    drawing = [
        {"value_mm": 80.0, "x_mm": 150.0, "y_mm": 78.0},
        {"value_mm": 30.0, "x_mm": 100.0, "y_mm": 90.0},
        {"value_mm": 40.0, "x_mm": 50.0, "y_mm": 150.0},
    ]
    assert judge_model_dimensions(model, drawing, edges)["ok"] is True
    stacked = [dict(item) for item in drawing]
    stacked[1]["x_mm"] = stacked[0]["x_mm"]
    stacked[1]["y_mm"] = stacked[0]["y_mm"]
    overlap = judge_model_dimensions(model, stacked, edges)
    assert overlap["checks"]["no_overlap"] is False
    broken = [dict(drawing[0], value_mm=90.0), drawing[1], drawing[2]]
    bad = judge_model_dimensions(model, broken, edges)
    assert bad["checks"]["chain_closed"] is False
    assert bad["checks"]["only_model_dimensions"] is False


def test_pack_keeps_mates_and_old_bytes(tmp_path):
    from swkit.verified.pack_go import judge_pack
    dest = tmp_path / "gone"
    dest.mkdir()
    part_a = dest / "renamed_block_a.SLDPRT"
    part_b = dest / "renamed_block_b.SLDPRT"
    part_a.write_bytes(b"a")
    part_b.write_bytes(b"b")
    mates = ["MateCoincident"]
    before = {"a": "aaa", "b": "bbb"}
    paths = [str(part_a), str(part_b)]
    kept = judge_pack(mates, mates, before, dict(before), [1, 1], paths, str(dest), "renamed_", True)
    assert kept["ok"] is True
    changed = judge_pack(
        mates, mates, before, {"a": "aaa", "b": "ccc"}, [1, 1], paths, str(dest), "renamed_", True)
    assert changed["ok"] is False
    assert changed["checks"]["old_files_unchanged"] is False
    lost = judge_pack(mates, [], before, dict(before), [1, 1], paths, str(dest), "renamed_", True)
    assert lost["checks"]["mates_kept"] is False
    still_asm = judge_pack(mates, mates, before, dict(before), [2, 2], paths, str(dest), "renamed_", True)
    assert still_asm["checks"]["parts_open_alone"] is False


def test_missed_hole_rejects_a_second_cut():
    from swkit.verified.cuts import judge_missed_hole
    missed = judge_missed_hole(48000.0, 48000.0, 8, 8, 1, 1, 1, 0)
    assert missed["ok"] is True
    assert missed["code"] == "SW_HOLE_NOT_CREATED"
    assert missed["retryable"] is False
    again = judge_missed_hole(48000.0, 48000.0, 8, 10, 2, 1, 1, 0)
    assert again["ok"] is False
    cut = judge_missed_hole(48000.0, 47000.0, 8, 9, 1, 1, 1, 0)
    assert cut["ok"] is False
    assert cut["code"] == ""


def test_rotary_motor_judge_reads_the_turned_angle():
    from swkit.verified.motion_motor import judge_rotary
    spinning = [(0.0, 0.0, 1.0), (0.5, 57.3, 1.0), (1.0, 114.59, 1.0)]
    good = judge_rotary(
        ["运动算例 1"], ["运动算例 1", "运动算例 2"], "旋转马达1", 1, 2.0, spinning, True)
    assert all(good.values())
    stopped = judge_rotary(
        ["运动算例 1"], ["运动算例 1", "运动算例 2"], "旋转马达1", 1, 2.0,
        [(0.0, 0.0, 1.0), (0.5, 0.0, 1.0), (1.0, 0.0, 1.0)], True)
    assert stopped["angular_velocity"] is False
    existing = judge_rotary(
        ["运动算例 1"], ["运动算例 1"], "旋转马达1", 1, 2.0, spinning, True)
    assert existing["new_study"] is False
    stale = judge_rotary(
        ["运动算例 1"], ["运动算例 1", "运动算例 2"], "旋转马达1", 1, 2.0, spinning, False)
    assert stale["fresh_result"] is False


def test_preview_rejects_desktop_and_writes_bmp(tmp_path):
    windows = [
        {"hwnd": 1, "title": "Program Manager", "process": r"C:\Windows\explorer.exe"},
        {"hwnd": 99, "title": "零件1 - SOLIDWORKS", "process": r"D:\SOLIDWORKS\SLDWORKS.exe"},
    ]
    chosen, reason = choose_window(windows, desktop_hwnd=1)
    assert reason == ""
    assert chosen["hwnd"] == 99
    none, reason = choose_window(
        [{"hwnd": 1, "title": "SOLIDWORKS", "process": "explorer.exe"}], desktop_hwnd=1)
    assert none is None

    path = tmp_path / "one.bmp"
    write_bmp(str(path), 2, 2, [b"\x00\x00\xff" * 2, b"\xff\x00\x00" * 2])
    assert path.read_bytes()[:2] == b"BM"
