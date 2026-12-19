#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""非标自动化项目知识库索引构建器（纯标准库，零外部依赖）。

扫描四层资产：
  - L1: design/knowledge/**/*.md（通用机械原理） + design/design_calc/*.py + design/engineering/*.py（可执行模块）
  - L2: kb/02_standards_data/**/*.json（结构化硬数据与外购件规格卡）
  - L3: kb/03_references/**/*.json + ww-nsa-design/data/handbook-pages.json（手册与外部 PDF 锚点）
  - L4: kb/04_cases_and_lessons/**/*.md（项目案例、审查清单、错题本）

输出：
  - kb/manifest.json
  - kb/kb.sqlite（SQLite FTS5 + CJK bigram + 国标/件号归一化检索索引）
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
KB_DIR = SCRIPT_DIR.parent
REPO_ROOT = KB_DIR.parent
MANIFEST_PATH = KB_DIR / "manifest.json"
DB_PATH = KB_DIR / "kb.sqlite"
_HB_CANDIDATES = (
    REPO_ROOT / "skills" / "ww-nsa-design" / "data" / "handbook-pages.json",
    REPO_ROOT / ".agents" / "plugins" / "nsa-toolchain" / "skills" / "ww-nsa-design" / "data" / "handbook-pages.json",
)
HANDBOOK_JSON = next((p for p in _HB_CANDIDATES if p.is_file()), _HB_CANDIDATES[0])

CJK_RE = re.compile(r"[\u4e00-\u9fff]+")
ASCII_TOKEN_RE = re.compile(r"[A-Za-z0-9]+(?:[./_-][A-Za-z0-9]+)*")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def tokenize_for_fts(text: str) -> str:
    """将中英文、国标号、尺寸符号归一化为 FTS5 可高精度命中的词流。

    - 中文连续串生成全部 2-gram + 单字（如 '椭圆封头' -> '椭圆 园封 封头 椭 园 封 头'）
    - ASCII/数字/编号同时保留完整符号（如 'gb/t', '25198', 'g1/2', '50.5', 'amp6', '80x80'）
      并去掉直径符号 Ø/Φ/φ 与乘号 × 归一为 x
    """
    if not text:
        return ""
    norm = (
        text.replace("Ø", " ")
        .replace("Φ", " ")
        .replace("φ", " ")
        .replace("×", "x")
        .replace("（", " ")
        .replace("）", " ")
    )
    tokens: List[str] = []
    # ASCII / part numbers / standards
    for m in ASCII_TOKEN_RE.finditer(norm):
        raw = m.group(0).lower()
        tokens.append(raw)
        # Also split composite codes like gb/t25198-2015 or g1/2 into sub-parts
        parts = re.split(r"[/_-]", raw)
        if len(parts) > 1:
            tokens.extend(p for p in parts if p)
            tokens.append("".join(parts))
    # CJK bigrams + unigrams
    for m in CJK_RE.finditer(norm):
        seg = m.group(0)
        if len(seg) == 1:
            tokens.append(seg)
        else:
            for i in range(len(seg) - 1):
                tokens.append(seg[i : i + 2])
            if len(seg) <= 6:
                tokens.append(seg)
            for ch in seg:
                tokens.append(ch)
    return " ".join(tokens)


def parse_frontmatter(text: str) -> Tuple[Dict[str, Any], str]:
    """解析轻量 YAML-like Frontmatter（仅用标准库）。"""
    if not text.startswith("---"):
        return {}, text
    lines = text.splitlines()
    end_idx = None
    for i in range(1, min(len(lines), 40)):
        if lines[i].strip() == "---":
            end_idx = i
            break
    if end_idx is None:
        return {}, text
    meta: Dict[str, Any] = {}
    for line in lines[1:end_idx]:
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        k = k.strip()
        v = v.strip()
        if v.startswith("[") and v.endswith("]"):
            inner = v[1:-1].strip()
            meta[k] = [x.strip().strip("'\"") for x in inner.split(",") if x.strip()] if inner else []
        else:
            meta[k] = v.strip("'\"")
    body = "\n".join(lines[end_idx + 1 :])
    return meta, body


def first_heading(text: str, fallback: str) -> str:
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("# "):
            return s[2:].strip()
    return fallback


def flatten_json_text(obj: Any) -> str:
    out: List[str] = []

    def walk(x: Any) -> None:
        if isinstance(x, dict):
            for k, v in x.items():
                if k in ("schema_version",):
                    continue
                out.append(str(k))
                walk(v)
        elif isinstance(x, list):
            for it in x:
                walk(it)
        elif x is not None:
            out.append(str(x))

    walk(obj)
    return " ".join(out)


def rel_posix(path: Path) -> str:
    return path.resolve().relative_to(REPO_ROOT).as_posix()


def collect_documents() -> List[Dict[str, Any]]:
    docs: List[Dict[str, Any]] = []

    # 1) L1: design/knowledge/**/*.md
    kdir = REPO_ROOT / "design" / "knowledge"
    if kdir.is_dir():
        for p in sorted(kdir.rglob("*.md")):
            if p.name == "_index.md":
                continue
            text = p.read_text(encoding="utf-8", errors="replace")
            meta, body = parse_frontmatter(text)
            rel = rel_posix(p)
            topic = p.parent.name
            title = meta.get("title") or first_heading(body, p.stem)
            doc_id = meta.get("id") or f"L1-KNW-{p.stem}"
            tags = list(meta.get("tags") or []) + [topic, p.stem]
            docs.append({
                "id": doc_id,
                "layer": "L1",
                "kind": "knowledge_md",
                "title": title,
                "path": rel,
                "sha256": sha256_file(p),
                "tags": sorted(set(str(t) for t in tags if t)),
                "standards": list(meta.get("standards") or []),
                "source": meta.get("source") or "design/knowledge",
                "confidence": "engineering_guide",
                "body": body,
            })

    # 2) L1-CALC: design/design_calc/*.py & design/engineering/*.py
    for sub, prefix in [("design_calc", "L1-CALC"), ("engineering", "L1-ENG")]:
        mdir = REPO_ROOT / "design" / sub
        if not mdir.is_dir():
            continue
        for p in sorted(mdir.glob("*.py")):
            if p.name == "__init__.py":
                continue
            text = p.read_text(encoding="utf-8", errors="replace")
            doc_str = ""
            symbols: List[str] = []
            try:
                tree = ast.parse(text)
                doc_str = ast.get_docstring(tree) or ""
                for n in tree.body:
                    if isinstance(n, (ast.ClassDef, ast.FunctionDef)) and not n.name.startswith("_"):
                        symbols.append(n.name)
            except SyntaxError:
                pass
            title_line = (doc_str.splitlines()[0].strip() if doc_str.splitlines() else p.stem)
            summary = f"{doc_str}\nExports: {', '.join(symbols[:30])}"
            docs.append({
                "id": f"{prefix}-{p.stem}",
                "layer": "L1",
                "kind": f"python_{sub}",
                "title": f"{sub}.{p.stem} — {title_line}",
                "path": rel_posix(p),
                "sha256": sha256_file(p),
                "tags": sorted(set([sub, p.stem] + symbols[:15])),
                "standards": [],
                "source": f"design/{sub}/{p.name}",
                "confidence": "verified_code",
                "body": summary,
            })

    # 3) L2: kb/02_standards_data/**/*.json
    l2_dir = KB_DIR / "02_standards_data"
    if l2_dir.is_dir():
        for p in sorted(l2_dir.rglob("*.json")):
            data = json.loads(p.read_text(encoding="utf-8"))
            docs.append({
                "id": data.get("id") or f"L2-{p.stem}",
                "layer": "L2",
                "kind": "standards_json",
                "title": data.get("title") or p.stem,
                "path": rel_posix(p),
                "sha256": sha256_file(p),
                "tags": list(data.get("tags") or []),
                "standards": list(data.get("standards") or []),
                "source": data.get("source") or "",
                "confidence": data.get("confidence") or "standard",
                "body": flatten_json_text(data),
            })

    # 4) L3: kb/03_references/**/*.json + handbook-pages.json
    l3_dir = KB_DIR / "03_references"
    if l3_dir.is_dir():
        for p in sorted(l3_dir.rglob("*.json")):
            data = json.loads(p.read_text(encoding="utf-8"))
            docs.append({
                "id": data.get("id") or f"L3-{p.stem}",
                "layer": "L3",
                "kind": "reference_json",
                "title": data.get("title") or p.stem,
                "path": rel_posix(p),
                "sha256": sha256_file(p),
                "tags": list(data.get("tags") or []),
                "standards": list(data.get("standards") or []),
                "source": data.get("source") or "",
                "confidence": data.get("confidence") or "standard",
                "body": flatten_json_text(data),
            })

    if HANDBOOK_JSON.is_file():
        hb = json.loads(HANDBOOK_JSON.read_text(encoding="utf-8"))
        hb_sha = sha256_file(HANDBOOK_JSON)
        hb_rel = rel_posix(HANDBOOK_JSON)
        topic_map: Dict[int, List[str]] = {}
        for t in hb.get("topics", []):
            topic_map.setdefault(int(t["pian"]), []).extend(t.get("keywords", []))
        for vol in hb.get("volumes", []):
            vnum = vol["volume"]
            for p_item in vol.get("pian", []):
                pnum = p_item["pian"]
                pname = p_item["name"]
                kws = sorted(set(topic_map.get(pnum, [])))
                body = (
                    f"《机械设计手册》第6版 第{vnum}卷 第{pnum}篇 {pname} "
                    f"PDF页 {p_item['pdf_range'][0]}-{p_item['pdf_range'][1]} offset {p_item['offset']} "
                    f"关键词: {' '.join(kws)} "
                    f"取页命令: python {(HANDBOOK_JSON.parent.parent / 'scripts' / 'render_page.py').relative_to(REPO_ROOT).as_posix()} --pian {pnum} --page 1"
                )
                docs.append({
                    "id": f"L3-HB-P{pnum:02d}",
                    "layer": "L3",
                    "kind": "handbook_pian",
                    "title": f"《机械设计手册》第6版 第{vnum}卷 第{pnum}篇：{pname}",
                    "path": hb_rel,
                    "sha256": hb_sha,
                    "tags": ["机械设计手册", f"第{pnum}篇", f"第{vnum}卷"] + kws,
                    "standards": ["机械设计手册第6版"],
                    "source": f"第{vnum}卷 第{pnum}篇（PDF {p_item['pdf_range'][0]}-{p_item['pdf_range'][1]}, offset={p_item['offset']}）",
                    "confidence": "standard",
                    "body": body,
                })

    # 5) L4: kb/04_cases_and_lessons/**/*.md
    l4_dir = KB_DIR / "04_cases_and_lessons"
    if l4_dir.is_dir():
        for p in sorted(l4_dir.rglob("*.md")):
            text = p.read_text(encoding="utf-8", errors="replace")
            meta, body = parse_frontmatter(text)
            docs.append({
                "id": meta.get("id") or f"L4-{p.stem}",
                "layer": "L4",
                "kind": f"l4_{p.parent.name}",
                "title": meta.get("title") or first_heading(body, p.stem),
                "path": rel_posix(p),
                "sha256": sha256_file(p),
                "tags": list(meta.get("tags") or []),
                "standards": list(meta.get("standards") or []),
                "source": meta.get("source") or "",
                "confidence": "project_verified",
                "body": body,
            })

    return docs


def build_index() -> Dict[str, Any]:
    docs = collect_documents()

    # Write manifest.json (without full body)
    manifest_entries = []
    for d in docs:
        manifest_entries.append({
            "id": d["id"],
            "layer": d["layer"],
            "kind": d["kind"],
            "title": d["title"],
            "path": d["path"],
            "sha256": d["sha256"],
            "tags": d["tags"],
            "standards": d["standards"],
            "source": d["source"],
            "confidence": d["confidence"],
        })

    by_layer: Dict[str, int] = {}
    for e in manifest_entries:
        by_layer[e["layer"]] = by_layer.get(e["layer"], 0) + 1

    manifest = {
        "schema_version": "1.0",
        "built_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "total_docs": len(manifest_entries),
        "by_layer": by_layer,
        "documents": manifest_entries,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Build SQLite FTS5 database
    if DB_PATH.exists():
        DB_PATH.unlink()
    conn = sqlite3.connect(str(DB_PATH))
    try:
        conn.execute("""
            CREATE TABLE docs (
                id TEXT PRIMARY KEY,
                layer TEXT NOT NULL,
                kind TEXT NOT NULL,
                title TEXT NOT NULL,
                path TEXT NOT NULL,
                tags_json TEXT NOT NULL,
                standards_json TEXT NOT NULL,
                source TEXT NOT NULL,
                confidence TEXT NOT NULL,
                raw_body TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE VIRTUAL TABLE docs_fts USING fts5(
                id UNINDEXED,
                title_tok,
                tags_tok,
                standards_tok,
                body_tok,
                tokenize="unicode61 tokenchars './_-'"
            )
        """)
        for d in docs:
            conn.execute(
                "INSERT INTO docs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    d["id"],
                    d["layer"],
                    d["kind"],
                    d["title"],
                    d["path"],
                    json.dumps(d["tags"], ensure_ascii=False),
                    json.dumps(d["standards"], ensure_ascii=False),
                    d["source"],
                    d["confidence"],
                    d["body"],
                ),
            )
            conn.execute(
                "INSERT INTO docs_fts VALUES (?, ?, ?, ?, ?)",
                (
                    d["id"],
                    tokenize_for_fts(d["title"]),
                    tokenize_for_fts(" ".join(d["tags"])),
                    tokenize_for_fts(" ".join(d["standards"])),
                    tokenize_for_fts(d["body"]),
                ),
            )
        conn.commit()
    finally:
        conn.close()

    return manifest


def main() -> int:
    m = build_index()
    print(f"KB 索引已构建：共 {m['total_docs']} 条记录 {m['by_layer']}")
    print(f"  清单：{MANIFEST_PATH}")
    print(f"  索引：{DB_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
