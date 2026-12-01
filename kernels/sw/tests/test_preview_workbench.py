"""NSA 预览台离线测试：只抓 SolidWorks 窗口；抓不到就显示预览不可用，不抓桌面。"""

from __future__ import annotations

import json
from pathlib import Path

from swkit.preview import (
    UNAVAILABLE_MESSAGE,
    choose_window,
    render_workbench_html,
    run_preview_workbench,
    write_bmp,
    write_preview_page,
)
from swkit.registry import REGISTRY


def test_registry_lists_preview_workbench_as_verified() -> None:
    entry = REGISTRY["sw_preview_workbench"]
    assert entry.status == "verified"
    assert entry.implemented is True
    assert "33.4.1" in entry.evidence
    assert "预览不可用" in entry.evidence or "预览不可用" in entry.note
    assert "CAD Studio" in entry.note


def test_choose_window_never_accepts_desktop_or_other_process() -> None:
    desktop = {
        "hwnd": 1,
        "title": "Program Manager",
        "process": r"C:\Windows\explorer.exe",
    }
    other = {
        "hwnd": 50,
        "title": "SOLIDWORKS 看起来像",
        "process": r"C:\Apps\notepad.exe",
    }
    real = {
        "hwnd": 99,
        "title": "零件1 - SOLIDWORKS 2025",
        "process": r"D:\SOLIDWORKS\SLDWORKS.exe",
    }
    chosen, reason = choose_window([desktop, other, real], desktop_hwnd=1)
    assert reason == ""
    assert chosen["hwnd"] == 99

    none, reason = choose_window([desktop, other], desktop_hwnd=1)
    assert none is None
    assert "1" in reason or "窗口" in reason


def test_workbench_shows_unavailable_without_desktop_fallback(tmp_path: Path) -> None:
    windows = [
        {"hwnd": 1, "title": "Program Manager", "process": r"C:\Windows\explorer.exe"},
        {"hwnd": 2, "title": "Chrome", "process": r"C:\Program Files\chrome.exe"},
    ]
    result = run_preview_workbench(
        str(tmp_path),
        frames=2,
        task_id="task-no-sw",
        windows=windows,
        desktop_hwnd=1,
    )
    assert result["ok"] is False
    assert result["available"] is False
    assert result["status"] == "preview_unavailable"
    assert result["message"] == UNAVAILABLE_MESSAGE
    assert result["detail"]["desktop_fallback"] is False
    assert result["checks"]["no_desktop_fallback"] is True
    assert result["checks"]["unavailable_or_frames_correct"] is True

    page = Path(result["page"])
    text = page.read_text(encoding="utf-8")
    assert UNAVAILABLE_MESSAGE in text
    assert "不抓桌面" in text
    assert "CAD Studio" in text
    assert 'role="status"' in text
    assert "<img" not in text
    assert not list(tmp_path.glob("frame_*.bmp"))

    manifest = json.loads(Path(result["detail"]["manifest"]).read_text(encoding="utf-8"))
    assert manifest["available"] is False
    assert manifest["desktop_fallback"] is False
    assert manifest["frames"] == []


def test_workbench_page_with_existing_frames_is_available(tmp_path: Path) -> None:
    frame = tmp_path / "frame_000.bmp"
    write_bmp(str(frame), 2, 2, [b"\x00\x00\xff" * 2, b"\xff\x00\x00" * 2])
    page = write_preview_page(
        str(tmp_path),
        [str(frame)],
        available=True,
        task_id="task-ok",
    )
    text = Path(page).read_text(encoding="utf-8")
    assert "frame_000.bmp" in text
    assert 'class="badge ok"' in text
    assert 'class="badge unavailable"' not in text
    assert 'role="status"' not in text


def test_render_and_write_unavailable_page_explicitly(tmp_path: Path) -> None:
    html = render_workbench_html(
        task_id="t1",
        available=False,
        frames=(),
        reason="需要且只能有一个 SOLIDWORKS 窗口，实际 0 个",
    )
    assert UNAVAILABLE_MESSAGE in html
    assert "实际 0 个" in html
    page = write_preview_page(str(tmp_path / "empty"), frames=(), available=False)
    assert UNAVAILABLE_MESSAGE in Path(page).read_text(encoding="utf-8")


def test_workbench_rejects_multiple_solidworks_windows(tmp_path: Path) -> None:
    windows = [
        {"hwnd": 10, "title": "零件1 - SOLIDWORKS", "process": r"D:\SW\SLDWORKS.exe"},
        {"hwnd": 11, "title": "装配体1 - SOLIDWORKS", "process": r"D:\SW\SLDWORKS.exe"},
    ]
    result = run_preview_workbench(
        str(tmp_path),
        task_id="task-multi",
        windows=windows,
        desktop_hwnd=1,
    )
    assert result["available"] is False
    assert result["message"] == UNAVAILABLE_MESSAGE
    assert "2" in result["reason"]
    assert result["detail"]["desktop_fallback"] is False
