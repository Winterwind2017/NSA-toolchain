"""不打开 SolidWorks，把同一实体写成 STEP、IGES、BREP、STL、OBJ、GLB。

几何来自本机已有的 cadquery / OpenCASCADE。通过与否看读回的体积或包围盒，
以及文件自己的 SHA-256，不看写出函数的返回值。
"""

from __future__ import annotations

import hashlib
import json
import os
import struct
from typing import Dict, List, Sequence, Tuple

from .parts import BrepError, Part, read_step, to_step, to_stl

FORMATS = ("step", "iges", "brep", "stl", "obj", "glb")
_EXT = {
    "step": ".step",
    "iges": ".igs",
    "brep": ".brep",
    "stl": ".stl",
    "obj": ".obj",
    "glb": ".glb",
}


def _shape(part: Part):
    solid = part.obj.val() if hasattr(part.obj, "val") else part.obj
    wrapped = getattr(solid, "wrapped", None)
    if wrapped is None:
        raise BrepError("零件没有 OpenCASCADE 实体")
    return wrapped


def _volume(shape) -> float:
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps

    props = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, props)
    return float(props.Mass())


def _safe_name(name: str) -> str:
    cleaned = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in str(name).strip())
    return cleaned or "part"


def _write_iges(shape, path: str) -> None:
    from OCP.IGESControl import IGESControl_Writer

    writer = IGESControl_Writer()
    if not writer.AddShape(shape):
        raise BrepError("IGES 没有收下这个实体")
    writer.ComputeModel()
    if not writer.Write(path):
        raise BrepError("IGES 没有写成文件")


def _write_brep(shape, path: str) -> None:
    from OCP.BRepTools import BRepTools

    if not BRepTools.Write_s(shape, path):
        raise BrepError("BREP 没有写成文件")


def _mesh(part: Part, tolerance: float = 0.1):
    solid = part.obj.val() if hasattr(part.obj, "val") else part.obj
    verts, tris = solid.tessellate(float(tolerance))
    points = [(float(v.x), float(v.y), float(v.z)) for v in verts]
    faces = [tuple(int(i) for i in tri) for tri in tris]
    if len(points) < 3 or not faces:
        raise BrepError("三角化没有得到网格")
    return points, faces


def _write_obj(points: Sequence[Tuple[float, float, float]],
               faces: Sequence[Tuple[int, int, int]], path: str) -> None:
    lines = ["# nsa open mesh"]
    for x, y, z in points:
        lines.append("v %.6f %.6f %.6f" % (x, y, z))
    for a, b, c in faces:
        lines.append("f %d %d %d" % (a + 1, b + 1, c + 1))
    with open(path, "w", encoding="ascii", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")


def _write_glb(points: Sequence[Tuple[float, float, float]],
               faces: Sequence[Tuple[int, int, int]], path: str) -> None:
    flat: List[float] = []
    for point in points:
        flat.extend(point)
    indices: List[int] = []
    for face in faces:
        indices.extend(face)
    pos = struct.pack("<%df" % len(flat), *flat)
    idx = struct.pack("<%dI" % len(indices), *indices)
    blob = pos + idx
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    zs = [point[2] for point in points]
    payload = {
        "asset": {"version": "2.0", "generator": "nsa"},
        "buffers": [{"byteLength": len(blob)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": len(pos), "target": 34962},
            {"buffer": 0, "byteOffset": len(pos), "byteLength": len(idx), "target": 34963},
        ],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": len(points),
             "type": "VEC3",
             "min": [min(xs), min(ys), min(zs)],
             "max": [max(xs), max(ys), max(zs)]},
            {"bufferView": 1, "componentType": 5125, "count": len(indices),
             "type": "SCALAR"},
        ],
        "meshes": [{"primitives": [{
            "attributes": {"POSITION": 0}, "indices": 1, "mode": 4}]}],
        "nodes": [{"mesh": 0}],
        "scenes": [{"nodes": [0]}],
        "scene": 0,
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    raw += b" " * ((4 - len(raw) % 4) % 4)
    blob += b"\0" * ((4 - len(blob) % 4) % 4)
    chunks = struct.pack("<I4s", len(raw), b"JSON") + raw
    chunks += struct.pack("<I4s", len(blob), b"BIN\0") + blob
    header = struct.pack("<4sII", b"glTF", 2, 12 + len(chunks))
    with open(path, "wb") as handle:
        handle.write(header + chunks)


def _extents(xs: Sequence[float], ys: Sequence[float], zs: Sequence[float]) -> Dict[str, float]:
    return {
        "xlen": max(xs) - min(xs),
        "ylen": max(ys) - min(ys),
        "zlen": max(zs) - min(zs),
    }


def _stl_points(data: bytes):
    if b"facet normal" in data[:400]:
        text = data.decode("latin-1", "replace")
        xs, ys, zs = [], [], []
        for line in text.splitlines():
            parts = line.split()
            if len(parts) >= 4 and parts[0] == "vertex":
                xs.append(float(parts[1]))
                ys.append(float(parts[2]))
                zs.append(float(parts[3]))
        return xs, ys, zs
    if len(data) < 84:
        raise BrepError("STL 太短，读不出三角面")
    count = struct.unpack_from("<I", data, 80)[0]
    need = 84 + count * 50
    if count < 1 or len(data) < need:
        raise BrepError("STL 三角面数量和文件长度对不上")
    xs, ys, zs = [], [], []
    for index in range(count):
        base = 84 + index * 50 + 12
        for corner in range(3):
            x, y, z = struct.unpack_from("<fff", data, base + corner * 12)
            xs.append(x)
            ys.append(y)
            zs.append(z)
    return xs, ys, zs


def _obj_points(data: bytes):
    xs, ys, zs = [], [], []
    faces = 0
    for line in data.decode("ascii", "replace").splitlines():
        parts = line.split()
        if len(parts) >= 4 and parts[0] == "v":
            xs.append(float(parts[1]))
            ys.append(float(parts[2]))
            zs.append(float(parts[3]))
        elif parts and parts[0] == "f":
            faces += 1
    if faces < 1:
        raise BrepError("OBJ 里没有面")
    return xs, ys, zs


def _glb_extents(data: bytes) -> Dict[str, float]:
    if not data.startswith(b"glTF"):
        raise BrepError("GLB 文件头不是 glTF")
    if len(data) < 20:
        raise BrepError("GLB 太短")
    _magic, version, total = struct.unpack_from("<4sII", data, 0)
    if version != 2 or total != len(data):
        raise BrepError("GLB 版本或长度不对")
    chunk_len, chunk_type = struct.unpack_from("<I4s", data, 12)
    if chunk_type != b"JSON":
        raise BrepError("GLB 第一段不是 JSON")
    payload = json.loads(data[20:20 + chunk_len])
    accessor = payload["accessors"][0]
    low = accessor["min"]
    high = accessor["max"]
    if accessor.get("count", 0) < 3 or payload["accessors"][1].get("count", 0) < 3:
        raise BrepError("GLB 网格是空的")
    return {"xlen": high[0] - low[0], "ylen": high[1] - low[1], "zlen": high[2] - low[2]}


def read_open_file(path: str, kind: str) -> Dict[str, object]:
    """从已经写好的文件读回体积或包围盒，并计算 SHA-256。"""
    if kind not in FORMATS:
        raise BrepError("不认识的格式：%s" % kind)
    if not os.path.isfile(path):
        raise BrepError("文件不存在：%s" % path)
    data = open(path, "rb").read()
    out: Dict[str, object] = {
        "path": path,
        "kind": kind,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }
    if len(data) < 1:
        raise BrepError("%s 是空文件" % kind)
    if kind == "step":
        if not data.startswith(b"ISO-10303-21"):
            raise BrepError("STEP 文件头不是 ISO-10303-21")
        back = read_step(path)
        out["volume"] = float(back["volume"])
        out["solids"] = int(back["solids"])
    elif kind == "iges":
        line = data.splitlines()[0] if data.splitlines() else b""
        if len(line) < 73 or line[72:73] != b"S":
            raise BrepError("IGES 首行不是起始段")
        from OCP.IGESControl import IGESControl_Reader

        reader = IGESControl_Reader()
        reader.ReadFile(path)
        if int(reader.TransferRoots()) < 1:
            raise BrepError("IGES 没有读回实体")
        out["volume"] = _volume(reader.OneShape())
    elif kind == "brep":
        if not data.startswith(b"DBRep_DrawableShape"):
            raise BrepError("BREP 文件头不是 OpenCASCADE 拓扑")
        from OCP.BRep import BRep_Builder
        from OCP.BRepTools import BRepTools
        from OCP.TopoDS import TopoDS_Shape

        loaded = TopoDS_Shape()
        if not BRepTools.Read_s(loaded, path, BRep_Builder()):
            raise BrepError("BREP 读回失败")
        out["volume"] = _volume(loaded)
    elif kind == "stl":
        xs, ys, zs = _stl_points(data)
        out["extents"] = _extents(xs, ys, zs)
        out["triangles"] = len(xs) // 3
    elif kind == "obj":
        xs, ys, zs = _obj_points(data)
        out["extents"] = _extents(xs, ys, zs)
    elif kind == "glb":
        out["extents"] = _glb_extents(data)
    return out


def judge_open_export(records: Dict[str, Dict[str, object]],
                      expected_volume: float,
                      expected_bbox: Dict[str, float],
                      tol_volume: float = 0.1,
                      tol_mm: float = 0.05) -> Dict[str, object]:
    """六种格式都非空、哈希齐、实体体积一致、网格包围盒一致。"""
    checks: Dict[str, bool] = {}
    hashes = []
    for kind in FORMATS:
        rec = records.get(kind) or {}
        size = int(rec.get("bytes") or 0)
        digest = str(rec.get("sha256") or "")
        checks["%s_nonempty" % kind] = size > 0
        checks["%s_sha256" % kind] = len(digest) == 64 and all(
            ch in "0123456789abcdef" for ch in digest)
        hashes.append(digest)
        if kind in ("step", "iges", "brep"):
            volume = rec.get("volume")
            checks["%s_volume" % kind] = (
                isinstance(volume, (int, float))
                and abs(float(volume) - expected_volume) <= tol_volume)
        else:
            extents = rec.get("extents") or {}
            checks["%s_bbox" % kind] = all(
                abs(float(extents.get(key, 0.0)) - float(expected_bbox[key])) <= tol_mm
                for key in ("xlen", "ylen", "zlen"))
    checks["distinct_files"] = len(set(hashes)) == len(FORMATS)
    return {"ok": all(checks.values()), "checks": checks}


def export_open_formats(part: Part, directory: str) -> Dict[str, object]:
    """把同一个零件写到 directory。文件名用零件名加格式后缀。"""
    if not isinstance(part, Part):
        raise BrepError("part 需要是 acadkit.brep.parts.Part")
    os.makedirs(directory, exist_ok=True)
    stem = _safe_name(part.name)
    shape = _shape(part)
    points, faces = _mesh(part)
    paths = {kind: os.path.join(directory, stem + _EXT[kind]) for kind in FORMATS}
    to_step(part, paths["step"])
    _write_iges(shape, paths["iges"])
    _write_brep(shape, paths["brep"])
    to_stl(part, paths["stl"])
    _write_obj(points, faces, paths["obj"])
    _write_glb(points, faces, paths["glb"])
    records = {kind: read_open_file(paths[kind], kind) for kind in FORMATS}
    bbox = part.bbox()
    judged = judge_open_export(records, part.volume(), bbox)
    return {
        "ok": judged["ok"],
        "tool": "export_open_formats",
        "api": "cadquery/OpenCASCADE，不打开 SolidWorks",
        "checks": judged["checks"],
        "files": records,
        "detail": {
            "volume": part.volume(),
            "bbox": {"xlen": bbox["xlen"], "ylen": bbox["ylen"], "zlen": bbox["zlen"]},
            "sha256": {kind: records[kind]["sha256"] for kind in FORMATS},
        },
    }
