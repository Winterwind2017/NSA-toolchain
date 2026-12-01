"""SolidWorks 进程内插件（ISwAddin）构建、用户级 COM 注册与真机读回判据。

设计原则：
* 使用 .NET Framework 4.x x64 `ISwAddin` 编译为进程内 DLL（`InprocServer32 = mscoree.dll`），
  直接运行在 `SLDWORKS.exe` 进程内；
* 优先用本机自带的 `Framework64\\v4.0.30319\\csc.exe` 离线编译（无需联网还原 NuGet），
  也可通过 `Nsa.SwAddin.csproj` 用 `dotnet build` 构建；
* 支持无管理员权限的 `HKCU` 用户级 COM 注册 + `HKCU\\Software\\SolidWorks\\AddIns`，
  且默认 `load_at_startup=False`，不污染用户日常启动；
* 判据全部来自 `SLDWORKS.exe` 进程内读回（`GetAddInObject` + 进程 PID 一致 + 命令 ID +
  任务窗格显示 + 属性页打开激活计数），不以 `LoadAddIn` 返回值充数。
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

ADDIN_GUID = "{7B4E2A91-6C38-4F10-9D52-8A1C4E73B205}"
ADDIN_CLASS = "Nsa.SwAddin.NsaAddin"
ADDIN_ASSEMBLY = "Nsa.SwAddin, Version=1.0.0.0, Culture=neutral, PublicKeyToken=null"
ADDIN_TITLE = "NSA SolidWorks Add-in"
ADDIN_DESCRIPTION = "NSA 进程内插件：命令组、任务窗格与属性页"
TASKPANE_GUID = "{3C8A9F12-1E4B-4D72-A65B-92E0D4F18A31}"
TASKPANE_CLASS = "Nsa.SwAddin.NsaTaskPaneControl"
TASKPANE_PROGID = "Nsa.SwAddin.TaskPaneControl"
RUNTIME_VERSION = "v4.0.30319"

INTEROP_DLLS = (
    "SolidWorks.Interop.sldworks.dll",
    "SolidWorks.Interop.swconst.dll",
    "SolidWorks.Interop.swpublished.dll",
)

SOURCE_FILES = (
    "NsaAddin.cs",
    "NsaTaskPaneControl.cs",
    "NsaPropertyPageHandler.cs",
)

__all__ = [
    "ADDIN_ASSEMBLY",
    "ADDIN_CLASS",
    "ADDIN_DESCRIPTION",
    "ADDIN_GUID",
    "ADDIN_TITLE",
    "addin_source_dir",
    "build_addin",
    "find_csc",
    "find_solidworks_api_dir",
    "judge_addin_status",
    "register_addin_hkcu",
    "unregister_addin_hkcu",
    "verify_addin_live",
]


def addin_source_dir() -> Path:
    """定位仓库内 `kernels/sw/addin/Nsa.SwAddin` 源码目录。"""
    # verified/addin.py -> verified -> swkit -> src -> sw -> addin/Nsa.SwAddin
    return Path(__file__).resolve().parents[3] / "addin" / "Nsa.SwAddin"


def find_csc() -> Optional[Path]:
    """寻找 Windows 自带的 64 位 .NET Framework 4.x 编译器 csc.exe。"""
    win_dir = Path(os.environ.get("WINDIR") or r"C:\Windows")
    candidate = win_dir / "Microsoft.NET" / "Framework64" / RUNTIME_VERSION / "csc.exe"
    return candidate if candidate.is_file() else None


def find_solidworks_api_dir() -> Optional[Path]:
    """动态发现 SolidWorks `api\\redist` 目录（环境变量优先，其次读取注册表）。"""
    env_dir = os.environ.get("SOLIDWORKS_API_DIR", "").strip()
    if env_dir:
        p = Path(env_dir)
        if all((p / dll).is_file() for dll in INTEROP_DLLS):
            return p

    if os.name != "nt":
        return None

    import winreg

    roots = (
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\SolidWorks"),
        (winreg.HKEY_CURRENT_USER, r"Software\SolidWorks"),
    )
    for hive, subkey in roots:
        try:
            with winreg.OpenKey(hive, subkey) as key:
                idx = 0
                subnames: List[str] = []
                while True:
                    try:
                        subnames.append(winreg.EnumKey(key, idx))
                        idx += 1
                    except OSError:
                        break
        except OSError:
            continue
        # 优先匹配高版本 SOLIDWORKS YYYY
        for name in sorted(subnames, reverse=True):
            if not name.upper().startswith("SOLIDWORKS "):
                continue
            try:
                with winreg.OpenKey(hive, f"{subkey}\\{name}\\Setup") as setup_key:
                    folder, _ = winreg.QueryValueEx(setup_key, "SolidWorks Folder")
            except OSError:
                continue
            if folder:
                redist = Path(str(folder)) / "api" / "redist"
                if all((redist / dll).is_file() for dll in INTEROP_DLLS):
                    return redist
    return None


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def build_addin(
    out_dir: Optional[str | os.PathLike[str]] = None,
    api_dir: Optional[str | os.PathLike[str]] = None,
) -> Dict[str, Any]:
    """编译 `Nsa.SwAddin.dll`（x64 .NET Framework 4.x），返回 DLL 路径与校验和。"""
    src_dir = addin_source_dir()
    sources = [src_dir / name for name in SOURCE_FILES]
    missing_src = [str(p) for p in sources if not p.is_file()]
    if missing_src:
        raise FileNotFoundError(f"缺少插件源码文件：{missing_src}")

    resolved_api = Path(api_dir) if api_dir else find_solidworks_api_dir()
    if resolved_api is None or not all((resolved_api / dll).is_file() for dll in INTEROP_DLLS):
        raise FileNotFoundError("未找到 SolidWorks api\\redist 目录（可设置 SOLIDWORKS_API_DIR）")

    csc = find_csc()
    if csc is None:
        raise FileNotFoundError("未找到 64 位 .NET Framework csc.exe")

    target_dir = Path(out_dir) if out_dir else (src_dir / "build")
    target_dir.mkdir(parents=True, exist_ok=True)
    dll_path = target_dir / "Nsa.SwAddin.dll"

    # 复制互操作程序集到输出目录，保证进程内加载时程序集解析稳定
    for dll in INTEROP_DLLS:
        shutil.copy2(resolved_api / dll, target_dir / dll)

    fw_dir = csc.parent
    cmd = [
        str(csc),
        "/nologo",
        "/target:library",
        "/platform:x64",
        "/optimize+",
        f"/out:{dll_path}",
        f"/r:{fw_dir / 'System.dll'}",
        f"/r:{fw_dir / 'System.Drawing.dll'}",
        f"/r:{fw_dir / 'System.Windows.Forms.dll'}",
        f"/r:{fw_dir / 'System.Web.Extensions.dll'}",
        *(f"/r:{target_dir / dll}" for dll in INTEROP_DLLS),
        *(str(p) for p in sources),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0 or not dll_path.is_file():
        raise RuntimeError(
            f"编译 Nsa.SwAddin.dll 失败（rc={proc.returncode}）：\n{proc.stdout}\n{proc.stderr}"
        )

    return {
        "ok": True,
        "dll_path": str(dll_path.resolve()),
        "size_bytes": dll_path.stat().st_size,
        "sha256": _sha256_file(dll_path),
        "api_dir": str(resolved_api.resolve()),
        "compiler": str(csc),
    }


def _codebase_uri(dll_path: Path) -> str:
    return dll_path.resolve().as_uri()


def register_addin_hkcu(
    dll_path: str | os.PathLike[str],
    *,
    load_at_startup: bool = False,
) -> Dict[str, Any]:
    """在 HKCU 写入用户级 COM 与 SolidWorks AddIn 注册表项（无需管理员权限）。"""
    import winreg

    dll = Path(dll_path).resolve()
    if not dll.is_file():
        raise FileNotFoundError(f"插件 DLL 不存在：{dll}")
    codebase = _codebase_uri(dll)

    def _register_com_class(guid: str, cls_name: str, progid: str) -> None:
        clsid_key = rf"Software\Classes\CLSID\{guid}"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, clsid_key) as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, cls_name)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"{clsid_key}\InprocServer32") as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, "mscoree.dll")
            winreg.SetValueEx(k, "ThreadingModel", 0, winreg.REG_SZ, "Both")
            winreg.SetValueEx(k, "Class", 0, winreg.REG_SZ, cls_name)
            winreg.SetValueEx(k, "Assembly", 0, winreg.REG_SZ, ADDIN_ASSEMBLY)
            winreg.SetValueEx(k, "RuntimeVersion", 0, winreg.REG_SZ, RUNTIME_VERSION)
            winreg.SetValueEx(k, "CodeBase", 0, winreg.REG_SZ, codebase)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"{clsid_key}\ProgId") as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, progid)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\{progid}") as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, cls_name)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\{progid}\CLSID") as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, guid)

    _register_com_class(ADDIN_GUID, ADDIN_CLASS, ADDIN_CLASS)
    _register_com_class(TASKPANE_GUID, TASKPANE_CLASS, TASKPANE_PROGID)

    # SolidWorks AddIns / AddInsStartup 注册项
    startup_flag = 1 if load_at_startup else 0
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\SolidWorks\AddIns\{ADDIN_GUID}") as k:
        winreg.SetValueEx(k, "", 0, winreg.REG_DWORD, startup_flag)
        winreg.SetValueEx(k, "Title", 0, winreg.REG_SZ, ADDIN_TITLE)
        winreg.SetValueEx(k, "Description", 0, winreg.REG_SZ, ADDIN_DESCRIPTION)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\SolidWorks\AddInsStartup\{ADDIN_GUID}") as k:
        winreg.SetValueEx(k, "", 0, winreg.REG_DWORD, startup_flag)

    return {
        "ok": True,
        "guid": ADDIN_GUID,
        "progid": ADDIN_CLASS,
        "codebase": codebase,
        "load_at_startup": bool(load_at_startup),
    }


def _delete_tree_hkcu(subkey: str) -> None:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, subkey, 0, winreg.KEY_ALL_ACCESS) as k:
            while True:
                try:
                    child = winreg.EnumKey(k, 0)
                except OSError:
                    break
                _delete_tree_hkcu(f"{subkey}\\{child}")
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, subkey)
    except OSError:
        pass


def unregister_addin_hkcu() -> Dict[str, Any]:
    """清理 HKCU 下的插件 COM 与 SolidWorks AddIns 注册项。"""
    for key in (
        rf"Software\Classes\CLSID\{ADDIN_GUID}",
        rf"Software\Classes\{ADDIN_CLASS}",
        rf"Software\Classes\CLSID\{TASKPANE_GUID}",
        rf"Software\Classes\{TASKPANE_PROGID}",
        rf"Software\SolidWorks\AddIns\{ADDIN_GUID}",
        rf"Software\SolidWorks\AddInsStartup\{ADDIN_GUID}",
    ):
        _delete_tree_hkcu(key)
    return {"ok": True, "guid": ADDIN_GUID}


def judge_addin_status(
    snapshot: Dict[str, Any],
    *,
    expected_sw_pid: Optional[int] = None,
    require_property_page: bool = False,
) -> Dict[str, bool]:
    """离线/真机通用判据：根据插件进程内读回的快照判定是否达标。"""
    cmd_ids = snapshot.get("command_ids") or []
    cmd_names = snapshot.get("command_names") or []
    in_pid = int(snapshot.get("in_process_pid") or 0)
    pid_ok = (in_pid > 0) if expected_sw_pid is None else (in_pid == int(expected_sw_pid) and in_pid > 0)
    taskpane_ok = bool(snapshot.get("taskpane_created")) and bool(snapshot.get("taskpane_shown"))
    pm_ok = bool(snapshot.get("property_page_created")) and bool(snapshot.get("property_page_shown"))
    checks = {
        "connected": bool(snapshot.get("connected")) and int(snapshot.get("cookie") or 0) > 0,
        "in_process_pid": pid_ok,
        "callback_bound": bool(snapshot.get("callback_bound")),
        "commands_registered": (
            bool(snapshot.get("command_group_activated"))
            and len(cmd_ids) >= 3
            and len(cmd_names) >= 3
            and all(int(cid) != 0 for cid in cmd_ids)
        ),
        "taskpane_or_property_page": (taskpane_ok and pm_ok) if require_property_page else (taskpane_ok or pm_ok),
        "taskpane_opened": taskpane_ok,
    }
    if require_property_page:
        checks["property_page_opened"] = pm_ok
    return checks


def verify_addin_live(
    app: Any,
    *,
    build_dir: Optional[str | os.PathLike[str]] = None,
    open_property_page: bool = True,
    unload_after: bool = True,
    cleanup_registry: bool = False,
) -> Dict[str, Any]:
    """真机端到端验证：编译 -> HKCU 注册 -> LoadAddIn -> GetAddInObject -> 打开任务窗格与属性页 -> 读回状态。"""
    from ..core.com import val

    work_dir = Path(build_dir) if build_dir else Path(tempfile.mkdtemp(prefix="nsa-sw-addin-"))
    built = build_addin(out_dir=work_dir)
    dll_path = built["dll_path"]
    reg = register_addin_hkcu(dll_path, load_at_startup=False)

    sw_pid = int(val(app, "GetProcessID", 0) or 0)
    # 若之前已加载同 GUID 插件，按其实际已加载路径先卸载，保证从零 ConnectToSW
    existing_obj = app.GetAddInObject(ADDIN_GUID)
    if existing_obj is not None:
        try:
            prev_snap = json.loads(str(existing_obj.GetStatusJson()))
            prev_path = str(prev_snap.get("assembly_location") or "")
            if prev_path:
                app.UnloadAddIn(prev_path)
        except Exception:  # noqa: BLE001
            pass
    try:
        app.UnloadAddIn(dll_path)
    except Exception:  # noqa: BLE001
        pass

    load_code = int(app.LoadAddIn(dll_path))
    addin_obj = app.GetAddInObject(ADDIN_GUID)
    if addin_obj is None:
        addin_obj = app.GetAddInObject(ADDIN_GUID.strip("{}"))

    ping_reply = ""
    taskpane_call = False
    pm_call = False
    pm_closed = False
    snapshot: Dict[str, Any] = {}
    after_unload: Dict[str, Any] = {}

    if addin_obj is not None:
        ping_reply = str(addin_obj.Ping())
        taskpane_call = bool(addin_obj.ShowTaskPane())
        if open_property_page and app.ActiveDoc is not None:
            pm_call = bool(addin_obj.ShowPropertyPage())
            snapshot = json.loads(str(addin_obj.GetStatusJson()))
            if pm_call:
                pm_closed = bool(addin_obj.ClosePropertyPage(True))
        else:
            snapshot = json.loads(str(addin_obj.GetStatusJson()))

    unload_code = None
    after_unload_obj = None
    if unload_after:
        unload_target = str(snapshot.get("assembly_location") or dll_path)
        unload_code = int(app.UnloadAddIn(unload_target))
        after_unload_obj = app.GetAddInObject(ADDIN_GUID)
        status_file = Path(tempfile.gettempdir()) / "nsa-sw-addin-status.json"
        if status_file.is_file():
            try:
                after_unload = json.loads(status_file.read_text(encoding="utf-8-sig"))
            except Exception:  # noqa: BLE001
                after_unload = {}
    if cleanup_registry:
        unregister_addin_hkcu()

    require_pm = bool(open_property_page and app.ActiveDoc is not None)
    checks = judge_addin_status(snapshot, expected_sw_pid=sw_pid, require_property_page=require_pm)
    checks["addin_object_live"] = addin_obj is not None and ping_reply == f"NSA_ADDIN_OK:{sw_pid}"
    if unload_after:
        checks["disconnected_cleanly"] = (
            after_unload.get("connected") is False and after_unload_obj is None
        )

    return {
        "ok": all(checks.values()),
        "tool": "sw_inproc_addin",
        "api": "ISwAddin + LoadAddIn + GetAddInObject + ICommandManager + ITaskpaneView + IPropertyManagerPage2",
        "detail": {
            "build": built,
            "register": reg,
            "sw_pid": sw_pid,
            "load_code": load_code,
            "unload_code": unload_code,
            "ping": ping_reply,
            "taskpane_call": taskpane_call,
            "property_page_call": pm_call,
            "property_page_closed": pm_closed,
            "snapshot": snapshot,
            "after_unload_connected": after_unload.get("connected"),
        },
        "checks": checks,
    }
