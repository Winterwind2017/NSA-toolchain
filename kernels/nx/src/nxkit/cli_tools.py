# -*- coding: utf-8 -*-
"""原生 NX CLI 快速通道（无需启动完整 NX 会话即可执行部件检查、干涉分析、STEP242/214、DXF/DWG、批量网格等）。

所有子进程强制 `stdin=subprocess.DEVNULL`（防 `massprop.exe` 等工具等待 stdin 挂死），
带严格超时、环境变量补全与结构化输出解析。
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import time
from typing import Any

from . import session


CLI_BINARIES: dict[str, str] = {
    "ug_inspect": "ug_inspect.exe",
    "ug_check_part": "ug_check_part.exe",
    "ug_clearance": "ug_clearance.exe",
    "step242": "step242.exe",
    "step214": "step214ug.exe",
    "dxfdwg": "dxfdwg.exe",
    "batchmesher": "ugnx_batchmesher_v3.exe",
    "preview_gen": "PartModelViewImagePreviewGenerator.exe",
}


def nx_base_dir() -> str:
    return os.environ.get("UGII_BASE_DIR") or session.DEFAULT_BASE_DIR


def binary_path(name: str) -> str:
    key = str(name).strip().lower()
    if key not in CLI_BINARIES:
        raise ValueError("Unknown NX CLI tool: %r (choices: %s)" % (name, ", ".join(sorted(CLI_BINARIES))))
    return os.path.join(nx_base_dir(), "NXBIN", CLI_BINARIES[key])


def available_tools() -> dict[str, dict[str, Any]]:
    out = {}
    for k in sorted(CLI_BINARIES):
        p = binary_path(k)
        out[k] = {"path": p, "exists": os.path.isfile(p)}
    return out


def _run_cli(exe: str, args: list[str], cwd: str | None = None, timeout: float = 120.0) -> dict[str, Any]:
    if not os.path.isfile(exe):
        raise FileNotFoundError("NX CLI executable not found: %s" % exe)
    env = dict(os.environ)
    env.setdefault("UGII_BASE_DIR", nx_base_dir())
    t0 = time.time()
    proc = subprocess.run(
        [exe] + list(args),
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    return {
        "exe": exe,
        "args": args,
        "returncode": proc.returncode,
        "seconds": round(time.time() - t0, 3),
        "stdout": proc.stdout or "",
        "stderr": proc.stderr or "",
    }


def inspect_part(part_path: str, timeout: float = 60.0) -> dict[str, Any]:
    """用 ug_inspect.exe 免启动 NX 毫秒级读取 .prt 版本/单位/组件引用/特征元数据。"""
    p = os.path.abspath(part_path)
    if not os.path.isfile(p):
        raise FileNotFoundError(p)
    r = _run_cli(binary_path("ug_inspect"), ["-occ", p], timeout=timeout)
    text = (r["stdout"] + "\n" + r["stderr"]).strip()
    release_m = re.search(r"(?:NX|Release|Version)\s*[:=]?\s*([A-Za-z0-9._-]+)", text, re.I)
    units_m = re.search(r"(Millimeters|Inches|Metric|English)", text, re.I)
    return {
        "ok": r["returncode"] == 0,
        "part_path": p,
        "seconds": r["seconds"],
        "returncode": r["returncode"],
        "release": release_m.group(1) if release_m else None,
        "units": units_m.group(1) if units_m else None,
        "output_lines": len(text.splitlines()),
        "stdout_head": text[:1500],
    }


def _needs_ascii_relay(path: str) -> bool:
    return (not path.isascii()) or (" " in path)


def check_part(part_path: str, checker: str = "%mqc_check_tiny_object", timeout: float = 120.0) -> dict[str, Any]:
    """用 ug_check_part.exe 对 .prt 执行原生 Check-Mate 完整性校验（自动兼容中文/空格路径）。"""
    p = os.path.abspath(part_path)
    if not os.path.isfile(p):
        raise FileNotFoundError(p)
    relay = None
    in_eff = p
    try:
        if _needs_ascii_relay(p):
            relay = tempfile.mkdtemp(prefix="nxkit_chk_")
            in_eff = os.path.join(relay, "check_part.prt")
            shutil.copy2(p, in_eff)
        args = ["-checker", str(checker), in_eff] if checker else [in_eff]
        r = _run_cli(binary_path("ug_check_part"), args, timeout=timeout)
    finally:
        if relay:
            shutil.rmtree(relay, ignore_errors=True)
    combined = (r["stdout"] + "\n" + r["stderr"]).strip()
    has_err = bool(re.search(r"Error:\s*", combined, re.I))
    return {
        "ok": r["returncode"] == 0 and not has_err,
        "part_path": p,
        "checker": checker,
        "seconds": r["seconds"],
        "returncode": r["returncode"],
        "stdout_tail": combined[-1500:],
    }


def export_step242(part_path: str, out_step: str, timeout: float = 180.0) -> dict[str, Any]:
    """用 step242.exe 原生转换器导出 STEP AP242（使用 ugstep242.def + 纯 ASCII 中转兼容中文/空格路径）。"""
    src = os.path.abspath(part_path)
    dst = os.path.abspath(out_step)
    if not os.path.isfile(src):
        raise FileNotFoundError(src)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.exists(dst):
        os.remove(dst)
    def_file = os.path.join(nx_base_dir(), "TRANSLATORS", "step242", "ugstep242.def")
    relay = None
    in_eff, out_eff = src, dst
    try:
        if _needs_ascii_relay(src) or _needs_ascii_relay(dst):
            relay = tempfile.mkdtemp(prefix="nxkit_s242_")
            in_eff = os.path.join(relay, "in_part.prt")
            out_eff = os.path.join(relay, "out_part.stp")
            shutil.copy2(src, in_eff)
        args = ["i=" + in_eff, "o=" + out_eff]
        if os.path.isfile(def_file):
            args.append("d=" + def_file)
        r = _run_cli(binary_path("step242"), args, cwd=os.path.dirname(out_eff), timeout=timeout)
        if relay and os.path.isfile(out_eff):
            shutil.move(out_eff, dst)
    finally:
        if relay:
            shutil.rmtree(relay, ignore_errors=True)
    exists = os.path.isfile(dst)
    text = open(dst, "r", encoding="latin-1", errors="ignore").read() if exists else ""
    size = os.path.getsize(dst) if exists else 0
    return {
        "ok": exists and size > 4000 and "ISO-10303-21" in text[:1024] and "MANIFOLD_SOLID_BREP" in text,
        "part_path": src,
        "output_path": dst,
        "bytes": size,
        "is_ap242": ("AP242" in text[:4096].upper()) or ("MANAGED_MODEL_BASED_3D_ENGINEERING" in text[:4096].upper()),
        "has_brep": ("MANIFOLD_SOLID_BREP" in text) and ("ADVANCED_FACE" in text),
        "seconds": r["seconds"],
        "returncode": r["returncode"],
        "stdout_tail": (r["stdout"] + "\n" + r["stderr"]).strip()[-800:],
    }


def clearance_cli(asm_path: str, out_report: str | None = None, timeout: float = 180.0) -> dict[str, Any]:
    """用 ug_clearance.exe 离线批量执行装配干涉检查。"""
    src = os.path.abspath(asm_path)
    if not os.path.isfile(src):
        raise FileNotFoundError(src)
    args = ["-part=" + src]
    if out_report:
        os.makedirs(os.path.dirname(os.path.abspath(out_report)), exist_ok=True)
        args.append("-out=" + os.path.abspath(out_report))
    r = _run_cli(binary_path("ug_clearance"), args, cwd=os.path.dirname(src), timeout=timeout)
    combined = (r["stdout"] + "\n" + r["stderr"]).strip()
    return {
        "ok": r["returncode"] == 0,
        "part_path": src,
        "seconds": r["seconds"],
        "returncode": r["returncode"],
        "report_path": out_report,
        "stdout_tail": combined[-1500:],
    }


def run_tool(tool_name: str, params: dict[str, Any]) -> dict[str, Any]:
    name = str(tool_name).strip().lower()
    if name == "available":
        return {"ok": True, "tools": available_tools()}
    if name == "ug_inspect":
        return inspect_part(params["part_path"], timeout=float(params.get("timeout", 60.0)))
    if name == "ug_check_part":
        return check_part(
            params["part_path"],
            checker=str(params.get("checker", "%mqc_check_tiny_object")),
            timeout=float(params.get("timeout", 120.0)),
        )
    if name == "step242":
        return export_step242(params["part_path"], params["output_path"], timeout=float(params.get("timeout", 180.0)))
    if name == "ug_clearance":
        return clearance_cli(params["part_path"], params.get("output_report"), timeout=float(params.get("timeout", 180.0)))
    raise ValueError("Unsupported cli tool action: %r" % tool_name)
