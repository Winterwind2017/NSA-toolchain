# -*- coding: utf-8 -*-
"""安全与鲁棒性离线红队测试（路径穿越 / 空字节 / 严格沙箱 / 进程安全 / CLI 防呆）。"""

from __future__ import annotations

import os
import sys
import tempfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from nxkit import cli_tools, daemon, dotnet_uf  # noqa: E402


def _import_safe_path():
    # worker.py 顶层 import NXOpen，这里离线提取 _safe_path 逻辑或做源码静态审计
    src = open(os.path.join(ROOT, "src", "nxkit", "runtime", "worker.py"), encoding="utf-8").read()
    start = src.index("def _safe_path(")
    end = src.index("\n\ndef _work_part(")
    ns = {"os": os}
    exec(src[start:end], ns, ns)
    return ns["_safe_path"]


def test_path_traversal_blocked() -> None:
    safe_path = _import_safe_path()
    with tempfile.TemporaryDirectory() as wd:
        # 合法相对路径
        p = safe_path(wd, "sub/part.prt", allow_abs=False)
        assert os.path.commonpath([os.path.abspath(wd), p]) == os.path.abspath(wd)
        # 相对路径向上逃逸必须拒绝
        with pytest.raises(PermissionError):
            safe_path(wd, "../../escape.prt", allow_abs=False)
        with pytest.raises(PermissionError):
            safe_path(wd, "sub/../../escape.prt", allow_abs=True)
        # 严格沙箱下绝对路径必须拒绝
        with pytest.raises(PermissionError):
            safe_path(wd, r"C:\Windows\System32\calc.exe", allow_abs=False)
        # 空字节注入必须拒绝
        with pytest.raises(ValueError):
            safe_path(wd, "part\x00.prt", allow_abs=True)
        # 空路径必须拒绝
        with pytest.raises(ValueError):
            safe_path(wd, "   ", allow_abs=True)


def test_daemon_never_kills_interactive_ugraf() -> None:
    """安全红线：daemon.py 代码字面量里绝不允许出现按映像名群杀（/IM）的调用。"""
    import ast

    src = open(os.path.join(ROOT, "src", "nxkit", "daemon.py"), encoding="utf-8").read()
    tree = ast.parse(src)
    # 剔除模块与函数 docstring，只审计实际执行代码中的字符串字面量
    doc_nodes = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant):
                doc_nodes.add(node.body[0].value)
    code_strings = [
        n.value for n in ast.walk(tree)
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and n not in doc_nodes
    ]
    assert not any("/IM" in s.upper() for s in code_strings), "禁止在代码中使用 taskkill /IM 全局杀进程"
    assert not any("ugraf" in s.lower() for s in code_strings), "禁止在代码中直接操作或查杀 ugraf.exe"
    assert "/PID" in code_strings


def test_worker_enforces_loopback_and_hmac_auth() -> None:
    """安全红线：worker 必须仅绑定 127.0.0.1 且用 hmac.compare_digest 校验 token。"""
    src = open(os.path.join(ROOT, "src", "nxkit", "runtime", "worker.py"), encoding="utf-8").read()
    assert 'host = "127.0.0.1"' in src
    assert "0.0.0.0" not in src
    assert "hmac.compare_digest" in src
    assert "MAX_REQUEST_BYTES" in src
    assert "allow_exec" in src


def test_cli_tools_rejects_unknown_binary() -> None:
    with pytest.raises(ValueError):
        cli_tools.binary_path("rm -rf /")
    with pytest.raises(ValueError):
        cli_tools.run_tool("nonexistent_tool", {})
    with pytest.raises(FileNotFoundError):
        cli_tools.inspect_part(r"C:\__definitely_missing_nxkit_part__.prt")


def test_cli_tools_always_devnull_stdin() -> None:
    """防挂死红线：所有 NX CLI 子进程必须显式传 stdin=subprocess.DEVNULL。"""
    src = open(os.path.join(ROOT, "src", "nxkit", "cli_tools.py"), encoding="utf-8").read()
    assert "stdin=subprocess.DEVNULL" in src
    uf_src = open(os.path.join(ROOT, "src", "nxkit", "dotnet_uf.py"), encoding="utf-8").read()
    assert "stdin=subprocess.DEVNULL" in uf_src


def test_dotnet_uf_paths_consistent() -> None:
    assert os.path.isfile(dotnet_uf.bridge_source_path())
    assert dotnet_uf.bridge_dll_path().endswith("NxUfBridge.exe")
