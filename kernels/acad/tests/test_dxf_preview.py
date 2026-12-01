"""离线 DXF 预览测试（不打开 AutoCAD，只读源 DXF，不覆盖旧文件）。"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import ezdxf
import pytest

from acadkit.cli.main import main as cli_main
from acadkit.dxf.preview import DxfPreviewError, PNG_MAGIC, preview_dxf


def _make_sample_dxf(path: Path) -> Path:
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 4
    doc.layers.add("FRAME", color=7)
    doc.layers.add("PART", color=5)
    doc.layers.add("DIM", color=1)
    msp = doc.modelspace()
    msp.add_lwpolyline([(0, 0), (200, 0), (200, 120), (0, 120)], close=True, dxfattribs={"layer": "FRAME"})
    msp.add_lwpolyline([(30, 25), (150, 25), (150, 95), (30, 95)], close=True, dxfattribs={"layer": "PART"})
    msp.add_circle((90, 60), 18.0, dxfattribs={"layer": "PART"})
    msp.add_text("安装板 A4", dxfattribs={"layer": "FRAME", "height": 5.0, "insert": (140, 8)})
    dim = msp.add_linear_dim(base=(90, 108), p1=(30, 95), p2=(150, 95), dxfattribs={"layer": "DIM"})
    dim.render()
    doc.saveas(str(path))
    return path


def test_png_and_svg_preview_readonly_and_non_blank(tmp_path: Path) -> None:
    dxf = _make_sample_dxf(tmp_path / "part.dxf")
    orig_sha = hashlib.sha256(dxf.read_bytes()).hexdigest()

    png_out = tmp_path / "part_preview.png"
    res_png = preview_dxf(dxf, png_out)
    assert res_png["ok"] is True
    assert res_png["status"] == "ok"
    assert res_png["warnings"] == []
    assert res_png["source"]["unchanged"] is True
    assert res_png["source"]["sha256_before"] == orig_sha
    assert res_png["source"]["sha256_after"] == orig_sha
    assert png_out.read_bytes().startswith(PNG_MAGIC)
    assert res_png["output"]["width_px"] > 100
    assert res_png["output"]["height_px"] > 100
    assert res_png["output"]["non_blank"] is True
    assert res_png["output"]["pixel_std"] >= 1.5

    svg_out = tmp_path / "part_preview.svg"
    res_svg = preview_dxf(dxf, svg_out)
    assert res_svg["ok"] is True
    assert res_svg["output"]["format"] == "svg"
    assert res_svg["output"]["non_blank"] is True
    assert "<svg" in svg_out.read_text(encoding="utf-8")


def test_unrenderable_and_missing_block_entities_logged_as_warnings(tmp_path: Path) -> None:
    dxf = tmp_path / "mixed.dxf"
    doc = ezdxf.new("R2000")
    doc.header["$INSUNITS"] = 4
    doc.layers.add("PART", color=5)
    msp = doc.modelspace()
    msp.add_lwpolyline([(0, 0), (160, 0), (160, 100), (0, 100)], close=True, dxfattribs={"layer": "PART"})
    msp.add_circle((80, 50), 20.0, dxfattribs={"layer": "PART"})
    solid = msp.add_3dsolid(dxfattribs={"layer": "PART"})
    solid.sat = "700 0 1 0\nEnd-of-ACIS-data\n"
    msp.add_xline((0, 0), (1, 1), dxfattribs={"layer": "PART"})
    msp.add_blockref("NON_EXISTENT_BLOCK", insert=(10, 10), dxfattribs={"layer": "PART"})
    doc.saveas(str(dxf))

    out = tmp_path / "mixed.png"
    res = preview_dxf(dxf, out)
    assert res["ok"] is True
    assert res["status"] == "ok_with_warnings"
    assert res["output"]["non_blank"] is True
    assert res["stats"]["rendered_entities"] >= 2
    assert res["stats"]["skipped_entities"] == 3
    warn_types = {w["type"] for w in res["warnings"]}
    assert {"3DSOLID", "XLINE", "INSERT"} <= warn_types
    assert all(w["handle"] and w["reason"] for w in res["warnings"])


def test_nan_coordinate_entity_skipped_with_warning(tmp_path: Path) -> None:
    dxf = _make_sample_dxf(tmp_path / "nan_ent.dxf")
    doc = ezdxf.readfile(str(dxf))
    msp = doc.modelspace()
    msp.add_line((float("nan"), 0.0), (50.0, 50.0), dxfattribs={"layer": "PART"})
    doc.saveas(str(dxf))

    res = preview_dxf(dxf, tmp_path / "nan_ent.png")
    assert res["ok"] is True
    assert res["status"] == "ok_with_warnings"
    assert res["output"]["non_blank"] is True
    assert any("NaN" in w["reason"] or "非有限" in w["reason"] for w in res["warnings"])


def test_unknown_raw_entity_and_nan_coord_warned_without_crashing(tmp_path: Path) -> None:
    dxf = _make_sample_dxf(tmp_path / "unknown_ent.dxf")
    raw = dxf.read_text(encoding="utf-8")
    # 在 ENTITIES 段末注入一个 ezdxf 不认识的自定义实体（句柄 9999）
    injected = raw.replace(
        "  0\nENDSEC\n  0\nSECTION\n  2\nOBJECTS",
        "  0\nMY_CUSTOM_BLOB\n  5\n9999\n  8\nPART\n  0\nENDSEC\n  0\nSECTION\n  2\nOBJECTS",
        1,
    )
    assert injected != raw
    dxf.write_text(injected, encoding="utf-8")

    res = preview_dxf(dxf, tmp_path / "unknown_ent.png")
    assert res["ok"] is True
    assert res["status"] == "ok_with_warnings"
    assert any(w["type"] == "MY_CUSTOM_BLOB" and w["handle"] == "9999" for w in res["warnings"])
    assert res["output"]["non_blank"] is True


def test_never_overwrites_existing_output(tmp_path: Path) -> None:
    dxf = _make_sample_dxf(tmp_path / "safe.dxf")
    existing = tmp_path / "preview.png"
    sentinel = b"EXISTING-OLD-PREVIEW-BYTES"
    existing.write_bytes(sentinel)
    sentinel_sha = hashlib.sha256(sentinel).hexdigest()

    # 默认 on_exists="rename"：旧文件保持不动，新图写到 preview_1.png
    r1 = preview_dxf(dxf, existing)
    assert r1["ok"] is True
    assert existing.read_bytes() == sentinel
    assert hashlib.sha256(existing.read_bytes()).hexdigest() == sentinel_sha
    p1 = Path(r1["output"]["path"])
    assert p1.name == "preview_1.png"
    assert r1["output"]["preserved_existing"] is True
    assert p1.read_bytes().startswith(PNG_MAGIC)

    # 再跑一次写到 preview_2.png，前两个文件都不被覆盖
    p1_sha = hashlib.sha256(p1.read_bytes()).hexdigest()
    r2 = preview_dxf(dxf, existing)
    p2 = Path(r2["output"]["path"])
    assert p2.name == "preview_2.png"
    assert existing.read_bytes() == sentinel
    assert hashlib.sha256(p1.read_bytes()).hexdigest() == p1_sha

    # on_exists="error"：直接拒绝并保持旧文件完好
    with pytest.raises(FileExistsError):
        preview_dxf(dxf, existing, on_exists="error")
    assert existing.read_bytes() == sentinel


def test_corrupted_non_dxf_raises_and_leaves_no_output(tmp_path: Path) -> None:
    bad = tmp_path / "garbage.dxf"
    bad.write_bytes(b"\x00\x01\x02not a valid dxf file at all\xff\xfe")
    out = tmp_path / "should_not_exist.png"
    with pytest.raises(DxfPreviewError):
        preview_dxf(bad, out)
    assert not out.exists()


def test_cli_dxf_preview_works_and_preserves_old_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    dxf = _make_sample_dxf(tmp_path / "cli.dxf")
    out = tmp_path / "cli_preview.png"
    out.write_bytes(b"OLD")

    rc = cli_main(["dxf-preview", str(dxf), str(out), "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert rc == 0
    assert payload["ok"] is True
    assert out.read_bytes() == b"OLD"
    assert Path(payload["output"]["path"]).name == "cli_preview_1.png"
    assert Path(payload["output"]["path"]).read_bytes().startswith(PNG_MAGIC)
