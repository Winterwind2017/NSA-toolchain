"""第 18 项回归套件：补齐 1–17 项全部能力的离线判据、反例与覆盖矩阵契约。

不启动 SolidWorks / AutoCAD；所有判据按几何/读回/文件内容校验，不轻信接口返回值。
"""

from __future__ import annotations

import importlib
import math
import os
import types

import pytest

from swkit.registry import REGISTRY

REPO_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "..")
)


# ── 1. 渐开线直齿轮（sw_involute_gear） ──────────────────────────────
def test_item01_involute_gear_validation_and_judges(monkeypatch) -> None:
    from swkit.verified import cuts, shapes, sketch_ops

    class _Ext:
        def SelectByID2(self, *args, **kwargs):
            return True

    class _SM:
        def InsertSketch(self, *args, **kwargs):
            return True

    class _Doc:
        Extension = _Ext()
        SketchManager = _SM()

        def ClearSelection2(self, *args, **kwargs):
            return True

    doc = _Doc()

    # 1) 非法参数（轴孔 >= 齿根圆、齿数过少、厚度 <= 0）必须直接拦截
    bad_bore = shapes.involute_gear(doc, module=2.0, teeth=24, thickness_mm=10.0, bore_mm=43.0)
    assert bad_bore["ok"] is False
    assert "轴孔" in bad_bore["detail"]["error"]

    bad_teeth = shapes.involute_gear(doc, module=2.0, teeth=4, thickness_mm=10.0, bore_mm=4.0)
    assert bad_teeth["ok"] is False

    # 2) 正常路径：m=2, z=24, b=10, bore=10 -> 齿顶圆 52 mm、孔切体积 ≈ 785.398 mm³
    bore_vol = math.pi * 5.0 ** 2 * 10.0
    vols = iter([17960.792, 17960.792 - bore_vol])
    monkeypatch.setattr(shapes, "_without_sketch_inference", lambda d, fn: fn())
    monkeypatch.setattr(shapes, "_draw_closed_lines", lambda d, pts: None)
    monkeypatch.setattr(shapes, "extrude", lambda d, depth: {"ok": True, "detail": {}})
    monkeypatch.setattr(shapes, "iter_features", lambda d: [types.SimpleNamespace(Name="Sketch2")])
    monkeypatch.setattr(shapes, "_volume_mm3", lambda d: next(vols))
    monkeypatch.setattr(shapes, "_cylinder_diameters_mm", lambda d: [10.0, 52.0])
    monkeypatch.setattr(shapes, "_tip_diameter_mm", lambda d: 52.003)
    monkeypatch.setattr(shapes, "_face_width_mm", lambda d, t: 10.0)
    monkeypatch.setattr(sketch_ops, "circle", lambda *a, **k: {"ok": True})
    monkeypatch.setattr(cuts, "cut_extrude", lambda *a, **k: {"ok": True})
    monkeypatch.setattr("swkit.core.com.none_dispatch", lambda: None)

    good = shapes.involute_gear(doc, module=2.0, teeth=24, thickness_mm=10.0, bore_mm=10.0)
    assert good["ok"] is True
    assert all(good["checks"].values())
    assert good["status"] == "verified"

    # 3) 反例：轴孔切除落空（体积未降、读不到孔径）必须判 False
    vols_miss = iter([17960.792, 17960.792])
    monkeypatch.setattr(shapes, "_volume_mm3", lambda d: next(vols_miss))
    monkeypatch.setattr(shapes, "_cylinder_diameters_mm", lambda d: [52.0])
    missed = shapes.involute_gear(doc, module=2.0, teeth=24, thickness_mm=10.0, bore_mm=10.0)
    assert missed["ok"] is False
    assert missed["checks"]["bore_diameter"] is False
    assert missed["checks"]["bore_volume"] is False


# ── 2. 圆孔未生成诊断（sw_hole_miss） ────────────────────────────────
def test_item02_missed_hole_diagnostic_requires_snapshot_and_single_cut() -> None:
    from swkit.verified.cuts import SW_HOLE_NOT_CREATED, judge_missed_hole

    ok = judge_missed_hole(48000.0, 48000.0, 8, 8, 1, 1, 1, 0)
    assert ok["ok"] is True
    assert ok["code"] == SW_HOLE_NOT_CREATED
    assert ok["retryable"] is False

    # 缺草图线段、缺实体、或切了两次都必须失败
    no_sketch = judge_missed_hole(48000.0, 48000.0, 8, 8, 1, 0, 1, 0)
    assert no_sketch["ok"] is False
    assert no_sketch["checks"]["sketch_read"] is False

    lost_body = judge_missed_hole(48000.0, 48000.0, 8, 8, 1, 1, 0, 0)
    assert lost_body["ok"] is False
    assert lost_body["checks"]["body_read"] is False


# ── 3. 已显示尺寸公差只读提取（sw_dimension_tolerance） ──────────────
def test_item03_dimension_tolerance_reads_bilateral_and_rejects_mismatch(monkeypatch) -> None:
    from swkit.verified import dimension_tol

    class _Dim:
        def __init__(self, nominal_m, tol_type, upper_m, lower_m):
            self._nominal = nominal_m
            self._tol_type = tol_type
            self._upper = upper_m
            self._lower = lower_m

        def GetToleranceType(self):
            return self._tol_type

        def GetToleranceValues(self):
            return (self._upper, self._lower)

        def GetSystemValue3(self, *args):
            return self._nominal

    class _DispDim:
        def __init__(self, dim):
            self._dim = dim

        def GetDimension2(self, idx=0):
            return self._dim

    class _Feat:
        def __init__(self, dims):
            self._dims = list(dims)

        def GetFirstDisplayDimension(self):
            return self._dims[0] if self._dims else None

        def GetNextDisplayDimension(self, cur):
            idx = self._dims.index(cur)
            return self._dims[idx + 1] if idx + 1 < len(self._dims) else None

    feat = _Feat([
        _DispDim(_Dim(0.080, 0, 0.0, 0.0)),           # 非双向公差：跳过
        _DispDim(_Dim(0.040, 2, 0.00002, -0.00001)),  # 40 +0.02/-0.01 mm
    ])
    monkeypatch.setattr(dimension_tol, "iter_features", lambda d: [feat])

    ok = dimension_tol.read_displayed_tolerance(object(), 40.0, 0.02, -0.01)
    assert ok["ok"] is True
    assert ok["detail"]["nominal_mm"] == 40.0
    assert ok["detail"]["upper_mm"] == 0.02
    assert ok["detail"]["lower_mm"] == -0.01
    assert ok["status"] == "verified"

    bad_upper = dimension_tol.read_displayed_tolerance(object(), 40.0, 0.05, -0.01)
    assert bad_upper["ok"] is False
    assert bad_upper["checks"]["upper_matches"] is False

    missing = dimension_tol.read_displayed_tolerance(object(), 99.0, 0.02, -0.01)
    assert missing["ok"] is False
    assert "没有读到" in missing["detail"]["error"]


# ── 4. 钻孔面板反例（sw_drilling_panel） ─────────────────────────────
def test_item04_drilling_panel_rejects_shifted_hole_and_keeps_unconfirmed() -> None:
    from swkit.verified.drilling_panel import panel_from_geometry

    planes = [
        {"normal": (1, 0, 0), "center_mm": (0, 40, 5)},
        {"normal": (0, 1, 0), "center_mm": (50, 0, 5)},
    ]
    shifted = [
        {"x_mm": 20, "y_mm": 20, "diameter_mm": 8},
        {"x_mm": 85, "y_mm": 20, "diameter_mm": 8},  # 偏移 5 mm
        {"x_mm": 20, "y_mm": 60, "diameter_mm": 8},
        {"x_mm": 80, "y_mm": 60, "diameter_mm": 8},
    ]
    res = panel_from_geometry(shifted, planes, ((20, 20), (80, 20), (20, 60), (80, 60)))
    assert res["ok"] is False
    assert res["checks"]["centers_match"] is False
    assert all(not h["hole_type_confirmed"] for h in res["detail"]["holes"])
    assert all(not h["tolerance_confirmed"] for h in res["detail"]["holes"])


# ── 5. 焊件 45° 斜接与切割清单（sw_mitered_frame / sw_weldment_cut_list）
def test_item05_weldment_cut_list_and_mitered_frame(monkeypatch) -> None:
    from swkit.verified import weldment

    rows_ok = [
        {"name": "切割清单项目1", "length_mm": 220.0, "angle1_deg": 45.0, "angle2_deg": 45.0, "quantity": 2},
        {"name": "切割清单项目2", "length_mm": 140.0, "angle1_deg": 45.0, "angle2_deg": 45.0, "quantity": 2},
    ]
    monkeypatch.setattr(weldment, "_cut_rows", lambda d: rows_ok)
    monkeypatch.setattr(weldment, "apply_miter", lambda d: {
        "ok": True,
        "detail": {"bodies": 4, "miter_faces": 8, "changed": True},
        "checks": {"changed": True, "four_bodies": True, "miter_faces": True},
    })

    cl_ok = weldment.read_cut_list(object())
    assert cl_ok["ok"] is True
    assert all(cl_ok["checks"].values())

    frame_ok = weldment.mitered_frame(object())
    assert frame_ok["ok"] is True
    assert all(frame_ok["checks"].values())

    # 反例 1：空切割清单不可算通过
    monkeypatch.setattr(weldment, "_cut_rows", lambda d: [])
    cl_empty = weldment.read_cut_list(object())
    assert cl_empty["ok"] is False
    assert cl_empty["checks"]["cut_list_present"] is False

    frame_empty = weldment.mitered_frame(object())
    assert frame_empty["ok"] is False
    assert frame_empty["checks"]["two_groups"] is False

    # 反例 2：角度不是 45° 时必须失败
    rows_bad_angle = [
        {"name": "切割清单项目1", "length_mm": 220.0, "angle1_deg": 30.0, "angle2_deg": 45.0, "quantity": 2},
        {"name": "切割清单项目2", "length_mm": 140.0, "angle1_deg": 45.0, "angle2_deg": 45.0, "quantity": 2},
    ]
    monkeypatch.setattr(weldment, "_cut_rows", lambda d: rows_bad_angle)
    frame_bad_angle = weldment.mitered_frame(object())
    assert frame_bad_angle["ok"] is False
    assert frame_bad_angle["checks"]["angles_45"] is False


# ── 6. 钣金原生展开 DXF（sw_flat_pattern_dxf / sw_export_flat_pattern）
def _write_sample_sheet_dxf(path: str, *, with_bend: bool = True) -> None:
    import ezdxf

    doc = ezdxf.new("R2010")
    if "HIDDEN" not in doc.linetypes:
        doc.linetypes.add("HIDDEN", pattern=[0.6, 0.4, -0.2])
    msp = doc.modelspace()
    msp.add_line((0, 0), (100, 0), dxfattribs={"linetype": "Continuous"})
    msp.add_line((100, 0), (100, 60), dxfattribs={"linetype": "Continuous"})
    msp.add_line((100, 60), (0, 60), dxfattribs={"linetype": "Continuous"})
    msp.add_line((0, 60), (0, 0), dxfattribs={"linetype": "Continuous"})
    if with_bend:
        msp.add_line((0, 30), (100, 30), dxfattribs={"linetype": "HIDDEN"})
    doc.saveas(path)


def test_item06_native_flat_pattern_dxf_parser_and_export(tmp_path, monkeypatch) -> None:
    from swkit.verified import sheet_metal

    dxf_good = str(tmp_path / "flat_ok.dxf")
    _write_sample_sheet_dxf(dxf_good, with_bend=True)
    parsed = sheet_metal._parse_native_dxf(dxf_good)
    assert parsed["entity_count"] == 5
    assert len(parsed["outline_lines"]) == 4
    assert len(parsed["bend_lines"]) == 1
    assert parsed["bbox_mm"] == [100.0, 60.0]
    assert parsed["bend_lines"][0]["length_mm"] == 100.0

    src_part = tmp_path / "sheet.sldprt"
    src_part.write_bytes(b"fake-sldprt")

    class _FakePartDoc:
        def __init__(self, *, with_bend: bool = True, write_file: bool = True):
            self.with_bend = with_bend
            self.write_file = write_file

        def GetPathName(self):
            return str(src_part)

        def ExportToDWG2(self, target, model_path, action, single, align, flip, keep, opts, views):
            assert action == 1
            assert opts == (1 | 4)
            if self.write_file:
                _write_sample_sheet_dxf(target, with_bend=self.with_bend)
                return True
            return False

    monkeypatch.setattr(sheet_metal, "read_sheet_parameters", lambda d: {
        "thickness_mm": 2.0, "bend_radius_mm": 2.0, "k_factor": 0.5,
    })
    monkeypatch.setattr(sheet_metal, "_flat_pattern_feature", lambda d: object())
    monkeypatch.setattr(sheet_metal, "_body_size_mm", lambda d: [100.0, 30.0, 33.288])

    res = sheet_metal.flat_pattern_dxf(_FakePartDoc(with_bend=True), str(tmp_path / "out_ok.dxf"))
    assert res["ok"] is True
    assert all(res["checks"].values())
    assert res["detail"]["flat_dxf_bbox_mm"] == [100.0, 60.0]
    assert res["detail"]["bend_length_mm"] == 100.0

    # export_flat_pattern 走同一条原生路径且保留工具名
    res_alias = sheet_metal.export_flat_pattern(_FakePartDoc(with_bend=True), str(tmp_path / "alias.dxf"))
    assert res_alias["ok"] is True
    assert res_alias["tool"] == "sw_export_flat_pattern"

    # 反例 1：DXF 缺少折弯线 -> bend_line 必须为 False
    res_no_bend = sheet_metal.flat_pattern_dxf(_FakePartDoc(with_bend=False), str(tmp_path / "no_bend.dxf"))
    assert res_no_bend["ok"] is False
    assert res_no_bend["checks"]["bend_line"] is False

    # 反例 2：未写出文件 -> 直接失败
    res_missing = sheet_metal.flat_pattern_dxf(_FakePartDoc(write_file=False), str(tmp_path / "missing.dxf"))
    assert res_missing["ok"] is False
    assert "未写出" in res_missing["detail"]["error"]

    # 反例 3：无 FlatPattern 特征 -> 失败
    monkeypatch.setattr(sheet_metal, "_flat_pattern_feature", lambda d: None)
    res_no_fp = sheet_metal.flat_pattern_dxf(_FakePartDoc(), str(tmp_path / "no_fp.dxf"))
    assert res_no_fp["ok"] is False


# ── 7. Pack and Go 边界守卫（sw_pack_and_go） ────────────────────────
def test_item07_pack_and_go_edge_guards(tmp_path) -> None:
    from swkit.verified.pack_go import judge_pack

    dest = tmp_path / "dest"
    other = tmp_path / "other"
    dest.mkdir()
    other.mkdir()
    wrong_prefix = dest / "other_a.SLDPRT"
    wrong_prefix.write_bytes(b"a")
    outside = other / "copy_a.SLDPRT"
    outside.write_bytes(b"a")

    bad_prefix = judge_pack(
        ["MateCoincident"], ["MateCoincident"],
        {"a": "h1"}, {"a": "h1"}, [1], [str(wrong_prefix)], str(dest), "copy_", True,
    )
    assert bad_prefix["ok"] is False
    assert bad_prefix["checks"]["renamed_references"] is False

    bad_dir = judge_pack(
        ["MateCoincident"], ["MateCoincident"],
        {"a": "h1"}, {"a": "h1"}, [1], [str(outside)], str(dest), "copy_", True,
    )
    assert bad_dir["ok"] is False
    assert bad_dir["checks"]["renamed_references"] is False

    not_reopened = judge_pack(
        ["MateCoincident"], ["MateCoincident"],
        {"a": "h1"}, {"a": "h1"}, [1], [str(wrong_prefix)], str(dest), "other_", False,
    )
    assert not_reopened["ok"] is False
    assert not_reopened["checks"]["assembly_reopened"] is False


# ── 10. 投影公差带 1-based 索引与读回不符反例（sw_projected_zone） ────
def test_item10_projected_zone_enforces_one_based_index_and_text_match() -> None:
    from swkit.verified.gtol_frame import set_projected_zone

    class _StrictOneBasedGtol:
        def __init__(self, override_readback=None):
            self.values = None
            self.display = False
            self.height = ""
            self.below = []
            self.seen_indices = []
            self.override_readback = override_readback

        def SetFrameValues(self, frame, tol1, tol2, d1, d2, d3):
            self.values = [tol1, tol2, d1, d2, d3]

        def GetFrameValues(self, frame):
            return list(self.values)

        def SetPTZHeight2(self, frame, tol_number, display, height):
            self.display = bool(display)
            self.height = str(height)
            return True

        def GetPTZHeight2(self, frame, tol_number):
            return (self.display, self.height, True)

        def InsertBelowFrameTextAt(self, index, text):
            self.seen_indices.append(index)
            if index < 1:
                return False
            self.below.insert(index - 1, text)
            return True

        def SetBelowFrameTextAt(self, index, text, overwrite):
            self.seen_indices.append(index)
            if index < 1 or index > len(self.below):
                return False
            self.below[index - 1] = text
            return True

        def GetBelowFrameTextAt(self, index):
            if self.override_readback is not None:
                return self.override_readback
            return self.below[index - 1] if 1 <= index <= len(self.below) else ""

        def GetBelowFrameTextLineCount(self):
            return len(self.below)

    gtol_ok = _StrictOneBasedGtol()
    res_ok = set_projected_zone(gtol_ok, "A-B", 12)
    assert res_ok["ok"] is True
    assert all(idx >= 1 for idx in gtol_ok.seen_indices)

    gtol_wrong = _StrictOneBasedGtol(override_readback="99 mm")
    res_wrong = set_projected_zone(gtol_wrong, "A-B", 12)
    assert res_wrong["ok"] is False
    assert res_wrong["checks"]["below_frame_text"] is False


# ── 11. 旋转马达几何角速度与轴线漂移反例（sw_rotary_motor） ───────────
def test_item11_rotary_motor_math_and_axis_drift_rejection() -> None:
    from swkit.verified.motion_motor import judge_rotary, rotation_deg, sample_times

    # 绕 Z 轴转 90° 的旋转矩阵校验
    eye = [1, 0, 0, 0, 1, 0, 0, 0, 1]
    rot90 = [0, -1, 0, 1, 0, 0, 0, 0, 1]
    assert abs(rotation_deg(eye, rot90) - 90.0) < 1e-6

    times = sample_times(2.0, 2.0)
    assert len(times) == 3 and times[0] == 0.0 and times[-1] <= 1.0

    # 轴线漂移（R22=0.7）必须判 angular_velocity=False
    drifted = judge_rotary(
        ["运动算例 1"], ["运动算例 1", "运动算例 2"], "旋转马达1", 1, 2.0,
        [(0.0, 0.0, 1.0), (0.5, 57.3, 0.7), (1.0, 114.59, 0.7)], True,
    )
    assert drifted["angular_velocity"] is False

    # 转速不对（实际 1 rad/s 冒充 2 rad/s）必须判 False
    wrong_speed = judge_rotary(
        ["运动算例 1"], ["运动算例 1", "运动算例 2"], "旋转马达1", 1, 2.0,
        [(0.0, 0.0, 1.0), (0.5, 28.65, 1.0), (1.0, 57.3, 1.0)], True,
    )
    assert wrong_speed["angular_velocity"] is False

    # 非旋转马达类型（motor_type != 1）必须判 False
    linear_motor = judge_rotary(
        ["运动算例 1"], ["运动算例 1", "运动算例 2"], "线性马达1", 0, 2.0,
        [(0.0, 0.0, 1.0), (0.5, 57.3, 1.0), (1.0, 114.59, 1.0)], True,
    )
    assert linear_motor["rotary_motor"] is False


# ── 12 & 13. 原生筋独立性 + CNC 可变半径/保持线边界反例 ───────────────
def test_item12_and_13_extra_negative_controls() -> None:
    from swkit.verified.cnc import judge_hold_line_fillet, judge_variable_fillet

    # 第 12 项：原生筋与三角形拉伸在注册表里明确区分
    assert REGISTRY["sw_rib"].api != REGISTRY["sw_triangular_rib"].api
    assert "InsertRib" in REGISTRY["sw_rib"].api

    # 第 13 项：单边可变半径控制点偏离时必须判 False
    ctrls = ((0.25, 2.75), (0.50, 3.5), (0.75, 4.25))
    bad_ctrl = ((25.0, 2.75), (50.0, 2.0), (75.0, 4.25))
    res_var = judge_variable_fillet(
        "VarFillet", 2.0, 5.0, [2.0, 5.0], ctrls, bad_ctrl, 28800.0, 28632.532, 60.0,
    )
    assert res_var["control_points"] is False

    # 第 13 项：保持线圆角顶面停位偏移时必须判 False
    res_hl = judge_hold_line_fillet(2, 1, 6.0, 60.0, 48000.0, 47536.109, 48.0, 50.0)
    assert res_hl["stops_at_hold_line"] is False


# ── 1–17 全能力缺口覆盖矩阵契约 ──────────────────────────────────────
CAPABILITY_MATRIX = (
    {
        "item": 1, "name": "渐开线直齿轮实体",
        "registry": ("sw_involute_gear",),
        "modules": ("swkit.verified.shapes",),
        "offline_tests": ("design/tests/test_added_checks.py", "kernels/sw/tests/test_gap18_regression.py"),
        "live_tests": ("kernels/sw/tests/live_involute_gear.py",),
    },
    {
        "item": 2, "name": "圆孔未生成诊断",
        "registry": ("sw_hole_miss",),
        "modules": ("swkit.verified.cuts",),
        "offline_tests": ("kernels/sw/tests/test_rib_weld_preview.py", "kernels/sw/tests/test_gap18_regression.py"),
        "live_tests": ("kernels/sw/tests/live_hole_miss.py",),
    },
    {
        "item": 3, "name": "已显示尺寸公差只读提取",
        "registry": ("sw_dimension_tolerance",),
        "modules": ("swkit.verified.dimension_tol",),
        "offline_tests": ("kernels/sw/tests/test_gap18_regression.py",),
        "live_tests": ("kernels/sw/tests/live_dimension_tolerance.py",),
    },
    {
        "item": 4, "name": "钻孔面板",
        "registry": ("sw_drilling_panel",),
        "modules": ("swkit.verified.drilling_panel",),
        "offline_tests": ("kernels/sw/tests/test_rib_weld_preview.py", "kernels/sw/tests/test_gap18_regression.py"),
        "live_tests": ("kernels/sw/tests/live_drilling_panel.py",),
    },
    {
        "item": 5, "name": "焊件端部斜接和切割清单",
        "registry": ("sw_mitered_frame", "sw_weldment_cut_list"),
        "modules": ("swkit.verified.weldment",),
        "offline_tests": ("kernels/sw/tests/test_rib_weld_preview.py", "kernels/sw/tests/test_gap18_regression.py"),
        "live_tests": ("kernels/sw/tests/live_miter_frame.py",),
    },
    {
        "item": 6, "name": "钣金原生展开 DXF",
        "registry": ("sw_flat_pattern_dxf", "sw_export_flat_pattern"),
        "modules": ("swkit.verified.sheet_metal",),
        "offline_tests": ("kernels/sw/tests/test_gap18_regression.py",),
        "live_tests": ("kernels/sw/tests/live_flat_dxf.py",),
    },
    {
        "item": 7, "name": "原生 Pack and Go 与改名引用",
        "registry": ("sw_pack_and_go",),
        "modules": ("swkit.verified.pack_go",),
        "offline_tests": ("kernels/sw/tests/test_rib_weld_preview.py", "kernels/sw/tests/test_gap18_regression.py"),
        "live_tests": ("kernels/sw/tests/live_pack_and_go.py",),
    },
    {
        "item": 8, "name": "无 SolidWorks 写出六种开放格式",
        "registry": (),
        "modules": ("acadkit.brep.open_formats",),
        "offline_tests": ("kernels/acad/tests/test_brep.py",),
        "live_tests": (),
    },
    {
        "item": 9, "name": "模型尺寸进工程图及重叠/尺寸链复核",
        "registry": ("sw_model_dimensions",),
        "modules": ("swkit.verified.model_dims",),
        "offline_tests": ("kernels/sw/tests/test_rib_weld_preview.py",),
        "live_tests": ("kernels/sw/tests/live_model_dims.py",),
    },
    {
        "item": 10, "name": "投影公差带框下毫米高度",
        "registry": ("sw_projected_zone",),
        "modules": ("swkit.verified.gtol_frame",),
        "offline_tests": ("kernels/sw/tests/test_rib_weld_preview.py", "kernels/sw/tests/test_gap18_regression.py"),
        "live_tests": ("kernels/sw/tests/live_gtol_zone.py",),
    },
    {
        "item": 11, "name": "新建运动算例旋转马达",
        "registry": ("sw_rotary_motor",),
        "modules": ("swkit.verified.motion_motor",),
        "offline_tests": ("kernels/sw/tests/test_rib_weld_preview.py", "kernels/sw/tests/test_gap18_regression.py"),
        "live_tests": ("kernels/sw/tests/live_rotary_motor.py",),
    },
    {
        "item": 12, "name": "原生筋",
        "registry": ("sw_rib",),
        "modules": ("swkit.verified.rib",),
        "offline_tests": ("kernels/sw/tests/test_rib_weld_preview.py", "kernels/sw/tests/test_gap18_regression.py"),
        "live_tests": ("kernels/sw/tests/live_rib_native.py",),
    },
    {
        "item": 13, "name": "CNC 圆角与减重（6 小项）",
        "registry": (
            "sw_face_fillet", "sw_setback_fillet", "sw_semantic_fillet",
            "sw_pocket_slot", "sw_variable_fillet", "sw_hold_line_fillet",
        ),
        "modules": ("swkit.verified.cnc",),
        "offline_tests": ("kernels/sw/tests/test_rib_weld_preview.py", "kernels/sw/tests/test_gap18_regression.py"),
        "live_tests": (
            "kernels/sw/tests/live_face_fillet.py",
            "kernels/sw/tests/live_setback.py",
            "kernels/sw/tests/live_cnc_rest.py",
            "kernels/sw/tests/live_cnc_all.py",
        ),
    },
    {
        "item": 14, "name": "DXF 制图检查报告",
        "registry": (),
        "modules": ("acadkit.dxf.review",),
        "offline_tests": ("kernels/acad/tests/test_dxf_review.py",),
        "live_tests": (),
    },
    {
        "item": 15, "name": "无 AutoCAD 的 DXF 预览",
        "registry": (),
        "modules": ("acadkit.dxf.preview",),
        "offline_tests": ("kernels/acad/tests/test_dxf_preview.py",),
        "live_tests": (),
    },
    {
        "item": 16, "name": "NSA 窗口预览台",
        "registry": ("sw_preview_workbench",),
        "modules": ("swkit.preview",),
        "offline_tests": ("kernels/sw/tests/test_preview_workbench.py", "design/tests/test_gapfill.py"),
        "live_tests": (),
    },
    {
        "item": 17, "name": "SolidWorks 进程内插件",
        "registry": ("sw_inproc_addin",),
        "modules": ("swkit.verified.addin",),
        "offline_tests": ("kernels/sw/tests/test_addin.py",),
        "live_tests": ("kernels/sw/tests/live_addin.py",),
    },
)


def test_capability_gap_items_1_to_17_covered() -> None:
    """1–17 每一项都必须有真实模块、登记表实测记录（如属 SW）以及磁盘上的测试文件。"""
    assert [row["item"] for row in CAPABILITY_MATRIX] == list(range(1, 18))

    for row in CAPABILITY_MATRIX:
        assert row["offline_tests"], f"第 {row['item']} 项缺少离线测试"
        for rel in row["offline_tests"]:
            full = os.path.join(REPO_ROOT, *rel.split("/"))
            assert os.path.isfile(full), f"第 {row['item']} 项离线测试文件缺失：{rel}"
        for rel in row["live_tests"]:
            full = os.path.join(REPO_ROOT, *rel.split("/"))
            assert os.path.isfile(full), f"第 {row['item']} 项真机验证脚本缺失：{rel}"
        for tool_name in row["registry"]:
            entry = REGISTRY.get(tool_name)
            assert entry is not None, f"第 {row['item']} 项未登记工具：{tool_name}"
            assert entry.status == "verified", f"{tool_name} 状态不是 verified"
            assert entry.implemented is True, f"{tool_name} 未标记 implemented"
            assert "33.4.1" in entry.evidence, f"{tool_name} 缺少 33.4.1 真机证据"
        for mod_name in row["modules"]:
            if mod_name.startswith("swkit."):
                mod = importlib.import_module(mod_name)
                assert mod is not None
