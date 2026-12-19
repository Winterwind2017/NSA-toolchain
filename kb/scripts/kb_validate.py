#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""非标自动化项目知识库体检与一致性校验脚本。

校验项：
  1. L2/L3 JSON 语法与必填元数据字段（schema_version/id/title/layer/tags/source/confidence）
  2. L4 Markdown Frontmatter 完整性（id/title/layer/tags/source）
  3. 全库 ID 唯一性（零重复）
  4. L3 引用的工作区内脚本路径（如 render_page.py）真实存在
  5. manifest.json 与 kb.sqlite 存在且 sha256 与磁盘文件完全一致（防索引过期）
"""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path
from typing import List

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import kb_index  # noqa: E402

KB_DIR = kb_index.KB_DIR
REPO_ROOT = kb_index.REPO_ROOT

REQUIRED_JSON_KEYS = ("schema_version", "id", "title", "layer", "tags", "source", "confidence")
REQUIRED_L4_META = ("id", "title", "layer", "tags", "source")


def validate() -> List[str]:
    errors: List[str] = []

    # 1. Validate L2 & L3 JSON files
    for sub, expected_layer in [("02_standards_data", "L2"), ("03_references", "L3")]:
        d = KB_DIR / sub
        if not d.is_dir():
            errors.append(f"缺少目录: kb/{sub}")
            continue
        for p in sorted(d.rglob("*.json")):
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except Exception as exc:
                errors.append(f"JSON 解析失败 {p}: {exc}")
                continue
            for k in REQUIRED_JSON_KEYS:
                if k not in data:
                    errors.append(f"缺少必填字段 '{k}': {kb_index.rel_posix(p)}")
            if data.get("layer") != expected_layer:
                errors.append(f"layer 应为 {expected_layer}，实际为 {data.get('layer')}: {kb_index.rel_posix(p)}")
            if "render_script" in data:
                rs = REPO_ROOT / data["render_script"]
                if not rs.is_file():
                    errors.append(f"引用的脚本不存在: {data['render_script']}")

    # 2. Validate L4 Markdown frontmatter
    l4_dir = KB_DIR / "04_cases_and_lessons"
    if not l4_dir.is_dir():
        errors.append("缺少目录: kb/04_cases_and_lessons")
    else:
        for p in sorted(l4_dir.rglob("*.md")):
            text = p.read_text(encoding="utf-8", errors="replace")
            meta, _ = kb_index.parse_frontmatter(text)
            for k in REQUIRED_L4_META:
                if not meta.get(k):
                    errors.append(f"L4 文档缺少 frontmatter '{k}': {kb_index.rel_posix(p)}")
            if meta.get("layer") and meta.get("layer") != "L4":
                errors.append(f"L4 文档 layer 应为 L4: {kb_index.rel_posix(p)}")

    # 3. Validate unique IDs & freshness against manifest.json + kb.sqlite
    live_docs = kb_index.collect_documents()
    seen_ids = {}
    for d in live_docs:
        if d["id"] in seen_ids:
            errors.append(f"重复 ID '{d['id']}': {seen_ids[d['id']]} 与 {d['path']}")
        seen_ids[d["id"]] = d["path"]

    if not kb_index.MANIFEST_PATH.is_file():
        errors.append("缺少 kb/manifest.json（请先运行 python kb/scripts/kb_index.py）")
    else:
        manifest = json.loads(kb_index.MANIFEST_PATH.read_text(encoding="utf-8"))
        m_map = {e["id"]: e for e in manifest.get("documents", [])}
        l_map = {d["id"]: d for d in live_docs}
        if set(m_map.keys()) != set(l_map.keys()):
            missing = sorted(set(l_map.keys()) - set(m_map.keys()))
            extra = sorted(set(m_map.keys()) - set(l_map.keys()))
            errors.append(f"manifest.json 与磁盘不同步（未入库={missing[:5]}，多余={extra[:5]}）")
        else:
            for doc_id, ld in l_map.items():
                if m_map[doc_id].get("sha256") != ld["sha256"]:
                    errors.append(f"索引已过期（内容已变更）: {doc_id} ({ld['path']})")

    if not kb_index.DB_PATH.is_file():
        errors.append("缺少 kb/kb.sqlite（请先运行 python kb/scripts/kb_index.py）")
    else:
        conn = sqlite3.connect(str(kb_index.DB_PATH))
        try:
            cnt = conn.execute("SELECT COUNT(*) FROM docs").fetchone()[0]
            if cnt != len(live_docs):
                errors.append(f"kb.sqlite 文档数 ({cnt}) 与磁盘 ({len(live_docs)}) 不一致")
        finally:
            conn.close()

    return errors


def main() -> int:
    errors = validate()
    if errors:
        print(f"KB 校验失败（共 {len(errors)} 项错误）：")
        for e in errors:
            print(f"  - {e}")
        return 1
    manifest = json.loads(kb_index.MANIFEST_PATH.read_text(encoding="utf-8"))
    print(f"KB 校验通过：共 {manifest['total_docs']} 条记录 {manifest['by_layer']}，0 错误。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
