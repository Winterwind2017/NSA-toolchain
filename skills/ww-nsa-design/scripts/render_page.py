# -*- coding: utf-8 -*-
"""《机械设计手册》第6版取页工具 —— 把「书页 / 篇页 / PDF页」渲染成 PNG 供直接读图。

手册是扫描件（无文本层），表格与数字 OCR 不可用，必须读页图。
本工具负责把定位好的那一页渲染出来，并可选自校验页码。

用法:
    python render_page.py --list                     # 列出 23 篇与偏移
    python render_page.py --find 螺纹                # 按关键词找篇
    python render_page.py -v 2 --book-page 7-419     # 书页 -> PDF 页并渲染
    python render_page.py -v 2 --pdf-page 800        # 直接给 PDF 页
    python render_page.py --pian 6 --page 12         # 第6篇第12页（篇内页码）
    python render_page.py -v 2 --book-page 7-419 --verify   # 渲染并 OCR 页眉自校验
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

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
DATA = os.path.join(SKILL_DIR, "data", "handbook-pages.json")
BOOK_DIR_DEFAULT = os.environ.get("NSA_HANDBOOK_DIR", "")
POPPLER_CANDIDATES = [
    os.environ.get("POPPLER_BIN", ""),
    r"C:\Program Files\poppler\Library\bin",
]
TESSERACT_CANDIDATES = [
    os.environ.get("TESSERACT_EXE", ""),
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
]
BOXES = {"right": (0.72, 0.005, 1.00, 0.060), "left": (0.00, 0.005, 0.28, 0.060)}
NUM_RE = re.compile(r"(\d{1,2})-(\d{1,4})")


def find_exe(candidates, exe):
    for c in candidates:
        if not c:
            continue
        p = c if c.lower().endswith(".exe") else os.path.join(c, exe)
        if os.path.exists(p):
            return p
    return shutil.which(exe.replace(".exe", ""))


def load_data():
    if not os.path.exists(DATA):
        raise SystemExit("找不到索引数据：" + DATA)
    with open(DATA, encoding="utf-8") as fh:
        return json.load(fh)


def all_pian(data):
    out = []
    for vol in data["volumes"]:
        for p in vol["pian"]:
            item = dict(p)
            item["volume"] = vol["volume"]
            item["file"] = vol["file"]
            item["total_pages"] = vol["total_pages"]
            out.append(item)
    return out


def cmd_list(data):
    print("%3s  %3s  %12s  %6s  %s" % ("篇", "卷", "PDF范围", "offset", "篇名"))
    for p in all_pian(data):
        lo, hi = p["pdf_range"]
        print("%3d  %3d  %12s  %6d  %s" % (p["pian"], p["volume"], "%d-%d" % (lo, hi),
                                           p["offset"], p["name"]))
    print("")
    print("PDF页 = 书页 + offset；书页形如 7-419 = 第7篇第419页")
    return 0


def cmd_find(data, keyword):
    hits = [p for p in all_pian(data) if keyword in p["name"] or keyword == str(p["pian"])]
    seen = {p["pian"] for p in hits}
    for t in data.get("topics", []):
        if keyword in t["keywords"] and t["pian"] not in seen:
            p = next((x for x in all_pian(data) if x["pian"] == t["pian"]), None)
            if p:
                hits.append(p)
                seen.add(t["pian"])
    if not hits:
        print("篇名里没有「%s」；先看 --list 的 23 篇全表，或换个词。" % keyword)
        return 1
    for p in hits:
        print("第%d篇 %s｜第%d卷｜PDF %d-%d｜offset %d"
              % (p["pian"], p["name"], p["volume"], p["pdf_range"][0], p["pdf_range"][1], p["offset"]))
        print("   取页：python render_page.py --pian %d --page 1" % p["pian"])
    return 0


def resolve_pdf_page(data, args):
    pian = None
    if args.pian:
        pian = next((p for p in all_pian(data) if p["pian"] == args.pian), None)
        if pian is None:
            raise SystemExit("没有第 %d 篇" % args.pian)
    if args.book_page:
        m = re.fullmatch(r"\s*(\d{1,2})\s*-\s*(\d{1,4})\s*", args.book_page)
        if not m:
            raise SystemExit("书页格式应为 7-419（篇号-篇内页码）")
        num, inpage = int(m.group(1)), int(m.group(2))
        if pian is None:
            pian = next((p for p in all_pian(data) if p["pian"] == num), None)
            if pian is None:
                raise SystemExit("书页里的篇号 %d 不在索引中" % num)
        elif pian["pian"] != num:
            raise SystemExit("--pian 与书页的篇号不一致")
        return pian, inpage + pian["offset"], inpage
    if args.page is not None and pian is not None:
        return pian, args.page + pian["offset"], args.page
    if args.pdf_page:
        if pian is None:
            pian = next((p for p in all_pian(data)
                         if p["pdf_range"][0] <= args.pdf_page <= p["pdf_range"][1]), None)
        if pian is None:
            raise SystemExit("PDF 页 %d 不在任何篇范围内" % args.pdf_page)
        return pian, args.pdf_page, args.pdf_page - pian["offset"]
    raise SystemExit("请给出 --book-page、--pdf-page 或 (--pian + --page)")


def render(pdf, page, dpi, outdir, poppler_exe):
    os.makedirs(outdir, exist_ok=True)
    stem = os.path.join(outdir, "p%04d" % page)
    subprocess.run([poppler_exe, "-f", str(page), "-l", str(page),
                    "-r", str(dpi), "-png", pdf, stem], check=True, capture_output=True)
    prefix = os.path.basename(stem)
    for fn in os.listdir(outdir):
        if fn.startswith(prefix) and fn.endswith(".png"):
            return os.path.join(outdir, fn)
    raise SystemExit("渲染失败：找不到输出 PNG")


def verify_header(png, box_name, tesseract):
    img = Image.open(png)
    w, h = img.size
    box = BOXES[box_name]
    crop = img.crop((int(w * box[0]), int(h * box[1]),
                     int(w * box[2]), int(h * box[3]))).convert("L")
    crop = crop.point(lambda x: 0 if x < 160 else 255)
    crop = crop.resize((crop.width * 3, crop.height * 3), Image.LANCZOS)
    stem = png[:-4] + "_hdr"
    crop.save(stem + ".png")
    subprocess.run([tesseract, stem + ".png", stem, "-l", "eng", "--psm", "6",
                    "-c", "tessedit_char_whitelist=0123456789-"], capture_output=True)
    if not os.path.exists(stem + ".txt"):
        return None
    text = open(stem + ".txt", encoding="utf-8", errors="replace").read().replace(" ", "")
    m = NUM_RE.search(text)
    return (int(m.group(1)), int(m.group(2))) if m else None


def main():
    data = load_data()
    ap = argparse.ArgumentParser(description="《机械设计手册》第6版取页工具")
    ap.add_argument("--list", action="store_true", help="列出 23 篇与偏移")
    ap.add_argument("--find", metavar="关键词", help="按篇名关键词找篇")
    ap.add_argument("-v", "--volume", type=int, help="卷号 1-5（一般可省略）")
    ap.add_argument("--pian", type=int, help="篇号 1-23")
    ap.add_argument("--page", type=int, help="篇内页码（需配 --pian）")
    ap.add_argument("--book-page", help="书页，形如 7-419")
    ap.add_argument("--pdf-page", type=int, help="PDF 页号")
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--out", default=os.path.join(tempfile.gettempdir(), "handbook-pages"))
    ap.add_argument("--verify", action="store_true", help="渲染后 OCR 页眉自校验")
    ap.add_argument("--book-dir", default="", help="手册 PDF 所在目录（默认读环境变量 NSA_HANDBOOK_DIR）")
    ap.add_argument("--no-render", action="store_true", help="只换算页码，不渲染")
    args = ap.parse_args()
    book_dir = args.book_dir or os.environ.get("NSA_HANDBOOK_DIR", "") or data.get("source", "")

    if args.list:
        return cmd_list(data)
    if args.find:
        return cmd_find(data, args.find)

    pian, pdf_page, inpage = resolve_pdf_page(data, args)
    if args.volume and args.volume != pian["volume"]:
        raise SystemExit("第%d篇在第%d卷，不是第%d卷" % (pian["pian"], pian["volume"], args.volume))
    if not (1 <= pdf_page <= pian["total_pages"]):
        raise SystemExit("PDF 页 %d 超出第%d卷范围（1-%d）"
                         % (pdf_page, pian["volume"], pian["total_pages"]))

    print("第%d篇 %s" % (pian["pian"], pian["name"]))
    print("  卷：第%d卷   文件：%s" % (pian["volume"], pian["file"]))
    print("  书页 %d-%d  ->  PDF 第 %d 页   (offset %d)"
          % (pian["pian"], inpage, pdf_page, pian["offset"]))
    if args.no_render:
        return 0

    poppler = find_exe(POPPLER_CANDIDATES, "pdftoppm.exe")
    if not poppler:
        raise SystemExit("找不到 pdftoppm，请设置环境变量 POPPLER_BIN")
    if not book_dir:
        raise SystemExit("未配置手册目录：请设置环境变量 NSA_HANDBOOK_DIR 或传入 --book-dir")
    pdf = os.path.join(book_dir, pian["file"])
    if not os.path.exists(pdf):
        raise SystemExit("找不到 PDF：" + pdf)
    png = render(pdf, pdf_page, args.dpi, args.out, poppler)
    print("  页图：" + png)

    if args.verify:
        tesseract = find_exe(TESSERACT_CANDIDATES, "tesseract.exe")
        if not tesseract:
            print("  （未找到 tesseract，跳过自校验）")
            return 0
        for side in ("right", "left"):
            got = verify_header(png, side, tesseract)
            if got:
                ok = "一致" if got == (pian["pian"], inpage) else "不一致（读到 %d-%d）" % got
                print("  页眉自校验(%s)：%d-%d  %s" % (side, got[0], got[1], ok))
                return 0
        print("  页眉自校验：未读到页码（可能是扉页/整页图/无页码页）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
