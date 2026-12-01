"""DXF 制图检查报告测试（离线，使用真实 ezdxf 文件）。"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Optional

import ezdxf
import pytest

from acadkit.cli.main import main as cli_main
from acadkit.dxf.review import render_markdown, review_dxf, sheet_dimensions, write_report


def _add_rect(msp, x: float, y: float, w: float, h: float, layer: str) -> None:
    msp.add_lwpolyline(
        [(x, y), (x + w, y), (x + w, y + h), (x, y + h)],
        close=True,
        dxfattribs={"layer": layer},
    )


def _build_valid_a4(path: Path, *,
                    include_title_box: bool = True,
                    title_texts: Optional[list[tuple[str, float, float, float]]] = None,
                    extra_texts: Optional[list[tuple[str, float, float, float]]] = None,
                    include_dims: bool = True,
                    dim_override: Optional[str] = None,
                    dim_layer: str = "DIM",
                    sheet: str = "A4",
                    insunits: int = 4) -> Path:
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = insunits
    doc.layers.add("FRAME", lineweight=50)
    doc.layers.add("TITLE", lineweight=25)
    doc.layers.add("DIM", lineweight=18)
    doc.layers.add("PART", lineweight=35)
    msp = doc.modelspace()

    w, h = sheet_dimensions(sheet, "landscape")
    _add_rect(msp, 0.0, 0.0, w, h, "FRAME")

    if include_title_box:
        _add_rect(msp, w - 120.0, 0.0, 120.0, 36.0, "TITLE")

    if title_texts is None:
        title_texts = [
            ("图号: NSA-14-001", w - 115.0, 26.0, 3.5),
            ("名称: 测试安装板", w - 115.0, 18.0, 3.5),
            ("比例: 1:1", w - 115.0, 10.0, 3.5),
            ("单位: mm", w - 55.0, 10.0, 3.5),
        ]
    for text, x, y, th in title_texts:
        msp.add_text(text, dxfattribs={"layer": "TITLE", "height": th, "insert": (x, y)})

    # 简单零件轮廓 120×48
    _add_rect(msp, 40.0, 80.0, 120.0, 48.0, "PART")

    if extra_texts:
        for text, x, y, th in extra_texts:
            msp.add_text(text, dxfattribs={"layer": "PART", "height": th, "insert": (x, y)})

    if include_dims:
        d1 = msp.add_linear_dim(
            base=(100.0, 145.0),
            p1=(40.0, 128.0),
            p2=(160.0, 128.0),
            dxfattribs={"layer": dim_layer},
        )
        if dim_override is not None:
            d1.dimension.dxf.text = dim_override
        d1.render()

        d2 = msp.add_linear_dim(
            base=(180.0, 104.0),
            p1=(160.0, 80.0),
            p2=(160.0, 128.0),
            angle=90,
            dxfattribs={"layer": dim_layer},
        )
        d2.render()

    doc.saveas(str(path))
    return path


def _check_map(report: dict) -> dict[str, dict]:
    return {c["id"]: c for c in report["checks"]}


def test_clean_a4_passes_and_report_is_auditable(tmp_path: Path) -> None:
    dxf = _build_valid_a4(tmp_path / "clean_a4.dxf")
    rules = {
        "sheet_size": "A4",
        "orientation": "landscape",
        "title_size_mm": [120.0, 36.0],
        "title_anchor_mm": [177.0, 0.0],
        "dimension_layers": ["DIM"],
        "expected_dimensions_mm": [120.0, 48.0],
        "lineweights_mm": {"FRAME": 0.50, "TITLE": 0.25},
    }
    report = review_dxf(dxf, rules=rules)
    assert report["ok"] is True, report["issues"]
    assert report["status"] == "pass"
    assert report["sheet"]["actual_mm"] == [297.0, 210.0]
    assert report["source"]["sha256"] == hashlib.sha256(dxf.read_bytes()).hexdigest()

    artifacts = write_report(report, tmp_path / "out")
    md_text = Path(artifacts["markdown"]).read_text(encoding="utf-8")
    loaded = json.loads(Path(artifacts["json"]).read_text(encoding="utf-8"))
    assert loaded["source"]["sha256"] == report["source"]["sha256"]
    assert report["source"]["sha256"] in md_text
    assert "`PASS`" in md_text


def test_missing_title_block_flagged(tmp_path: Path) -> None:
    dxf = _build_valid_a4(tmp_path / "no_title.dxf", include_title_box=False, title_texts=[])
    report = review_dxf(dxf)
    checks = _check_map(report)
    assert report["ok"] is False
    assert checks["title_block"]["passed"] is False
    assert checks["title_fields"]["passed"] is False
    assert set(checks["title_fields"]["evidence"]["missing"]) == {"图号", "名称", "比例", "单位"}
    md = render_markdown(report)
    assert "标题栏" in md and "FAIL" in md


def test_missing_title_fields_reported_precisely(tmp_path: Path) -> None:
    dxf = _build_valid_a4(
        tmp_path / "partial_title.dxf",
        title_texts=[
            ("名称: 支架", 182.0, 20.0, 3.5),
            ("单位: mm", 182.0, 10.0, 3.5),
        ],
    )
    report = review_dxf(dxf)
    checks = _check_map(report)
    assert checks["title_block"]["passed"] is True
    assert checks["title_fields"]["passed"] is False
    assert checks["title_fields"]["evidence"]["missing"] == ["图号", "比例"]


def test_text_overlap_and_small_height_detected(tmp_path: Path) -> None:
    dxf = _build_valid_a4(
        tmp_path / "overlap.dxf",
        extra_texts=[
            ("技术要求：未注倒角C1", 40.0, 50.0, 3.5),
            ("表面发黑处理", 48.0, 51.0, 3.5),      # 与上一行明显重叠
            ("过小注释", 40.0, 30.0, 1.5),          # 低于 2.5mm 下限
        ],
    )
    report = review_dxf(dxf)
    checks = _check_map(report)
    assert report["ok"] is False
    assert checks["text_overlap"]["passed"] is False
    pairs = checks["text_overlap"]["evidence"]["pairs"]
    assert len(pairs) >= 1
    pair_texts = {pairs[0]["a_text"], pairs[0]["b_text"]}
    assert pair_texts == {"技术要求：未注倒角C1", "表面发黑处理"}
    assert pairs[0]["a_handle"] and pairs[0]["b_handle"]

    assert checks["text_height"]["passed"] is False
    assert any(u["text"] == "过小注释" and u["height"] == 1.5
               for u in checks["text_height"]["evidence"]["undersized"])


def test_dimension_issues_missing_override_wrong_layer_and_expected(tmp_path: Path) -> None:
    # 1) 缺尺寸
    no_dim = _build_valid_a4(tmp_path / "no_dim.dxf", include_dims=False)
    r_no = review_dxf(no_dim)
    assert _check_map(r_no)["dimensions"]["passed"] is False

    # 2) 手动强改假尺寸（不含 <>）
    fake_dim = _build_valid_a4(tmp_path / "fake_dim.dxf", dim_override="125.0")
    r_fake = review_dxf(fake_dim)
    c_fake = _check_map(r_fake)
    assert c_fake["dimension_overrides"]["passed"] is False
    assert c_fake["dimension_overrides"]["evidence"]["overrides"][0]["text"] == "125.0"

    # 3) 含 <> 的前缀标注是关联尺寸，不能误报
    assoc_dim = _build_valid_a4(tmp_path / "assoc_dim.dxf", dim_override="%%c<>")
    r_assoc = review_dxf(assoc_dim)
    assert _check_map(r_assoc)["dimension_overrides"]["passed"] is True

    # 4) 尺寸放错图层 + 缺期望尺寸
    wrong_layer = _build_valid_a4(tmp_path / "wrong_layer.dxf", dim_layer="PART")
    r_wl = review_dxf(
        wrong_layer,
        rules={"dimension_layers": ["DIM"], "expected_dimensions_mm": [120.0, 60.0]},
    )
    c_wl = _check_map(r_wl)
    assert c_wl["dimensions"]["passed"] is False
    assert len(c_wl["dimensions"]["evidence"]["wrong_layer"]) == 2
    assert c_wl["expected_dimensions"]["passed"] is False
    assert c_wl["expected_dimensions"]["evidence"]["missing"] == [60.0]


def test_wrong_sheet_and_non_mm_units_detected(tmp_path: Path) -> None:
    dxf = _build_valid_a4(tmp_path / "a3_inch.dxf", sheet="A3", insunits=1)
    report = review_dxf(dxf, rules={"sheet_size": "A4", "orientation": "landscape"})
    checks = _check_map(report)
    assert checks["units_mm"]["passed"] is False
    assert checks["units_mm"]["evidence"]["actual"] == 1
    assert checks["sheet_frame"]["passed"] is False


def test_line_frame_and_block_attrib_title_supported(tmp_path: Path) -> None:
    """支持 4 条 LINE 画出的图框与 INSERT+ATTRIB 标题栏块。"""
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 4
    doc.layers.add("FRAME")
    doc.layers.add("TITLE")
    doc.layers.add("DIM")
    msp = doc.modelspace()

    # 4 条 LINE 组成 A4 横向图框
    pts = [(0, 0), (297, 0), (297, 210), (0, 210)]
    for i in range(4):
        msp.add_line(pts[i], pts[(i + 1) % 4], dxfattribs={"layer": "FRAME"})

    # 块定义标题栏 + ATTRIB 字段
    blk = doc.blocks.new("TITLE_BLK")
    blk.add_lwpolyline([(0, 0), (120, 0), (120, 36), (0, 36)], close=True, dxfattribs={"layer": "TITLE"})
    blk.add_attdef("DWG_NO", insert=(5, 26), dxfattribs={"layer": "TITLE", "height": 3.5})
    blk.add_attdef("PART_NAME", insert=(5, 18), dxfattribs={"layer": "TITLE", "height": 3.5})
    blk.add_attdef("SCALE", insert=(5, 10), dxfattribs={"layer": "TITLE", "height": 3.5})
    blk.add_attdef("UNIT", insert=(65, 10), dxfattribs={"layer": "TITLE", "height": 3.5})

    ref = msp.add_blockref("TITLE_BLK", insert=(177, 0), dxfattribs={"layer": "TITLE"})
    ref.add_auto_attribs({
        "DWG_NO": "图号: BLK-01",
        "PART_NAME": "名称: 法兰盘",
        "SCALE": "比例: 1:2",
        "UNIT": "单位: mm",
    })

    d = msp.add_linear_dim(base=(100, 120), p1=(50, 100), p2=(150, 100), dxfattribs={"layer": "DIM"})
    d.render()

    path = tmp_path / "block_title.dxf"
    doc.saveas(str(path))
    report = review_dxf(path, rules={"sheet_size": "A4", "expected_dimensions_mm": [100.0]})
    assert report["ok"] is True, report["issues"]


def test_cli_dxf_review_pass_and_fail(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    good = _build_valid_a4(tmp_path / "cli_good.dxf")
    out_dir = tmp_path / "cli_out"
    rc_ok = cli_main(["dxf-review", str(good), "--sheet", "A4", "--out-dir", str(out_dir), "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert rc_ok == 0
    assert payload["ok"] is True
    assert Path(payload["artifacts"]["json"]).is_file()
    assert Path(payload["artifacts"]["markdown"]).is_file()

    bad = _build_valid_a4(tmp_path / "cli_bad.dxf", include_title_box=False, title_texts=[])
    rc_fail = cli_main(["dxf-review", str(bad), "--sheet", "A4"])
    md_out = capsys.readouterr().out
    assert rc_fail == 1
    assert "FAIL" in md_out
    assert "title_block" in md_out


def test_mtext_and_dimension_overlap_detected(tmp_path: Path) -> None:
    dxf = _build_valid_a4(tmp_path / "dim_overlap.dxf")
    doc = ezdxf.readfile(str(dxf))
    msp = doc.modelspace()

    # 叠放一个与 d1 (base=(100,145)) 完全撞车的尺寸
    d_dup = msp.add_linear_dim(
        base=(100.0, 145.5),
        p1=(40.0, 128.0),
        p2=(160.0, 128.0),
        dxfattribs={"layer": "DIM"},
    )
    d_dup.render()

    # 放一条压住 d2 (base=(180,104)) 的 MTEXT
    msp.add_mtext(
        "压住尺寸的多行注释",
        dxfattribs={"layer": "PART", "char_height": 3.5, "insert": (176.0, 106.0)},
    )
    doc.saveas(str(dxf))

    report = review_dxf(dxf)
    checks = _check_map(report)
    assert report["ok"] is False
    assert checks["dimension_overlap"]["passed"] is False
    pairs = checks["dimension_overlap"]["evidence"]["pairs"]
    kinds = {(p["a_kind"], p["b_kind"]) for p in pairs}
    assert ("dimension", "dimension") in kinds
    assert ("dimension", "text") in kinds

