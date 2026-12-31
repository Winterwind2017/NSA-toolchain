# -*- coding: utf-8 -*-
"""管理 .NET NXOpen.UF 桥接器（编译 NxUfBridge.cs 并经 run_dotnet_nxopen.exe 执行）。

解锁 Python 无法直接调用的 4,300 个经典 C UFUN API（UFClone 装配打包克隆、UFModl、
UFObj、UFDrf、UFClear 等），零第三方 NuGet 依赖，仅用 Windows 自带 .NET 4.x csc.exe 编译。
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
import uuid
from typing import Any

from . import session


DEFAULT_CSC = r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"


def nx_base_dir() -> str:
    return os.environ.get("UGII_BASE_DIR") or session.DEFAULT_BASE_DIR


def run_dotnet_path() -> str:
    return os.path.join(nx_base_dir(), "NXBIN", "run_dotnet_nxopen.exe")


def managed_dir() -> str:
    return os.path.join(nx_base_dir(), "NXBIN", "managed")


def bridge_source_path() -> str:
    # kernels/nx/src/nxkit/dotnet_uf.py -> kernels/nx/dotnet/NxUfBridge.cs
    pkg_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(pkg_root, "dotnet", "NxUfBridge.cs")


def bridge_dll_path() -> str:
    pkg_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    build_dir = os.path.join(pkg_root, "dotnet", "build")
    os.makedirs(build_dir, exist_ok=True)
    return os.path.join(build_dir, "NxUfBridge.exe")


def available() -> tuple[bool, str]:
    exe = run_dotnet_path()
    if not os.path.isfile(exe):
        return False, "run_dotnet_nxopen.exe not found: %s" % exe
    if not os.path.isfile(DEFAULT_CSC):
        return False, "csc.exe not found: %s" % DEFAULT_CSC
    if not os.path.isfile(bridge_source_path()):
        return False, "NxUfBridge.cs not found: %s" % bridge_source_path()
    return True, exe


def ensure_compiled(force: bool = False) -> str:
    ok, why = available()
    if not ok:
        raise RuntimeError(why)
    src = bridge_source_path()
    dll = bridge_dll_path()
    if not force and os.path.isfile(dll) and os.path.getmtime(dll) >= os.path.getmtime(src):
        return dll

    mdir = managed_dir()
    refs = [
        os.path.join(mdir, "NXOpen.dll"),
        os.path.join(mdir, "NXOpen.UF.dll"),
        os.path.join(mdir, "NXOpen.Utilities.dll"),
        "System.Web.Extensions.dll",
    ]
    cmd = [DEFAULT_CSC, "/nologo", "/target:exe", "/platform:x64", "/optimize+", "/out:" + dll]
    for r in refs:
        cmd.append("/reference:" + r)
    cmd.append(src)

    proc = subprocess.run(
        cmd,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="mbcs" if os.name == "nt" else "utf-8",
        errors="replace",
        timeout=60,
    )
    if proc.returncode != 0 or not os.path.isfile(dll):
        raise RuntimeError(
            "Failed to compile NxUfBridge.cs (rc=%d):\n%s\n%s"
            % (proc.returncode, proc.stdout, proc.stderr)
        )
    return dll


def run_uf(op: str, params: dict[str, Any] | None = None, timeout: float = 180.0) -> dict[str, Any]:
    """经 run_dotnet_nxopen.exe 调用 .NET UF 桥接器并返回结构化结果。"""
    dll = ensure_compiled()
    run_exe = run_dotnet_path()
    tag = uuid.uuid4().hex[:10]
    tmp_dir = tempfile.mkdtemp(prefix="nxkit_uf_")
    req_path = os.path.join(tmp_dir, "req_%s.json" % tag)
    resp_path = os.path.join(tmp_dir, "resp_%s.json" % tag)

    with open(req_path, "w", encoding="utf-8") as fh:
        json.dump({"op": op, "params": params or {}}, fh, ensure_ascii=False, indent=2)

    env = dict(os.environ)
    env.setdefault("UGII_BASE_DIR", nx_base_dir())
    t0 = time.time()
    proc = subprocess.run(
        [run_exe, dll, req_path, resp_path],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="mbcs" if os.name == "nt" else "utf-8",
        errors="replace",
        timeout=timeout,
        env=env,
    )
    elapsed = round(time.time() - t0, 2)
    if not os.path.isfile(resp_path):
        raise RuntimeError(
            "run_dotnet_nxopen produced no response (rc=%d, %.1fs): %s"
            % (proc.returncode, elapsed, (proc.stderr or proc.stdout)[-800:])
        )
    resp = json.loads(open(resp_path, encoding="utf-8").read())
    resp["seconds"] = elapsed
    resp["returncode"] = proc.returncode
    if not resp.get("ok"):
        raise RuntimeError("NxUfBridge error: %s" % resp.get("error"))
    return resp
