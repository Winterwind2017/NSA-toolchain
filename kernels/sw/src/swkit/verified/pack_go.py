"""把已保存的装配体连同零件打包复制到新目录并改名。

优先走 SolidWorks 原生 `IModelDocExtension.GetPackAndGo` + `SavePackAndGo`：
* 实测发现 SolidWorks 2025 的 `IPackAndGo` 会主动跳过位于 Windows `%TEMP%` 下的子零件；
  只要装配体与零件在正常非临时目录，`GetDocumentNamesCount` 会列出全部装配体和零件，
  `SavePackAndGo` 一次性写出全部改名文件并自动改写装配引用。
* 若源装配体位于 `%TEMP%` 导致 `IPackAndGo` 漏掉子零件，才回退到复制 + `ReplaceReferencedDocument`，
  并在 `detail["engine"]` 如实标明所用路径。
通过与否看重开后的配合特征、旧文件 SHA-256 与新零件单独打开类型，不看接口返回值。
"""

from __future__ import annotations

import hashlib
import os
import shutil
from typing import Any, Dict, List, Sequence

import pythoncom
import win32com.client

from ..core.com import dispatch, pyw, val


def _result() -> Dict[str, Any]:
    return {
        "ok": False,
        "tool": "sw_pack_and_go",
        "api": "IModelDocExtension.GetPackAndGo + SavePackAndGo",
        "status": "unverified",
        "detail": {},
        "checks": {},
    }


def mate_names(doc: Any) -> List[str]:
    """配合组下面的配合特征类型名。"""
    names: List[str] = []
    feature = val(doc, "FirstFeature")
    seen = 0
    while feature is not None and seen < 400:
        seen += 1
        if str(val(feature, "GetTypeName2")) == "MateGroup":
            sub = val(feature, "GetFirstSubFeature")
            guard = 0
            while sub is not None and guard < 40:
                guard += 1
                kind = str(val(sub, "GetTypeName2"))
                if "Mate" in kind:
                    names.append(kind)
                nxt = val(sub, "GetNextSubFeature")
                if nxt is sub:
                    break
                sub = nxt
        nxt = val(feature, "GetNextFeature")
        if nxt is feature:
            break
        feature = nxt
    return names


def _digest(path: str) -> str:
    data = open(path, "rb").read()
    return hashlib.sha256(data).hexdigest()


def _unique_paths(paths: Sequence[str]) -> List[str]:
    found: List[str] = []
    seen = set()
    for path in paths:
        key = os.path.normcase(os.path.abspath(path))
        if key in seen:
            continue
        seen.add(key)
        found.append(path)
    return found


def component_paths(doc: Any) -> List[str]:
    paths = []
    for comp in list(doc.GetComponents(False) or []):
        path = str(val(comp, "GetPathName") or "")
        if path:
            paths.append(path)
    return _unique_paths(paths)


def judge_pack(mates_before: Sequence[str], mates_after: Sequence[str],
               source_before: Dict[str, str], source_after: Dict[str, str],
               part_types: Sequence[int], component_paths_after: Sequence[str],
               destination: str, prefix: str, assembly_matches: bool) -> Dict[str, Any]:
    """旧文件字节不变，配合还在，新零件能单独打开，引用指向新目录。"""
    root = os.path.normcase(os.path.abspath(destination))
    prefix_text = str(prefix or "")
    renamed = []
    for path in component_paths_after:
        full = os.path.normcase(os.path.abspath(path))
        inside = full.startswith(root + os.sep)
        renamed.append(
            bool(prefix_text)
            and inside
            and os.path.basename(path).lower().startswith(prefix_text.lower())
            and os.path.isfile(path))
    checks = {
        "old_files_unchanged": bool(source_before) and source_before == source_after,
        "mates_kept": bool(mates_before) and list(mates_before) == list(mates_after),
        "parts_open_alone": bool(part_types) and all(int(item) == 1 for item in part_types),
        "renamed_references": bool(renamed) and all(renamed),
        "assembly_reopened": bool(assembly_matches),
    }
    return {"ok": all(checks.values()), "checks": checks}


def _byref():
    return win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)


def _save(doc: Any, path: str) -> Any:
    errors = _byref()
    warnings = _byref()
    # 1 静默，4 连引用一起写入。
    saved = doc.SaveAs4(path, 0, 1 | 4, errors, warnings)
    return saved, errors.value, warnings.value


def _close_titles(solid: Any, titles: Sequence[str]) -> None:
    for title in titles:
        if not title:
            continue
        try:
            solid.CloseDoc(title)
        except Exception:  # noqa: BLE001
            continue


def _open_saved(solid: Any, path: str, doc_type: int):
    errors = _byref()
    warnings = _byref()
    solid.OpenDoc6(path, int(doc_type), 1, "", errors, warnings)
    title = os.path.splitext(os.path.basename(path))[0]
    try:
        solid.ActivateDoc3(title, False, 0, errors)
    except Exception:  # noqa: BLE001
        pass
    doc = pyw().Dispatch(solid.ActiveDoc)
    opened = str(val(doc, "GetPathName") or "")
    return doc, opened, errors.value, warnings.value


def pack_and_go(doc: Any, destination: str, prefix: str = "copy_") -> Dict[str, Any]:
    """复制装配体和零件到 destination，文件名加 prefix，再把引用改到新零件。"""
    out = _result()
    prefix = str(prefix or "")
    destination = os.path.abspath(destination)
    out["detail"].update({"destination": destination, "prefix": prefix})
    if not prefix.strip():
        out["detail"]["error"] = "改名需要一个非空前缀"
        return out
    asm_path = str(val(doc, "GetPathName") or "")
    if not asm_path or not os.path.isfile(asm_path):
        out["detail"]["error"] = "装配体还没有保存成文件"
        return out
    mates_before = mate_names(doc)
    paths = component_paths(doc)
    out["detail"]["mates_before"] = mates_before
    out["detail"]["sources"] = paths
    if len(paths) < 2:
        out["detail"]["error"] = "装配体里至少要有两个已保存的零件"
        return out
    try:
        saved, save_error, save_warning = _save(doc, asm_path)
    except Exception as exc:  # noqa: BLE001
        out["detail"]["error"] = "保存装配体失败：%s" % exc
        return out
    out["detail"]["save"] = {"ok": bool(saved), "error": save_error, "warning": save_warning}
    os.makedirs(destination, exist_ok=True)
    new_asm = os.path.join(destination, prefix + os.path.basename(asm_path))
    new_parts = [os.path.join(destination, prefix + os.path.basename(path)) for path in paths]
    occupied = [path for path in [new_asm, *new_parts] if os.path.exists(path)]
    if occupied:
        out["detail"]["error"] = "目标里已经有同名文件"
        out["detail"]["occupied"] = occupied
        return out
    source_before = {path: _digest(path) for path in [asm_path, *paths]}
    titles = [str(val(doc, "GetTitle") or "")]
    titles.extend(os.path.splitext(os.path.basename(path))[0] for path in paths)
    solid = dispatch("SldWorks.Application")

    # 1) 优先走 SolidWorks 原生 IPackAndGo + SavePackAndGo
    engine = "native_pack_and_go"
    pg_count = 0
    pg_statuses: List[int] = []
    replace: List[bool] = []
    native_ok = False
    try:
        from ._common import com_doc

        _sw, md = com_doc()
        pg = md.Extension.GetPackAndGo()
        pg.IncludeSuppressed = True
        pg.FlattenToSingleFolder = True
        pg.AddPrefix = prefix
        pg_count = int(pg.GetDocumentNamesCount() or 0)
        if pg_count >= 1 + len(paths):
            pg.SetSaveToName2(True, destination)
            raw_statuses = md.Extension.SavePackAndGo(pg)
            pg_statuses = [int(s) for s in (raw_statuses or [])]
            native_ok = (
                os.path.isfile(new_asm)
                and all(os.path.isfile(p) for p in new_parts)
                and bool(pg_statuses)
                and all(s == 0 for s in pg_statuses)
            )
    except Exception as exc:  # noqa: BLE001
        out["detail"]["native_pack_and_go_error"] = "%s: %s" % (type(exc).__name__, exc)

    _close_titles(solid, titles)

    # 2) 若源文件在 %TEMP% 等路径导致 IPackAndGo 跳过子零件，回退到复制 + ReplaceReferencedDocument
    if not native_ok:
        engine = "replace_reference_fallback"
        out["api"] = "ISldWorks.ReplaceReferencedDocument"
        try:
            shutil.copy2(asm_path, new_asm)
            for old, new in zip(paths, new_parts):
                shutil.copy2(old, new)
            for old, new in zip(paths, new_parts):
                replace.append(bool(solid.ReplaceReferencedDocument(new_asm, old, new)))
        except Exception as exc:  # noqa: BLE001
            out["detail"]["error"] = "复制或改引用失败：%s" % exc
            return out

    source_after = {path: _digest(path) for path in source_before}
    asm_doc, opened_asm, asm_error, asm_warning = _open_saved(solid, new_asm, 2)
    mates_after = mate_names(asm_doc) if asm_doc is not None else []
    opened_parts = component_paths(asm_doc) if asm_doc is not None else []
    _close_titles(solid, [str(val(asm_doc, "GetTitle") or "")])
    part_types = []
    part_titles = []
    for path in new_parts:
        part_doc, opened, _err, _warn = _open_saved(solid, path, 1)
        part_types.append(int(val(part_doc, "GetType") or 0))
        part_titles.append(opened)
        _close_titles(solid, [str(val(part_doc, "GetTitle") or "")])
    same_asm = os.path.normcase(os.path.abspath(opened_asm)) == os.path.normcase(
        os.path.abspath(new_asm))
    judged = judge_pack(
        mates_before, mates_after, source_before, source_after,
        part_types, opened_parts, destination, prefix, same_asm)
    out["checks"] = judged["checks"]
    out["ok"] = judged["ok"]
    out["status"] = "verified" if out["ok"] else "unverified"
    out["detail"].update({
        "engine": engine,
        "pack_and_go_count": pg_count,
        "pack_and_go_statuses": pg_statuses,
        "assembly": new_asm,
        "parts": new_parts,
        "replace": replace,
        "mates_after": mates_after,
        "component_paths": opened_parts,
        "part_types": part_types,
        "part_paths_opened": part_titles,
        "open_error": asm_error,
        "open_warning": asm_warning,
    })
    return out
