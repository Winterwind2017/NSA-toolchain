#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""非标自动化项目知识库统一检索工具（SQLite FTS5 + 精确国标/标签/层级过滤）。

用法：
    python kb/scripts/kb_search.py "椭圆封头"
    python kb/scripts/kb_search.py "Ø50.5"
    python kb/scripts/kb_search.py --layer L2 "G1/2"
    python kb/scripts/kb_search.py --std "GB/T 25198"
    python kb/scripts/kb_search.py --tag "避坑"
    python kb/scripts/kb_search.py --limit 8 --json "搅拌桨"
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any, Dict, List

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import kb_index  # noqa: E402

DB_PATH = kb_index.DB_PATH


def make_fts_query(raw_query: str) -> str:
    """将用户查询转为 FTS5 匹配表达式（支持中英文混合、件号、国标号）。"""
    q = (
        raw_query.replace("Ø", " ")
        .replace("Φ", " ")
        .replace("φ", " ")
        .replace("×", "x")
        .strip()
    )
    if not q:
        return ""
    clauses: List[str] = []
    # Split on whitespace first so multi-keyword queries AND across terms
    for part in q.split():
        # Extract ASCII tokens and CJK segments inside each term
        sub_tokens: List[str] = []
        for m in kb_index.ASCII_TOKEN_RE.finditer(part):
            tok = m.group(0).lower().replace('"', "")
            if tok:
                sub_tokens.append(f'"{tok}"')
        for m in kb_index.CJK_RE.finditer(part):
            seg = m.group(0)
            if len(seg) == 1:
                sub_tokens.append(f'"{seg}"')
            else:
                for i in range(len(seg) - 1):
                    sub_tokens.append(f'"{seg[i:i+2]}"')
        if sub_tokens:
            clauses.append("(" + " AND ".join(sub_tokens) + ")")
    return " AND ".join(clauses)


def make_snippet(raw_body: str, raw_query: str, max_len: int = 160) -> str:
    text = re.sub(r"\s+", " ", raw_body).strip()
    if not text:
        return ""
    clean_q = raw_query.replace("Ø", "").replace("Φ", "").replace("φ", "").strip()
    pos = -1
    for term in clean_q.split():
        idx = text.lower().find(term.lower())
        if idx >= 0:
            pos = idx
            break
    if pos < 0:
        return text[:max_len] + ("..." if len(text) > max_len else "")
    start = max(0, pos - 45)
    end = min(len(text), start + max_len)
    prefix = "..." if start > 0 else ""
    suffix = "..." if end < len(text) else ""
    return prefix + text[start:end] + suffix


def search(
    query: str = "",
    *,
    layer: str = "",
    tag: str = "",
    std: str = "",
    limit: int = 8,
) -> List[Dict[str, Any]]:
    if not DB_PATH.is_file():
        kb_index.build_index()

    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    try:
        where_parts: List[str] = []
        params: List[Any] = []
        fts_q = make_fts_query(query) if query else ""

        if fts_q:
            # BM25 weights: title=8.0, tags=6.0, standards=6.0, body=1.0
            sql = """
                SELECT d.*, bm25(docs_fts, 8.0, 6.0, 6.0, 1.0) AS rank
                FROM docs_fts
                JOIN docs d ON d.id = docs_fts.id
                WHERE docs_fts MATCH ?
            """
            params.append(fts_q)
        else:
            sql = "SELECT d.*, 0.0 AS rank FROM docs d WHERE 1=1"

        if layer:
            where_parts.append("UPPER(d.layer) = UPPER(?)")
            params.append(layer)
        if tag:
            where_parts.append("LOWER(d.tags_json) LIKE ?")
            params.append(f"%{tag.lower()}%")
        if std:
            where_parts.append("LOWER(d.standards_json) LIKE ?")
            params.append(f"%{std.lower()}%")

        if where_parts:
            sql += " AND " + " AND ".join(where_parts)
        sql += " ORDER BY rank ASC, d.layer DESC, d.id ASC LIMIT ?"
        params.append(limit)

        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()

    results: List[Dict[str, Any]] = []
    for r in rows:
        results.append({
            "id": r["id"],
            "layer": r["layer"],
            "kind": r["kind"],
            "title": r["title"],
            "path": r["path"],
            "tags": json.loads(r["tags_json"]),
            "standards": json.loads(r["standards_json"]),
            "source": r["source"],
            "confidence": r["confidence"],
            "snippet": make_snippet(r["raw_body"], query or std or tag),
        })
    return results


def main() -> int:
    ap = argparse.ArgumentParser(description="非标自动化项目知识库检索")
    ap.add_argument("query", nargs="?", default="", help="检索关键词（支持中文、国标号、件号、尺寸）")
    ap.add_argument("--layer", default="", help="按层级过滤：L1 / L2 / L3 / L4")
    ap.add_argument("--tag", default="", help="按标签过滤")
    ap.add_argument("--std", default="", help="按国标/标准号过滤，如 GB/T 25198")
    ap.add_argument("--limit", type=int, default=8, help="最大返回条数（默认 8）")
    ap.add_argument("--json", action="store_true", dest="as_json", help="输出 JSON")
    args = ap.parse_args()

    if not (args.query or args.layer or args.tag or args.std):
        ap.print_help()
        return 2

    hits = search(args.query, layer=args.layer, tag=args.tag, std=args.std, limit=args.limit)
    if args.as_json:
        print(json.dumps(hits, ensure_ascii=False, indent=2))
        return 0

    if not hits:
        print("未命中结果。可尝试缩短关键词、去掉符号或运行 `python kb/scripts/kb_index.py` 刷新索引。")
        return 1

    print(f"命中 {len(hits)} 条：")
    for idx, h in enumerate(hits, 1):
        stds = f" | 标准: {', '.join(h['standards'])}" if h["standards"] else ""
        print(f"\n[{idx}] ({h['layer']}) {h['id']} — {h['title']}")
        print(f"    文件: {h['path']}{stds}")
        if h["source"]:
            print(f"    来源: {h['source']}")
        if h["snippet"]:
            print(f"    摘要: {h['snippet']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
