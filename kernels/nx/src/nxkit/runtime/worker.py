# -*- coding: utf-8 -*-
"""无头常驻 NX Worker（运行在 `run_journal.exe -nx` 进程内）。

设计目标：
- 冷启动仅付出一次（~12s），之后保持本地 `127.0.0.1` TCP/JSON-RPC 单线程循环，
  每条有状态建模 / 拓扑查询 / 表达式修改 / Feature Graph / 导出命令耗时降至 50–300 ms；
- 强安全边界：仅绑定回环地址 + 强制每会话随机 Token（HMAC 常量时间比对）+
  请求字节上限 + 工作区路径防穿越；
- 进程零污染：不触碰用户交互式 `ugraf.exe`，支持空闲超时自动退出与优雅 `shutdown`。
"""

from __future__ import annotations

import hmac
import io
import json
import os
import select
import socket
import sys
import time
import traceback

import NXOpen
import NXOpen.Features


MAX_REQUEST_BYTES = 8 * 1024 * 1024
MAX_OUTPUT_CHARS = 16000
IDLE_TIMEOUT_SEC = 1800.0  # 默认空闲 30 分钟自动退出防常驻泄漏


def _send(sock, payload: dict) -> None:
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    sock.sendall(raw + b"\n")


def _recv(sock) -> dict:
    buf = bytearray()
    while True:
        chunk = sock.recv(65536)
        if not chunk:
            raise RuntimeError("client closed socket before newline")
        nl = chunk.find(b"\n")
        buf.extend(chunk if nl < 0 else chunk[:nl])
        if len(buf) > MAX_REQUEST_BYTES:
            raise RuntimeError("request exceeded %d bytes" % MAX_REQUEST_BYTES)
        if nl >= 0:
            break
    msg = json.loads(bytes(buf).decode("utf-8"))
    if not isinstance(msg, dict):
        raise ValueError("request must be JSON object")
    return msg


def _safe_path(workdir: str, raw_path: str, allow_abs: bool = True) -> str:
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise ValueError("path must be a non-empty string")
    raw_path = raw_path.strip()
    if "\0" in raw_path:
        raise ValueError("path contains null byte")
    wd = os.path.abspath(workdir)
    if os.path.isabs(raw_path):
        if not allow_abs:
            raise PermissionError("absolute paths are disabled in strict sandbox mode")
        return os.path.abspath(raw_path)
    target = os.path.abspath(os.path.join(wd, raw_path))
    if os.path.commonpath([wd, target]) != wd:
        raise PermissionError("relative path escapes workspace: %r" % raw_path)
    return target


def _work_part():
    w = NXOpen.Session.GetSession().Parts.Work
    if w is None or getattr(w, "Tag", 0) == 0:
        raise RuntimeError("No active work part. Call part_new or part_open first.")
    return w


def _live_bodies(part) -> list:
    try:
        return list(part.Bodies)
    except Exception:
        return []


def _part_info(part) -> dict:
    bodies = _live_bodies(part)
    u = part.UnitCollection.FindObject("MilliMeter")
    vol, area, centroid = 0.0, 0.0, None
    if bodies:
        try:
            mb = part.MeasureManager.NewMassProperties([u], 0.99, bodies)
            vol = round(float(mb.Volume), 4)
            area = round(float(mb.Area), 4)
            c = mb.Centroid
            centroid = [round(float(c.X), 4), round(float(c.Y), 4), round(float(c.Z), 4)]
        except Exception:
            pass
    feats = []
    for f in part.Features:
        feats.append({
            "name": getattr(f, "Name", ""),
            "journal_id": getattr(f, "JournalIdentifier", ""),
            "type": getattr(f, "FeatureType", ""),
        })
        if len(feats) >= 200:
            break
    return {
        "name": getattr(part, "Leaf", str(part.Name)),
        "full_path": getattr(part, "FullPath", None),
        "tag": int(part.Tag),
        "body_count": len(bodies),
        "volume_mm3": vol,
        "area_mm2": area,
        "centroid": centroid,
        "feature_count": len(feats),
        "features": feats,
    }


def _make_dispatcher(config: dict):
    from nxkit.runtime import actions, feature_graph, topology

    workdir = os.path.abspath(config["workdir"])
    os.makedirs(workdir, exist_ok=True)
    allow_abs = bool(config.get("allow_abs_paths", True))
    allow_exec = bool(config.get("allow_exec", False))
    started_at = time.time()
    stats = {"processed": 0}
    exec_ns = {"__name__": "__nxkit_daemon_exec__"}

    def op_ping(_params):
        s = NXOpen.Session.GetSession()
        w = s.Parts.Work
        return {
            "ok": True,
            "mode": "headless_daemon",
            "pid": os.getpid(),
            "uptime_s": round(time.time() - started_at, 2),
            "processed": stats["processed"],
            "workdir": workdir,
            "work_part": getattr(w, "Leaf", None) if (w and getattr(w, "Tag", 0) != 0) else None,
            "open_parts": len(list(s.Parts)),
            "python": sys.version.split()[0],
        }

    def op_part_new(params):
        s = NXOpen.Session.GetSession()
        name = str(params.get("file_name") or params.get("name") or ("part_%d.prt" % (int(time.time() * 1000) % 100000)))
        if not name.lower().endswith(".prt"):
            name += ".prt"
        path = _safe_path(workdir, name, allow_abs=allow_abs)
        if os.path.exists(path):
            if params.get("overwrite", True):
                os.remove(path)
            else:
                raise FileExistsError("Part already exists: %s" % path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        u_str = str(params.get("units", "mm")).lower()
        units = NXOpen.Part.Units.Inches if u_str in ("in", "inch", "inches") else NXOpen.Part.Units.Millimeters
        part = s.Parts.NewDisplay(path, units)
        s.Parts.SetWork(part)
        return _part_info(part)

    def op_part_open(params):
        s = NXOpen.Session.GetSession()
        path = _safe_path(workdir, params["path"], allow_abs=allow_abs)
        if not os.path.isfile(path):
            raise FileNotFoundError("Part not found: %s" % path)
        res = s.Parts.OpenActiveDisplay(path, NXOpen.DisplayPartOption.AllowAdditional)
        part = res[0] if isinstance(res, (tuple, list)) else res
        s.Parts.SetWork(part)
        return _part_info(part)

    def op_part_save(params):
        w = _work_part()
        target = params.get("path")
        if target:
            out_p = _safe_path(workdir, target, allow_abs=allow_abs)
            if os.path.exists(out_p):
                os.remove(out_p)
            os.makedirs(os.path.dirname(out_p), exist_ok=True)
            w.SaveAs(out_p)
            saved = out_p
        else:
            st = w.Save(
                NXOpen.BasePart.SaveComponents.TrueValue,
                NXOpen.BasePart.CloseAfterSave.FalseValue,
            )
            st.Dispose()
            saved = getattr(w, "FullPath", None)
        return {
            "saved_path": saved,
            "exists": bool(saved and os.path.isfile(saved)),
            "bytes": os.path.getsize(saved) if (saved and os.path.isfile(saved)) else 0,
        }

    def op_part_close(params):
        s = NXOpen.Session.GetSession()
        if params.get("all", False):
            closed = 0
            for p in list(s.Parts):
                try:
                    p.Close(
                        NXOpen.BasePart.CloseWholeTree.TrueValue,
                        NXOpen.BasePart.CloseModified.CloseModified,
                        None,
                    )
                    closed += 1
                except Exception:
                    pass
            return {"closed_count": closed}
        w = _work_part()
        name = getattr(w, "Leaf", str(w.Name))
        w.Close(
            NXOpen.BasePart.CloseWholeTree.TrueValue,
            NXOpen.BasePart.CloseModified.CloseModified,
            None,
        )
        return {"closed": name}

    def op_part_summary(_params):
        return _part_info(_work_part())

    def op_inspect_topology(params):
        w = _work_part()
        bodies = _live_bodies(w)
        idx = int(params.get("body_index", 0))
        if idx < 0 or idx >= len(bodies):
            raise IndexError("body_index %d out of range [0,%d)" % (idx, len(bodies)))
        return topology.public_topology(topology.inspect_body_topology(bodies[idx]))

    def op_resolve_topology(params):
        w = _work_part()
        bodies = _live_bodies(w)
        idx = int(params.get("body_index", 0))
        if idx < 0 or idx >= len(bodies):
            raise IndexError("body_index %d out of range [0,%d)" % (idx, len(bodies)))
        res = topology.resolve_topology(
            bodies[idx],
            kind=params["kind"],
            selector=params["selector"],
            unique=bool(params.get("unique", True)),
        )
        return {"count": len(res["records"]), "matches": res["records"]}

    def op_list_expressions(_params):
        w = _work_part()
        rows = []
        for expr in w.Expressions:
            try:
                rows.append({
                    "name": expr.Name,
                    "formula": expr.RightHandSide,
                    "value": float(expr.Value),
                })
            except Exception:
                rows.append({"name": expr.Name, "formula": expr.RightHandSide, "value": None})
            if len(rows) >= 300:
                break
        return {"count": len(rows), "expressions": rows}

    def op_set_expression(params):
        s = NXOpen.Session.GetSession()
        w = _work_part()
        mark = s.SetUndoMark(NXOpen.Session.MarkVisibility.Visible, "nxkit_set_expression")
        try:
            expr = w.Expressions.FindObject(str(params["name"]))
            old_rhs = expr.RightHandSide
            old_val = float(expr.Value)
            expr.RightHandSide = str(params["formula"])
            errs = int(s.UpdateManager.DoUpdate(mark))
            if errs != 0 and params.get("rollback_on_error", True):
                s.UndoToMark(mark, None)
                raise RuntimeError("Update failed with %d errors; rolled back" % errs)
            return {
                "name": expr.Name,
                "old_formula": old_rhs,
                "old_value": old_val,
                "new_formula": expr.RightHandSide,
                "new_value": float(expr.Value),
                "update_errors": errs,
            }
        except Exception:
            if params.get("rollback_on_error", True):
                try:
                    s.UndoToMark(mark, None)
                except Exception:
                    pass
            raise

    def op_undo(_params):
        s = NXOpen.Session.GetSession()
        s.UndoToLastVisibleMark()
        return {"undone": True}

    def op_feature_graph(params):
        use_active = bool(params.get("use_active_part", False))
        part = _work_part() if use_active else None
        wd = _safe_path(workdir, params["workdir"], allow_abs=allow_abs) if params.get("workdir") else workdir
        return feature_graph.execute_feature_graph(
            spec=params["spec"],
            part=part,
            workdir=wd,
            atomic=bool(params.get("atomic", True)),
            allow_abs=allow_abs,
        )

    def op_run_cap(params):
        action_name = str(params["action"])
        cap_params = params.get("params") or {}
        wd = _safe_path(workdir, params["workdir"], allow_abs=allow_abs) if params.get("workdir") else workdir
        os.makedirs(wd, exist_ok=True)
        rec = {"id": params.get("id", action_name), "reads": {}, "errors": []}
        t0 = time.time()
        reads = actions.run(action_name, cap_params, wd, rec)
        return {"id": rec["id"], "action": action_name, "reads": reads, "seconds": round(time.time() - t0, 3)}

    def op_run_batch(params):
        wd = _safe_path(workdir, params["workdir"], allow_abs=allow_abs) if params.get("workdir") else workdir
        os.makedirs(wd, exist_ok=True)
        out = []
        for item in params.get("caps") or []:
            t0 = time.time()
            rec = {"id": item["id"], "ok": False, "reads": {}, "errors": [], "seconds": 0.0}
            try:
                rec["reads"] = actions.run(item.get("action") or item["id"], item.get("params") or {}, wd, rec)
                rec["ok"] = True
            except Exception:
                rec["errors"].append(traceback.format_exc(limit=5))
            rec["seconds"] = round(time.time() - t0, 3)
            out.append(rec)
        return {"caps": out}

    def op_exec(params):
        if not allow_exec:
            raise PermissionError("Raw Python execution is disabled on this daemon (set allow_exec=True)")
        code = params.get("code")
        if not isinstance(code, str) or not code.strip():
            raise ValueError("code must be non-empty string")
        s = NXOpen.Session.GetSession()
        exec_ns.update({
            "NXOpen": NXOpen,
            "session": s,
            "workPart": s.Parts.Work,
            "displayPart": s.Parts.Display,
        })
        exec_ns.pop("result", None)
        buf_out, buf_err = io.StringIO(), io.StringIO()
        old_out, old_err = sys.stdout, sys.stderr
        ret = None
        try:
            sys.stdout, sys.stderr = buf_out, buf_err
            try:
                ret = eval(compile(code, "<nxkit-daemon>", "eval"), exec_ns, exec_ns)
            except SyntaxError:
                exec(compile(code, "<nxkit-daemon>", "exec"), exec_ns, exec_ns)
                ret = exec_ns.get("result")
        finally:
            sys.stdout, sys.stderr = old_out, old_err
        return {
            "return_value": ret if isinstance(ret, (type(None), bool, int, float, str, list, dict)) else repr(ret),
            "stdout": buf_out.getvalue()[:MAX_OUTPUT_CHARS],
            "stderr": buf_err.getvalue()[:MAX_OUTPUT_CHARS],
        }

    ops = {
        "ping": op_ping,
        "part_new": op_part_new,
        "part_open": op_part_open,
        "part_save": op_part_save,
        "part_close": op_part_close,
        "part_summary": op_part_summary,
        "inspect_topology": op_inspect_topology,
        "resolve_topology": op_resolve_topology,
        "list_expressions": op_list_expressions,
        "set_expression": op_set_expression,
        "undo": op_undo,
        "feature_graph": op_feature_graph,
        "run_cap": op_run_cap,
        "run_batch": op_run_batch,
        "exec": op_exec,
    }
    return ops, stats


def main() -> int:
    cfg_path = sys.argv[1]
    with open(cfg_path, encoding="utf-8") as fh:
        cfg = json.load(fh)
    sys.path.insert(0, cfg["src"])

    host = "127.0.0.1"
    port = int(cfg.get("port", 0))
    token = str(cfg["token"])
    ready_file = cfg["ready_file"]
    idle_timeout = float(cfg.get("idle_timeout_s", IDLE_TIMEOUT_SEC))

    ops, stats = _make_dispatcher(cfg)

    lsock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
        lsock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    else:
        lsock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    lsock.bind((host, port))
    actual_port = lsock.getsockname()[1]
    lsock.listen(8)
    lsock.setblocking(False)

    # 原子写入 ready 文件通知宿主端口已就绪
    tmp = ready_file + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(
            {
                "host": host,
                "port": actual_port,
                "pid": os.getpid(),
                "started_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            },
            fh,
            indent=2,
        )
    os.replace(tmp, ready_file)

    last_active = time.time()
    stop = False
    try:
        while not stop:
            if idle_timeout > 0 and (time.time() - last_active) > idle_timeout:
                break
            try:
                ready, _, _ = select.select([lsock], [], [], 0.25)
            except (OSError, ValueError):
                break
            if not ready:
                continue
            try:
                conn, _addr = lsock.accept()
            except OSError:
                continue
            last_active = time.time()
            req_id = None
            try:
                conn.settimeout(600.0)
                msg = _recv(conn)
                req_id = msg.get("id")
                supplied = msg.get("token")
                if not isinstance(supplied, str) or not hmac.compare_digest(token, supplied):
                    raise PermissionError("Unauthorized: invalid daemon token")
                method = str(msg.get("method") or "")
                params = msg.get("params") or {}
                if method == "shutdown":
                    stop = True
                    _send(conn, {"id": req_id, "ok": True, "result": {"shutdown": True}})
                else:
                    fn = ops.get(method)
                    if fn is None:
                        raise ValueError("Unknown daemon method: %r" % method)
                    res = fn(params)
                    stats["processed"] += 1
                    _send(conn, {"id": req_id, "ok": True, "result": res})
            except Exception as exc:
                try:
                    _send(
                        conn,
                        {
                            "id": req_id,
                            "ok": False,
                            "error": {
                                "type": "%s.%s" % (type(exc).__module__, type(exc).__name__),
                                "message": str(exc),
                                "traceback": traceback.format_exc(limit=6),
                            },
                        },
                    )
                except OSError:
                    pass
            finally:
                try:
                    conn.close()
                except Exception:
                    pass
    finally:
        try:
            lsock.close()
        except Exception:
            pass
        try:
            if os.path.exists(ready_file):
                os.remove(ready_file)
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
