"""NSA 预览台：任务执行时只抓 SolidWorks 窗口。

铁律：
* 只认 `SLDWORKS.exe` 且标题含 SOLIDWORKS/SLDWORKS 的唯一顶层窗口；
* 桌面 HWND、其他进程、零个或多于一个窗口一律拒绝，绝不回退抓桌面；
* 抓不到时本地预览台页面明确显示「预览不可用」，不伪造画面；
* 不依赖、不打包对方 CAD Studio / Tauri 安装包。
"""

from __future__ import annotations

import html
import json
import os
import struct
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

UNAVAILABLE_MESSAGE = "预览不可用"

__all__ = [
    "UNAVAILABLE_MESSAGE",
    "burst",
    "capture_solidworks",
    "choose_window",
    "render_workbench_html",
    "run_preview_workbench",
    "write_bmp",
    "write_preview_page",
]


def choose_window(windows: Iterable[Dict[str, Any]], desktop_hwnd: int = 0) -> Tuple[Optional[Dict[str, Any]], str]:
    hits = []
    for item in windows:
        hwnd = int(item.get("hwnd") or 0)
        process = os.path.basename(str(item.get("process") or "")).lower()
        title = str(item.get("title") or "").upper()
        if hwnd <= 0 or hwnd == int(desktop_hwnd):
            continue
        if process != "sldworks.exe":
            continue
        if "SOLIDWORKS" not in title and "SLDWORKS" not in title:
            continue
        hits.append(item)
    if len(hits) != 1:
        return None, "需要且只能有一个 SOLIDWORKS 窗口，实际 %d 个" % len(hits)
    return hits[0], ""


def write_bmp(path: str, width: int, height: int, bgr_rows: Sequence[bytes]) -> None:
    if width <= 0 or height <= 0 or len(bgr_rows) != height:
        raise ValueError("位图尺寸不对")
    row_stride = (width * 3 + 3) & ~3
    pixels = bytearray()
    for row in reversed(bgr_rows):
        if len(row) != width * 3:
            raise ValueError("行宽不对")
        pixels.extend(row)
        pixels.extend(b"\x00" * (row_stride - width * 3))
    header = struct.pack("<2sIHHI", b"BM", 54 + len(pixels), 0, 0, 54)
    info = struct.pack("<IiiHHIIiiII", 40, width, height, 1, 24, 0, len(pixels), 0, 0, 0, 0)
    with open(path, "wb") as handle:
        handle.write(header + info + pixels)


def _windows_from_desktop() -> Tuple[List[Dict[str, Any]], int]:
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    desktop = int(user32.GetDesktopWindow())
    rows: List[Dict[str, Any]] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        process = ""
        access = 0x1000  # PROCESS_QUERY_LIMITED_INFORMATION
        handle = kernel32.OpenProcess(access, False, pid.value)
        if handle:
            name = ctypes.create_unicode_buffer(260)
            size = wintypes.DWORD(260)
            if kernel32.QueryFullProcessImageNameW(handle, 0, name, ctypes.byref(size)):
                process = name.value
            kernel32.CloseHandle(handle)
        rows.append({"hwnd": int(hwnd), "title": buf.value, "process": process})
        return True

    user32.EnumWindows(visit, 0)
    return rows, desktop


def capture_solidworks(path: str, windows: Optional[Iterable[Dict[str, Any]]] = None,
                       desktop_hwnd: int = 0) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "ok": False, "tool": "sw_preview_frame", "api": "PrintWindow",
        "status": "unverified", "detail": {}, "checks": {},
    }
    if windows is None:
        windows, desktop_hwnd = _windows_from_desktop()
    chosen, reason = choose_window(windows, desktop_hwnd)
    if chosen is None:
        out["detail"]["error"] = reason
        out["checks"] = {"one_solidworks_window": False, "not_desktop": True}
        return out
    hwnd = int(chosen["hwnd"])
    out["detail"]["hwnd"] = hwnd
    out["detail"]["title"] = chosen.get("title")
    try:
        width, height = _print_window(hwnd, path)
    except Exception as exc:  # noqa: BLE001
        out["detail"]["error"] = "%s: %s" % (type(exc).__name__, exc)
        out["checks"] = {"one_solidworks_window": True, "bmp_written": False}
        return out
    magic = b""
    size = 0
    if os.path.isfile(path):
        size = os.path.getsize(path)
        with open(path, "rb") as handle:
            magic = handle.read(2)
    checks = {
        "one_solidworks_window": True,
        "not_desktop": hwnd != int(desktop_hwnd) and hwnd > 0,
        "bmp_written": magic == b"BM" and size > 54 and width > 1 and height > 1,
    }
    out["checks"] = checks
    out["detail"].update({"width": width, "height": height, "bytes": size})
    out["ok"] = all(checks.values())
    return out


def burst(directory: str, frames: int = 3, windows: Optional[Iterable[Dict[str, Any]]] = None,
          desktop_hwnd: int = 0) -> Dict[str, Any]:
    if frames < 1:
        raise ValueError("帧数至少为 1")
    os.makedirs(directory, exist_ok=True)
    rows = []
    for index in range(frames):
        path = os.path.join(directory, "frame_%03d.bmp" % index)
        rows.append(capture_solidworks(path, windows=windows, desktop_hwnd=desktop_hwnd))
    return {
        "ok": all(item["ok"] for item in rows),
        "tool": "sw_preview_burst",
        "frames": rows,
        "checks": {"every_frame_ok": all(item["ok"] for item in rows)},
    }


def render_workbench_html(
    *,
    task_id: str = "",
    available: bool,
    frames: Sequence[str] = (),
    reason: str = "",
    capture_attempts: Optional[Sequence[Dict[str, Any]]] = None,
) -> str:
    """生成本地预览台 HTML。抓不到窗口时固定显示「预览不可用」，不嵌入桌面截图。"""
    safe_task = html.escape(task_id or "local-task")
    status_text = "可用" if available and frames else UNAVAILABLE_MESSAGE
    status_class = "ok" if available and frames else "unavailable"
    reason_text = html.escape(reason or ("未抓到可用的 SolidWorks 窗口" if not frames else ""))

    if available and frames:
        body_imgs = "\n".join(
            '<figure class="frame"><img src="%s" alt="SolidWorks 窗口帧 %d">'
            "<figcaption>%s</figcaption></figure>"
            % (html.escape(os.path.basename(name)), idx + 1, html.escape(os.path.basename(name)))
            for idx, name in enumerate(frames)
        )
        body = '<section class="frames" aria-label="SolidWorks 窗口预览">\n%s\n</section>' % body_imgs
    else:
        body = (
            '<section class="unavailable" role="status" aria-live="polite">'
            "<strong>%s</strong>"
            "<p>本预览台只抓 SolidWorks 窗口，不抓桌面。"
            "%s</p></section>"
            % (
                UNAVAILABLE_MESSAGE,
                ("原因：%s" % reason_text) if reason_text else "",
            )
        )

    attempt_rows = ""
    if capture_attempts:
        lis = []
        for i, row in enumerate(capture_attempts):
            ok = bool(row.get("ok"))
            detail = row.get("detail") or {}
            err = detail.get("error") or row.get("error") or ""
            title = detail.get("title") or ""
            lis.append(
                "<li data-ok=\"%s\">帧 %d：%s%s%s</li>"
                % (
                    "true" if ok else "false",
                    i + 1,
                    "成功" if ok else "失败",
                    (" · %s" % html.escape(str(title))) if title else "",
                    (" · %s" % html.escape(str(err))) if err else "",
                )
            )
        attempt_rows = (
            '<section class="attempts"><h2>抓取记录</h2><ul>%s</ul></section>'
            % "".join(lis)
        )

    # 样式里的 % 必须写成 %%，避免与 printf 格式冲突
    return (
        "<!DOCTYPE html>\n"
        '<html lang="zh-CN"><head><meta charset="utf-8">'
        "<title>NSA 预览台 · %s</title>"
        "<style>"
        "body{font-family:Segoe UI,Microsoft YaHei,sans-serif;margin:24px;background:#f5f6f8;color:#1f2430;}"
        "header{display:flex;justify-content:space-between;align-items:baseline;gap:16px;}"
        "h1{font-size:20px;margin:0 0 8px;}"
        ".badge{display:inline-block;padding:4px 10px;border-radius:999px;font-size:13px;}"
        ".badge.ok{background:#d8f5e2;color:#146c2e;}"
        ".badge.unavailable{background:#fde2e1;color:#8a1f17;}"
        ".meta{color:#5b6472;font-size:13px;margin-bottom:20px;}"
        ".frames{display:grid;gap:16px;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));}"
        "figure{margin:0;background:#fff;border:1px solid #d7dbe3;border-radius:8px;padding:10px;}"
        "img{max-width:100%%;height:auto;display:block;background:#111;}"
        "figcaption{margin-top:8px;font-size:12px;color:#5b6472;}"
        ".unavailable{background:#fff;border:1px dashed #c9ced6;border-radius:8px;padding:28px;text-align:center;}"
        ".unavailable strong{display:block;font-size:22px;margin-bottom:8px;}"
        ".attempts{margin-top:24px;background:#fff;border:1px solid #d7dbe3;border-radius:8px;padding:12px 16px;}"
        ".attempts h2{font-size:14px;margin:0 0 8px;}"
        ".attempts li[data-ok=false]{color:#8a1f17;}"
        ".note{margin-top:18px;font-size:12px;color:#5b6472;}"
        "</style></head><body>"
        "<header><div><h1>NSA 预览台</h1>"
        '<p class="meta">任务：%s · 只抓 SLDWORKS.exe 窗口，不抓桌面，不依赖 CAD Studio</p></div>'
        '<span class="badge %s">%s</span></header>\n'
        "%s\n%s\n"
        '<p class="note">预览失败不影响建模结果；抓不到窗口时保持「%s」，不会改抓桌面。</p>'
        "</body></html>\n"
    ) % (
        safe_task,
        safe_task,
        status_class,
        status_text,
        body,
        attempt_rows,
        UNAVAILABLE_MESSAGE,
    )


def write_preview_page(
    directory: str,
    frames: Iterable[str] = (),
    *,
    available: Optional[bool] = None,
    reason: str = "",
    task_id: str = "",
    capture_attempts: Optional[Sequence[Dict[str, Any]]] = None,
    filename: str = "index.html",
) -> str:
    """把预览台写成本地 HTML。frames 为空或 available=False 时显示「预览不可用」。"""
    basenames = [os.path.basename(str(frame)) for frame in frames if str(frame).strip()]
    if available is False or not basenames:
        is_available = False
        show_frames: Sequence[str] = ()
    else:
        is_available = True
        show_frames = basenames
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, filename)
    page = render_workbench_html(
        task_id=task_id,
        available=is_available,
        frames=show_frames,
        reason=reason,
        capture_attempts=capture_attempts,
    )
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(page)
    return path


def run_preview_workbench(
    directory: str,
    *,
    frames: int = 1,
    task_id: str = "",
    windows: Optional[Iterable[Dict[str, Any]]] = None,
    desktop_hwnd: int = 0,
) -> Dict[str, Any]:
    """任务态预览台：只抓 SolidWorks 窗口；失败则写出「预览不可用」页面，不抓桌面。"""
    if frames < 1:
        raise ValueError("帧数至少为 1")
    os.makedirs(directory, exist_ok=True)

    # 若调用方未注入窗口列表，再枚举；但永远先过 choose_window，禁止桌面回退。
    enumerated = False
    window_list: Optional[List[Dict[str, Any]]]
    desk = int(desktop_hwnd)
    if windows is None:
        window_list, desk = _windows_from_desktop()
        enumerated = True
    else:
        window_list = list(windows)

    chosen, reason = choose_window(window_list, desk)
    attempts: List[Dict[str, Any]] = []
    saved_frames: List[str] = []

    if chosen is None:
        # 明确不抓桌面：连 PrintWindow 都不调用
        attempt = {"ok": False, "detail": {"error": reason, "desktop_fallback": False}}
        page = write_preview_page(
            directory,
            frames=(),
            available=False,
            reason=reason,
            task_id=task_id,
            capture_attempts=[attempt],
        )
        page_text = open(page, encoding="utf-8").read()
        manifest = os.path.join(directory, "preview_manifest.json")
        with open(manifest, "w", encoding="utf-8", newline="\n") as handle:
            json.dump({
                "available": False,
                "message": UNAVAILABLE_MESSAGE,
                "reason": reason,
                "page": page,
                "frames": [],
                "desktop_fallback": False,
                "task_id": task_id,
            }, handle, ensure_ascii=False, indent=2)
        checks = {
            "one_solidworks_window": False,
            "not_desktop": True,
            "no_desktop_fallback": True,
            "unavailable_or_frames_correct": UNAVAILABLE_MESSAGE in page_text,
            "page_written": os.path.isfile(page),
        }
        return {
            "ok": False,
            "tool": "sw_preview_workbench",
            "status": "preview_unavailable",
            "available": False,
            "message": UNAVAILABLE_MESSAGE,
            "reason": reason,
            "page": page,
            "frames": [],
            "capture_attempts": [attempt],
            "detail": {
                "task_id": task_id,
                "enumerated_windows": enumerated,
                "desktop_hwnd": desk,
                "window_count": len(window_list),
                "desktop_fallback": False,
                "manifest": manifest,
            },
            "checks": checks,
        }

    # 有唯一 SolidWorks 窗口时再逐帧抓取；每一帧仍单独过滤，失败不改抓桌面。
    for index in range(frames):
        path = os.path.join(directory, "frame_%03d.bmp" % index)
        row = capture_solidworks(path, windows=window_list, desktop_hwnd=desk)
        attempts.append(row)
        if row.get("ok"):
            saved_frames.append(path)

    available = len(saved_frames) > 0
    fail_reason = ""
    if not available:
        fail_reason = (attempts[-1].get("detail") or {}).get("error") or reason or "窗口抓取失败"
    page = write_preview_page(
        directory,
        frames=saved_frames,
        available=available,
        reason=fail_reason,
        task_id=task_id,
        capture_attempts=attempts,
    )
    page_text = open(page, encoding="utf-8").read()
    if available:
        unavailable_ok = (
            'class="badge unavailable"' not in page_text
            and 'role="status"' not in page_text
            and all(os.path.basename(f) in page_text for f in saved_frames)
        )
    else:
        unavailable_ok = UNAVAILABLE_MESSAGE in page_text

    checks = {
        "one_solidworks_window": True,
        "not_desktop": int(chosen["hwnd"]) != desk and int(chosen["hwnd"]) > 0,
        "no_desktop_fallback": True,
        "frames_written": available,
        "unavailable_or_frames_correct": unavailable_ok,
        "page_written": os.path.isfile(page),
    }
    result = {
        "ok": available and all(checks.values()),
        "tool": "sw_preview_workbench",
        "status": "ok" if available else "preview_unavailable",
        "available": available,
        "message": "可用" if available else UNAVAILABLE_MESSAGE,
        "reason": fail_reason,
        "page": page,
        "frames": saved_frames,
        "capture_attempts": attempts,
        "detail": {
            "task_id": task_id,
            "hwnd": int(chosen["hwnd"]),
            "title": chosen.get("title"),
            "enumerated_windows": enumerated,
            "desktop_hwnd": desk,
            "desktop_fallback": False,
        },
        "checks": checks,
    }
    manifest = os.path.join(directory, "preview_manifest.json")
    with open(manifest, "w", encoding="utf-8", newline="\n") as handle:
        json.dump({
            "available": available,
            "message": result["message"],
            "reason": fail_reason,
            "page": page,
            "frames": [os.path.basename(f) for f in saved_frames],
            "desktop_fallback": False,
            "task_id": task_id,
        }, handle, ensure_ascii=False, indent=2)
    result["detail"]["manifest"] = manifest
    return result


def _print_window(hwnd: int, path: str) -> Tuple[int, int]:
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32
    rect = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        raise RuntimeError("GetWindowRect 失败")
    width, height = rect.right - rect.left, rect.bottom - rect.top
    if width < 2 or height < 2:
        raise RuntimeError("窗口面积太小")
    hdc = user32.GetDC(hwnd)
    mem = gdi32.CreateCompatibleDC(hdc)
    bitmap = gdi32.CreateCompatibleBitmap(hdc, width, height)
    gdi32.SelectObject(mem, bitmap)
    printed = user32.PrintWindow(hwnd, mem, 2)
    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [
            ("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32), ("biHeight", ctypes.c_int32),
            ("biPlanes", ctypes.c_uint16), ("biBitCount", ctypes.c_uint16),
            ("biCompression", ctypes.c_uint32), ("biSizeImage", ctypes.c_uint32),
            ("biXPelsPerMeter", ctypes.c_int32), ("biYPelsPerMeter", ctypes.c_int32),
            ("biClrUsed", ctypes.c_uint32), ("biClrImportant", ctypes.c_uint32),
        ]

    class BITMAPINFO(ctypes.Structure):
        _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", ctypes.c_uint32 * 3)]

    info = BITMAPINFO()
    info.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    info.bmiHeader.biWidth = width
    info.bmiHeader.biHeight = -height
    info.bmiHeader.biPlanes = 1
    info.bmiHeader.biBitCount = 32
    info.bmiHeader.biCompression = 0
    raw = ctypes.create_string_buffer(width * height * 4)
    gdi32.GetDIBits(mem, bitmap, 0, height, raw, ctypes.byref(info), 0)
    rows = []
    for y in range(height):
        start = y * width * 4
        bgra = raw.raw[start:start + width * 4]
        row = bytearray()
        for i in range(width):
            row.extend(bgra[i * 4:i * 4 + 3])
        rows.append(bytes(row))
    write_bmp(path, width, height, rows)
    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(mem)
    user32.ReleaseDC(hwnd, hdc)
    if not printed:
        raise RuntimeError("PrintWindow 失败")
    return width, height
