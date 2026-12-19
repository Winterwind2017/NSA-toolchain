# -*- coding: utf-8 -*-
"""扫描《机械设计手册》扫描版 PDF 的页眉页码，建立「篇-书页 <-> PDF页」映射。

原理：每页页眉印有「篇号-篇内页码」（如 7-419），篇内页码在一个篇内连续、
跨篇重置为 1。因此每个篇内的偏移是常数： PDF页 = 篇内页码 + offset(篇)。
脚本按固定步长抽样，识别页眉页码，再按篇归组取中位数得到 offset。

用法:
    python scan_pageno.py --pdf <pdf> --box right --step 40 --out v2.json
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

from PIL import Image

DEFAULT_POPPLER = os.environ.get("POPPLER_BIN", "")
DEFAULT_TESSERACT = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

# 页码所在区域（宽/高的比例）。实测页码按奇偶分列两侧：
# 第1~3卷偶数页在右上、奇数页在左上；第4~5卷相反。两侧都试最稳。
BOXES = {
    "right": (0.72, 0.005, 1.00, 0.060),
    "left": (0.00, 0.005, 0.28, 0.060),
}
NUM_RE = re.compile(r"(\d{1,2})-(\d{1,4})")


def find_tools(poppler: str | None, tesseract: str | None) -> tuple[str, str]:
    if not poppler:
        which_ppm = shutil.which("pdftoppm")
        poppler = (DEFAULT_POPPLER if (DEFAULT_POPPLER and os.path.isdir(DEFAULT_POPPLER)) else "") or (os.path.dirname(which_ppm) if which_ppm else "")
    if not tesseract:
        tesseract = os.environ.get("TESSERACT_EXE", "") or shutil.which("tesseract") or (
            DEFAULT_TESSERACT if os.path.exists(DEFAULT_TESSERACT) else ""
        )
    if not os.path.exists(os.path.join(poppler, "pdftoppm.exe")):
        raise SystemExit(f"找不到 pdftoppm.exe：{poppler}")
    if not os.path.exists(tesseract):
        raise SystemExit(f"找不到 tesseract.exe：{tesseract}")
    return poppler, tesseract


def render_page(pdf: str, page: int, dpi: int, outdir: str, poppler: str) -> str | None:
    stem = os.path.join(outdir, f"p{page:05d}")
    subprocess.run(
        [os.path.join(poppler, "pdftoppm.exe"), "-f", str(page), "-l", str(page),
         "-r", str(dpi), "-png", pdf, stem],
        check=True, capture_output=True,
    )
    for fn in os.listdir(outdir):
        if fn.startswith(f"p{page:05d}") and fn.endswith(".png"):
            return os.path.join(outdir, fn)
    return None


def read_number(png: str, boxes: list[str], tesseract: str):
    """裁页眉区域 -> 二值化 -> 放大 3 倍 -> tesseract 数字白名单识别。

    boxes 按顺序尝试（主区域、备用区域），返回第一个命中的 (篇号, 篇内页码)。
    """
    img = Image.open(png)
    w, h = img.size
    for name in boxes:
        box = BOXES[name]
        crop = img.crop((int(w * box[0]), int(h * box[1]),
                         int(w * box[2]), int(h * box[3]))).convert("L")
        crop = crop.point(lambda x: 0 if x < 160 else 255)
        crop = crop.resize((crop.width * 3, crop.height * 3), Image.LANCZOS)
        stem = f"{png[:-4]}_{name}"
        crop.save(stem + ".png")
        subprocess.run(
            [tesseract, stem + ".png", stem, "-l", "eng", "--psm", "6",
             "-c", "tessedit_char_whitelist=0123456789-"],
            capture_output=True,
        )
        text = ""
        if os.path.exists(stem + ".txt"):
            text = open(stem + ".txt", encoding="utf-8", errors="replace").read()
        m = NUM_RE.search(text.replace(" ", ""))
        if m:
            pian, inpage = int(m.group(1)), int(m.group(2))
            if 1 <= pian <= 30:
                return pian, inpage
    return None


def scan(pdf: str, pages: list[int], box_name: str, dpi: int, workers: int,
         poppler: str, tesseract: str) -> tuple[dict, list[str]]:
    boxes = [box_name] + [n for n in BOXES if n != box_name]
    samples: dict[str, list[int]] = {}
    errors: list[str] = []
    outdir = tempfile.mkdtemp(prefix="pagelabel-")
    try:
        def job(page: int):
            try:
                png = render_page(pdf, page, dpi, outdir, poppler)
                if not png:
                    return page, "miss", None
                got = read_number(png, boxes, tesseract)
                return (page, "hit", got) if got else (page, "miss", None)
            except Exception as exc:  # noqa: BLE001
                return page, "error", f"{type(exc).__name__}: {exc}"

        with ThreadPoolExecutor(max_workers=workers) as pool:
            for page, kind, value in pool.map(job, pages):
                if kind == "hit":
                    samples[str(page)] = [value[0], value[1]]
                elif kind == "error":
                    errors.append(f"p.{page}: {value}")
    finally:
        shutil.rmtree(outdir, ignore_errors=True)
    return samples, errors


def summarize(samples: dict) -> dict:
    """按篇归组，取 PDF页-篇内页码 的中位数作为偏移，并给出异常样本。"""
    groups: dict[int, list[tuple[int, int]]] = {}
    for page_s, (pian, inpage) in samples.items():
        groups.setdefault(pian, []).append((int(page_s), inpage))

    result = {}
    for pian, items in sorted(groups.items()):
        offs = sorted(p - ip for p, ip in items)
        median = offs[len(offs) // 2]
        outliers = [(p, ip, p - ip) for p, ip in sorted(items) if abs((p - ip) - median) > 0]
        result[str(pian)] = {
            "offset": median,
            "pdf_start": median + 1,
            "n_samples": len(items),
            "pdf_range": [min(p for p, _ in items), max(p for p, _ in items)],
            "outliers": outliers[:8],
            "samples": sorted(items),
        }
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description="扫描手册 PDF 页眉页码，建立篇-页映射")
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--box", choices=sorted(BOXES), default="right")
    ap.add_argument("--step", type=int, default=40, help="抽样步长（页）")
    ap.add_argument("--from", dest="start", type=int, default=1)
    ap.add_argument("--to", dest="end", type=int, default=0, help="0=自动取总页数")
    ap.add_argument("--dpi", type=int, default=200)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--poppler", default=None)
    ap.add_argument("--tesseract", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--refine", action="store_true",
                    help="对每个篇，从起始页往后扫描，找出第一个带页码的正文页")
    ap.add_argument("--refine-span", type=int, default=8)
    args = ap.parse_args()

    poppler, tesseract = find_tools(args.poppler, args.tesseract)
    from pypdf import PdfReader

    total = len(PdfReader(args.pdf).pages)
    end = args.end or total
    pages = list(range(args.start, min(end, total) + 1, args.step))
    samples, errors = scan(args.pdf, pages, args.box, args.dpi, args.workers, poppler, tesseract)
    table = summarize(samples)

    print(f"抽样 {len(pages)} 页，识别成功 {len(samples)} 页，命中 {len(table)} 个篇")
    if errors:
        print(f"错误 {len(errors)} 条，前 5 条：")
        for line in errors[:5]:
            print("   " + line)
    print(f"{'篇':>4}{'起始PDF页':>11}{'偏移':>7}{'样本':>6}{'PDF范围':>16}  异常")
    for pian, info in table.items():
        lo, hi = info["pdf_range"]
        flag = len(info["outliers"])
        print(f"{pian:>4}{info['pdf_start']:>11}{info['offset']:>7}{info['n_samples']:>6}"
              f"{f'{lo}-{hi}':>16}  {flag if flag else ''}")
        for p, ip, d in info["outliers"]:
            print(f"      异常样本 PDF p.{p} -> {pian}-{ip}（偏移 {d}）")

    if args.out:
        payload = {"pdf": os.path.basename(args.pdf), "box": args.box,
                   "total_pages": total, "table": table}
        if args.refine:
            for pian, info in table.items():
                lo = info["pdf_start"]
                pages_probe = list(range(lo, min(lo + args.refine_span, total) + 1))
                probe, _ = scan(args.pdf, pages_probe, args.box, args.dpi, 1,
                                poppler, tesseract)
                first = None
                for p in pages_probe:
                    got = probe.get(str(p))
                    if got and got[0] == int(pian) and got[1] <= 3:
                        first = p
                        break
                if first is None:
                    for p in pages_probe:
                        got = probe.get(str(p))
                        if got and got[0] == int(pian):
                            first = p
                            break
                info["pdf_first_numbered"] = first
                info["pdf_first_numbered_page"] = probe.get(str(first)) if first else None
                print(f"  篇{pian}: 扉页 PDF p.{lo} -> 正文首页 "
                      f"{('PDF p.' + str(first) + ' (' + str(info['pdf_first_numbered_page']) + ')') if first else '未找到'}")
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
        print(f"已写出 {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
