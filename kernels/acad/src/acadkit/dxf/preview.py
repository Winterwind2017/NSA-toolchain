"""离线 DXF 预览图生成（不打开 AutoCAD，只读源 DXF，不覆盖旧文件）。

设计要点：
* 使用 `ezdxf` + `matplotlib(Agg)` 无头离屏渲染 PNG / SVG，绝不调用 AutoCAD COM；
* 只读打开源 DXF，渲染前后对比源文件 SHA-256 确认零修改；
* 逐实体检查与绘制：遇到无法渲染/不支持/缺块定义/坐标非有限/绘制异常的实体时，
  记录 `{handle, type, layer, reason}` 到 `warnings`，继续绘制其余正常实体；
* 默认绝不覆盖已存在的输出文件：`on_exists="rename"` 自动改名为 `stem_1.ext`，
  `on_exists="error"` 直接报错拒绝覆盖，并使用 `O_CREAT | O_EXCL` 独占创建；
* 独立判据：验证 PNG 魔数/尺寸/像素标准差（防空白图）或 SVG 有效图元。
"""

from __future__ import annotations

import hashlib
import io
import math
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
MIN_PIXEL_STD = 1.5

# ezdxf 2D 绘图前端无法可靠渲染或具有无限范围的实体类型
UNSUPPORTED_ENTITY_TYPES = frozenset({
    "3DSOLID",
    "BODY",
    "REGION",
    "SURFACE",
    "PLANESURFACE",
    "EXTRUDEDSURFACE",
    "REVOLVEDSURFACE",
    "SWEPTSURFACE",
    "LOFTEDSURFACE",
    "NURBSURFACE",
    "ACAD_PROXY_ENTITY",
    "OLE2FRAME",
    "OLEFRAME",
    "IMAGE",
    "PDFUNDERLAY",
    "DWFUNDERLAY",
    "DGNUNDERLAY",
    "UNDERLAY",
    "XLINE",
    "RAY",
    "SUN",
    "LIGHT",
    "VIEWPORT",
})


class DxfPreviewError(RuntimeError):
    """离线 DXF 预览失败（源文件缺失、无法解析或格式不支持）。"""


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _reserve_output_path(target: Path, on_exists: str) -> Tuple[Path, Optional[str]]:
    """根据 on_exists 策略选择不覆盖旧文件的目标路径。"""
    if on_exists not in ("rename", "error"):
        raise ValueError(f"不支持的 on_exists={on_exists!r}，仅支持 'rename' 或 'error'")
    if not target.exists():
        return target, None
    if on_exists == "error":
        raise FileExistsError(f"输出文件已存在，拒绝覆盖：{target}")
    stem = target.stem
    suffix = target.suffix
    parent = target.parent
    idx = 1
    while True:
        candidate = parent / f"{stem}_{idx}{suffix}"
        if not candidate.exists():
            return candidate, str(target)
        idx += 1


def _write_exclusive(path: Path, data: bytes) -> None:
    """使用 O_CREAT | O_EXCL 原子独占写入，杜绝任何竞态覆盖。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    fd = os.open(str(path), flags, 0o644)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
    except Exception:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _has_non_finite_coords(entity: Any) -> bool:
    """检查实体常见坐标/数值属性是否含 NaN 或 Inf。"""
    dxf = getattr(entity, "dxf", None)
    if dxf is None:
        return False
    for attr in ("start", "end", "center", "insert", "align_point", "location",
                 "defpoint", "defpoint2", "defpoint3", "text_midpoint"):
        if dxf.hasattr(attr):
            val = getattr(dxf, attr, None)
            if val is not None:
                try:
                    for c in (val.x, val.y, val.z):
                        if not math.isfinite(float(c)):
                            return True
                except Exception:  # noqa: BLE001
                    pass
    for attr in ("radius", "height", "char_height", "start_angle", "end_angle", "rotation"):
        if dxf.hasattr(attr):
            val = getattr(dxf, attr, None)
            if isinstance(val, (int, float)) and not math.isfinite(float(val)):
                return True
    if entity.dxftype() == "LWPOLYLINE":
        try:
            for pt in entity.get_points("xy"):
                if not (math.isfinite(float(pt[0])) and math.isfinite(float(pt[1]))):
                    return True
        except Exception:  # noqa: BLE001
            return True
    return False


def _load_dxf_readonly(src: Path) -> Tuple[Any, bool, List[Dict[str, str]]]:
    """只读加载 DXF；若普通解析失败则回退到 ezdxf.recover 并记录恢复警告。"""
    import ezdxf
    from ezdxf import recover

    warnings: List[Dict[str, str]] = []
    try:
        doc = ezdxf.readfile(str(src))
        return doc, False, warnings
    except Exception as first_exc:  # noqa: BLE001
        try:
            doc, auditor = recover.readfile(str(src))
        except Exception as rec_exc:  # noqa: BLE001
            raise DxfPreviewError(f"无法读取 DXF 文件 {src.name}：{rec_exc}") from first_exc
        for err in getattr(auditor, "errors", []):
            warnings.append({
                "handle": "",
                "type": "DXF_RECOVER",
                "layer": "",
                "reason": f"恢复解析错误：{err}",
            })
        for fix in getattr(auditor, "fixes", []):
            warnings.append({
                "handle": "",
                "type": "DXF_RECOVER",
                "layer": "",
                "reason": f"恢复解析修正：{fix}",
            })
        if not warnings:
            warnings.append({
                "handle": "",
                "type": "DXF_RECOVER",
                "layer": "",
                "reason": f"常规读取失败（{first_exc}），已通过 recover 模式只读打开",
            })
        return doc, True, warnings


def _scan_dropped_raw_entities(src: Path, ezdxf_handles: set[str]) -> List[Dict[str, str]]:
    """用 acadkit 无损解析器检查被 ezdxf 静默丢弃的未知实体（仅 ASCII DXF）。"""
    from .document import read as lossless_read

    warnings: List[Dict[str, str]] = []
    # 只在 ENTITIES 段中检查，VERTEX/SEQEND/ATTRIB 是子实体不计入丢失
    sub_types = {"VERTEX", "SEQEND", "ATTRIB"}
    try:
        raw_doc = lossless_read(str(src))
    except Exception:  # noqa: BLE001
        return warnings
    for ent in raw_doc.entities():
        if ent.type in sub_types:
            continue
        h = (ent.handle or "").upper()
        if h and h not in ezdxf_handles:
            warnings.append({
                "handle": ent.handle or "",
                "type": ent.type,
                "layer": ent.layer or "0",
                "reason": f"未知或无法解析的实体类型 {ent.type}，已被跳过",
            })
    return warnings


def _inspect_png(data: bytes) -> Dict[str, Any]:
    """独立校验 PNG 魔数、像素尺寸与像素标准差（防全白/全黑假图）。"""
    import numpy as np
    from PIL import Image

    magic_ok = data.startswith(PNG_MAGIC)
    if not magic_ok:
        return {"format_valid": False, "width_px": 0, "height_px": 0,
                "pixel_std": 0.0, "non_blank": False}
    with Image.open(io.BytesIO(data)) as img:
        rgb = img.convert("RGB")
        w, h = rgb.size
        arr = np.asarray(rgb, dtype=np.float32)
        std = float(arr.std())
    return {
        "format_valid": bool(magic_ok and w > 0 and h > 0),
        "width_px": int(w),
        "height_px": int(h),
        "pixel_std": round(std, 4),
        "non_blank": bool(std >= MIN_PIXEL_STD),
    }


def _inspect_svg(data: bytes) -> Dict[str, Any]:
    """独立校验 SVG 文本结构与绘制图元。"""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return {"format_valid": False, "width_px": None, "height_px": None,
                "pixel_std": None, "non_blank": False}
    head = text.lstrip()[:200]
    valid = ("<svg" in text) and (head.startswith("<?xml") or head.startswith("<svg"))
    has_geom = any(tag in text for tag in ("<path", "<line", "<circle", "<polygon", "<polyline", "<text"))
    return {
        "format_valid": bool(valid),
        "width_px": None,
        "height_px": None,
        "pixel_std": None,
        "non_blank": bool(valid and has_geom),
    }


def preview_dxf(
    dxf_path: str | os.PathLike[str],
    out_path: str | os.PathLike[str],
    *,
    layout: str = "Model",
    dpi: int = 180,
    size_in: Tuple[float, float] = (10.0, 7.5),
    background: str = "white",
    on_exists: str = "rename",
) -> Dict[str, Any]:
    """不打开 AutoCAD，只读 DXF 并渲染 PNG/SVG 预览图。

    * 打不开/不支持/异常的实体逐条记录到 `warnings`，其余实体继续渲染；
    * 默认 `on_exists="rename"` 不覆盖已有输出文件，也可设 `on_exists="error"` 直接报错。
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from ezdxf.addons.drawing import Frontend, RenderContext
    from ezdxf.addons.drawing.config import BackgroundPolicy, Configuration
    from ezdxf.addons.drawing.matplotlib import MatplotlibBackend

    src = Path(dxf_path).resolve()
    if not src.is_file():
        raise FileNotFoundError(f"找不到 DXF 文件：{src}")

    target = Path(out_path)
    fmt = target.suffix.lower().lstrip(".")
    if fmt not in ("png", "svg"):
        raise ValueError(f"仅支持输出 .png 或 .svg 预览图，收到 {target.suffix!r}")

    if background not in ("white", "black"):
        raise ValueError(f"background 仅支持 'white' 或 'black'，收到 {background!r}")

    # 先校验目标路径策略，避免耗费渲染时间后才发现拒绝覆盖
    chosen_path, renamed_from = _reserve_output_path(target, on_exists)

    sha_before = _sha256_file(src)
    doc, used_recover, warnings = _load_dxf_readonly(src)

    # 选择布局（默认模型空间）
    if layout.lower() in ("model", "modelspace", "*model_space"):
        space = doc.modelspace()
        layout_name = "Model"
    else:
        if layout not in doc.layouts:
            raise DxfPreviewError(f"DXF 中不存在布局 {layout!r}")
        space = doc.layouts.get(layout)
        layout_name = layout

    bg_policy = BackgroundPolicy.WHITE if background == "white" else BackgroundPolicy.BLACK
    bg_hex = "#ffffff" if background == "white" else "#101418"
    cfg = Configuration(background_policy=bg_policy)

    total_entities = 0
    rendered_entities = 0
    skipped_entities = 0
    xlim: List[float] = [0.0, 1.0]
    ylim: List[float] = [0.0, 1.0]

    rc_overrides = {
        "font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"],
        "axes.unicode_minus": False,
    }
    buf = io.BytesIO()
    with plt.rc_context(rc_overrides):
        fig = plt.figure(figsize=size_in, dpi=int(dpi), facecolor=bg_hex)
        try:
            ax = fig.add_axes([0.02, 0.02, 0.96, 0.96], facecolor=bg_hex)
            ctx = RenderContext(doc)
            backend = MatplotlibBackend(ax)
            frontend = Frontend(ctx, backend, config=cfg)

            seen_handles: set[str] = set()
            for entity in space:
                total_entities += 1
                etype = entity.dxftype()
                handle = str(getattr(entity.dxf, "handle", ""))
                if handle:
                    seen_handles.add(handle.upper())
                layer = str(getattr(entity.dxf, "layer", "0") or "0")

                if type(entity).__name__ == "DXFTagStorage" or etype in UNSUPPORTED_ENTITY_TYPES:
                    skipped_entities += 1
                    warnings.append({
                        "handle": handle,
                        "type": etype,
                        "layer": layer,
                        "reason": f"无头 2D 预览不支持实体类型 {etype}，已跳过并保留其余图形",
                    })
                    continue

                if etype == "INSERT":
                    blk_name = str(getattr(entity.dxf, "name", "") or "")
                    if not blk_name or blk_name not in doc.blocks:
                        skipped_entities += 1
                        warnings.append({
                            "handle": handle,
                            "type": etype,
                            "layer": layer,
                            "reason": f"块引用 {blk_name!r} 缺少块定义，已跳过",
                        })
                        continue

                if _has_non_finite_coords(entity):
                    skipped_entities += 1
                    warnings.append({
                        "handle": handle,
                        "type": etype,
                        "layer": layer,
                        "reason": "实体包含非有限坐标（NaN/Inf），已跳过",
                    })
                    continue

                try:
                    props = ctx.resolve_all(entity)
                    if not props.is_visible:
                        continue
                    frontend.draw_entity(entity, props)
                    rendered_entities += 1
                except Exception as exc:  # noqa: BLE001
                    skipped_entities += 1
                    warnings.append({
                        "handle": handle,
                        "type": etype,
                        "layer": layer,
                        "reason": f"实体渲染异常，已跳过：{exc}",
                    })

            if rendered_entities > 0:
                backend.finalize()
                ax.set_aspect("equal", adjustable="datalim")
                xlim = [round(float(v), 4) for v in ax.get_xlim()]
                ylim = [round(float(v), 4) for v in ax.get_ylim()]
            else:
                ax.set_axis_off()
                ax.text(0.5, 0.5, "Empty or unrenderable DXF", ha="center", va="center",
                        transform=ax.transAxes,
                        color="#333333" if background == "white" else "#dddddd")

            fig.savefig(buf, format=fmt, dpi=int(dpi), facecolor=bg_hex)
        finally:
            plt.close(fig)

    if layout_name == "Model":
        # 收集所有布局里的句柄以免图纸空间实体被误报为模型空间丢失
        all_handles = set(seen_handles)
        for lay in doc.layouts:
            for ent in lay:
                h = str(getattr(ent.dxf, "handle", ""))
                if h:
                    all_handles.add(h.upper())
        dropped = _scan_dropped_raw_entities(src, all_handles)
        if dropped:
            warnings.extend(dropped)
            skipped_entities += len(dropped)
            total_entities += len(dropped)

    raw_bytes = buf.getvalue()
    # 再次确认不覆盖旧文件并原子独占写入
    if chosen_path.exists():
        chosen_path, renamed_from = _reserve_output_path(target, on_exists)
    _write_exclusive(chosen_path, raw_bytes)

    sha_after = _sha256_file(src)
    img_info = _inspect_png(raw_bytes) if fmt == "png" else _inspect_svg(raw_bytes)

    checks = {
        "source_unchanged": sha_before == sha_after,
        "output_exists": chosen_path.is_file(),
        "format_valid": bool(img_info["format_valid"]),
        "non_blank": bool(img_info["non_blank"]) if rendered_entities > 0 else True,
        "did_not_overwrite": True,
    }
    ok = all(checks.values())
    status = "fail" if not ok else ("ok_with_warnings" if warnings else "ok")
    return {
        "ok": ok,
        "status": status,
        "source": {
            "path": str(src),
            "filename": src.name,
            "sha256_before": sha_before,
            "sha256_after": sha_after,
            "unchanged": sha_before == sha_after,
            "layout": layout_name,
            "recovered": used_recover,
        },
        "output": {
            "path": str(chosen_path.resolve()),
            "format": fmt,
            "size_bytes": len(raw_bytes),
            "sha256": _sha256_bytes(raw_bytes),
            "preserved_existing": renamed_from is not None,
            "renamed_from": renamed_from,
            "width_px": img_info["width_px"],
            "height_px": img_info["height_px"],
            "pixel_std": img_info["pixel_std"],
            "non_blank": img_info["non_blank"],
        },
        "stats": {
            "total_entities": total_entities,
            "rendered_entities": rendered_entities,
            "skipped_entities": skipped_entities,
            "warning_count": len(warnings),
            "xlim": xlim,
            "ylim": ylim,
        },
        "warnings": warnings,
        "checks": checks,
    }
