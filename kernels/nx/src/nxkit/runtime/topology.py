# -*- coding: utf-8 -*-
"""稳定几何拓扑寻址（Stable Topology ID & 语义选择器）。

彻底解决 NX `body.GetEdges()` / `body.GetFaces()` 返回顺序不稳定（PITFALLS #11）的问题：
基于面类型、外法向、平面偏置、半径、包围盒与邻接关系计算确定性 SHA-1 签名，
并支持按法向/坐标范围/半径/长度/近点进行语义选择。
"""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any

import NXOpen
import NXOpen.UF


UF_FACE_TYPE_NAMES: dict[int, str] = {
    16: "cylindrical",
    17: "conical",
    18: "spherical",
    19: "toroidal",
    20: "swept",
    22: "planar",
    23: "blending",
    43: "bsurface",
    65: "offset",
    66: "foreign",
}


def _round_vec(vals, digits: int = 5) -> list[float]:
    return [round(float(v), digits) for v in vals]


def _unit_vec(vals) -> list[float]:
    mag = math.sqrt(sum(float(v) ** 2 for v in vals))
    if mag <= 1.0e-12:
        return [0.0, 0.0, 0.0]
    return [float(v) / mag for v in vals]


def _stable_id(kind: str, payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return "%s:%s" % (kind, hashlib.sha1(raw).hexdigest()[:20])


def inspect_body_topology(body) -> dict[str, Any]:
    """提取实体全部面与边的稳定拓扑记录（含 stable_id 与几何特征）。"""
    ufm = NXOpen.UF.UFSession.GetUFSession().Modeling
    faces = []
    face_by_tag: dict[int, str] = {}
    face_objs: list = []

    for idx, face in enumerate(body.GetFaces()):
        ft, pt, dr, box, rad, minor_rad, norm_dir = ufm.AskFaceData(int(face.Tag))
        normal = _unit_vec([float(v) * int(norm_dir) for v in dr])
        bounds = [float(v) for v in box]
        spans = [abs(bounds[i + 3] - bounds[i]) for i in range(3)]
        s_sorted = sorted(spans, reverse=True)
        area_proxy = s_sorted[0] * s_sorted[1]
        plane_offset = sum(normal[i] * float(pt[i]) for i in range(3))
        center = [(bounds[i] + bounds[i + 3]) * 0.5 for i in range(3)]
        identity = {
            "uf_type": int(ft),
            "normal": _round_vec(normal, 4),
            "plane_offset": round(plane_offset, 4),
            "radius": round(float(rad), 4),
            "minor_radius": round(float(minor_rad), 4),
            "bounds": _round_vec(bounds, 4),
        }
        sid = _stable_id("face", identity)
        face_by_tag[int(face.Tag)] = sid
        face_objs.append(face)
        faces.append({
            "index": idx,
            "tag": int(face.Tag),
            "journal_id": getattr(face, "JournalIdentifier", ""),
            "stable_id": sid,
            "uf_type": int(ft),
            "type_name": UF_FACE_TYPE_NAMES.get(int(ft), "other_%d" % int(ft)),
            "point": _round_vec(pt, 5),
            "center": _round_vec(center, 5),
            "normal": _round_vec(normal, 5),
            "plane_offset": round(plane_offset, 5),
            "radius": round(float(rad), 5),
            "minor_radius": round(float(minor_rad), 5),
            "bounds": _round_vec(bounds, 5),
            "edge_count": len(list(face.GetEdges())),
            "area_proxy": round(area_proxy, 4),
        })

    edges = []
    edge_objs: list = []
    for idx, edge in enumerate(body.GetEdges()):
        v1, v2 = edge.GetVertices()
        p1 = [float(v1.X), float(v1.Y), float(v1.Z)]
        p2 = [float(v2.X), float(v2.Y), float(v2.Z)]
        delta = [p2[i] - p1[i] for i in range(3)]
        length = math.sqrt(sum(x * x for x in delta))
        direction = _unit_vec(delta)
        midpoint = [(p1[i] + p2[i]) * 0.5 for i in range(3)]
        adj = sorted(face_by_tag.get(int(f.Tag), "") for f in edge.GetFaces())
        ordered_pts = sorted([_round_vec(p1, 4), _round_vec(p2, 4)])
        etype = int(getattr(edge.SolidEdgeType, "value", edge.SolidEdgeType))
        identity = {
            "edge_type": etype,
            "vertices": ordered_pts,
            "adjacent_faces": adj,
        }
        sid = _stable_id("edge", identity)
        edge_objs.append(edge)
        edges.append({
            "index": idx,
            "tag": int(edge.Tag),
            "journal_id": getattr(edge, "JournalIdentifier", ""),
            "stable_id": sid,
            "edge_type": etype,
            "start": _round_vec(p1, 5),
            "end": _round_vec(p2, 5),
            "midpoint": _round_vec(midpoint, 5),
            "direction": _round_vec(direction, 5),
            "length": round(length, 5),
            "adjacent_faces": adj,
        })

    return {
        "body_tag": int(body.Tag),
        "face_count": len(faces),
        "edge_count": len(edges),
        "faces": faces,
        "edges": edges,
        "_face_objs": face_objs,
        "_edge_objs": edge_objs,
    }


def _match_face(rec: dict[str, Any], sel: dict[str, Any], tol: float) -> bool:
    if "stable_id" in sel and rec["stable_id"] != sel["stable_id"]:
        return False
    if "journal_id" in sel and rec["journal_id"] != sel["journal_id"]:
        return False
    if "type_name" in sel and rec["type_name"] != str(sel["type_name"]).lower():
        return False
    if "uf_type" in sel and rec["uf_type"] != int(sel["uf_type"]):
        return False
    if "normal" in sel:
        want_n = _unit_vec(sel["normal"])
        dot = sum(rec["normal"][i] * want_n[i] for i in range(3))
        if dot < 1.0 - max(tol, 1e-3):
            return False
    if "plane_offset" in sel:
        if abs(rec["plane_offset"] - float(sel["plane_offset"])) > tol:
            return False
    if "radius" in sel:
        if abs(rec["radius"] - float(sel["radius"])) > tol:
            return False
    if "min_area" in sel and rec["area_proxy"] < float(sel["min_area"]) - tol:
        return False
    if "max_area" in sel and rec["area_proxy"] > float(sel["max_area"]) + tol:
        return False
    b = rec["bounds"]
    for axis, idx in (("x", 0), ("y", 1), ("z", 2)):
        if (axis + "_min") in sel and b[idx] < float(sel[axis + "_min"]) - tol:
            return False
        if (axis + "_max") in sel and b[idx + 3] > float(sel[axis + "_max"]) + tol:
            return False
        if (axis + "_eq") in sel:
            target = float(sel[axis + "_eq"])
            if abs(b[idx] - target) > tol or abs(b[idx + 3] - target) > tol:
                return False
    if "near_point" in sel:
        np = [float(v) for v in sel["near_point"]]
        dist = math.sqrt(sum((rec["center"][i] - np[i]) ** 2 for i in range(3)))
        if dist > float(sel.get("near_radius", max(tol * 10, 1.0))):
            return False
    return True


def _match_edge(rec: dict[str, Any], sel: dict[str, Any], tol: float) -> bool:
    if "stable_id" in sel and rec["stable_id"] != sel["stable_id"]:
        return False
    if "journal_id" in sel and rec["journal_id"] != sel["journal_id"]:
        return False
    if "length" in sel and abs(rec["length"] - float(sel["length"])) > tol:
        return False
    if "min_length" in sel and rec["length"] < float(sel["min_length"]) - tol:
        return False
    if "max_length" in sel and rec["length"] > float(sel["max_length"]) + tol:
        return False
    if "direction" in sel:
        want_d = _unit_vec(sel["direction"])
        dot = abs(sum(rec["direction"][i] * want_d[i] for i in range(3)))
        if dot < 1.0 - max(tol, 1e-3):
            return False
    p1, p2 = rec["start"], rec["end"]
    for axis, idx in (("x", 0), ("y", 1), ("z", 2)):
        if (axis + "_eq") in sel:
            target = float(sel[axis + "_eq"])
            if abs(p1[idx] - target) > tol or abs(p2[idx] - target) > tol:
                return False
        if (axis + "_min") in sel and min(p1[idx], p2[idx]) < float(sel[axis + "_min"]) - tol:
            return False
        if (axis + "_max") in sel and max(p1[idx], p2[idx]) > float(sel[axis + "_max"]) + tol:
            return False
    if "near_point" in sel:
        np = [float(v) for v in sel["near_point"]]
        dist = math.sqrt(sum((rec["midpoint"][i] - np[i]) ** 2 for i in range(3)))
        if dist > float(sel.get("near_radius", max(tol * 10, 1.0))):
            return False
    return True


def resolve_topology(
    body,
    kind: str,
    selector: dict[str, Any],
    unique: bool = True,
) -> dict[str, Any]:
    """按语义选择器解析面/边，返回匹配对象列表与脱敏记录。"""
    kind_l = str(kind).strip().lower()
    if kind_l not in ("face", "edge"):
        raise ValueError("kind must be 'face' or 'edge'")
    if not isinstance(selector, dict):
        raise ValueError("selector must be a dict")
    tol = float(selector.get("tolerance", 0.05))
    topo = inspect_body_topology(body)

    if kind_l == "face":
        recs, objs = topo["faces"], topo["_face_objs"]
        matcher = _match_face
    else:
        recs, objs = topo["edges"], topo["_edge_objs"]
        matcher = _match_edge

    # 支持直接按 index 兼容（显式声明时）
    if "index" in selector:
        idx = int(selector["index"])
        if idx < 0 or idx >= len(objs):
            raise IndexError("%s index %d out of range [0,%d)" % (kind_l, idx, len(objs)))
        return {"records": [recs[idx]], "objects": [objs[idx]]}

    matched_recs, matched_objs = [], []
    for rec, obj in zip(recs, objs):
        if matcher(rec, selector, tol):
            matched_recs.append(rec)
            matched_objs.append(obj)

    # 支持按 rank 挑选（例如 largest / top_z / longest）
    rank = selector.get("rank")
    if matched_recs and rank:
        pairs = list(zip(matched_recs, matched_objs))
        if rank == "largest" and kind_l == "face":
            pairs.sort(key=lambda x: -x[0]["area_proxy"])
            pairs = pairs[:1]
        elif rank == "longest" and kind_l == "edge":
            pairs.sort(key=lambda x: -x[0]["length"])
            pairs = pairs[:1]
        elif rank == "highest_z":
            key_fn = (lambda r: -r["center"][2]) if kind_l == "face" else (lambda r: -r["midpoint"][2])
            pairs.sort(key=lambda x: key_fn(x[0]))
            pairs = pairs[:1]
        elif rank == "lowest_z":
            key_fn = (lambda r: r["center"][2]) if kind_l == "face" else (lambda r: r["midpoint"][2])
            pairs.sort(key=lambda x: key_fn(x[0]))
            pairs = pairs[:1]
        matched_recs = [p[0] for p in pairs]
        matched_objs = [p[1] for p in pairs]

    if not matched_recs:
        raise LookupError("No %s matched selector=%r (total=%d)" % (kind_l, selector, len(recs)))
    if unique and len(matched_recs) != 1:
        raise LookupError(
            "Expected unique %s match for selector=%r, got %d matches: %r"
            % (kind_l, selector, len(matched_recs), [r["stable_id"] for r in matched_recs[:5]])
        )
    return {"records": matched_recs, "objects": matched_objs}


def public_topology(topo: dict[str, Any]) -> dict[str, Any]:
    """剔除内部 NXOpen 对象引用，返回纯 JSON 友好字典。"""
    return {k: v for k, v in topo.items() if not k.startswith("_")}
