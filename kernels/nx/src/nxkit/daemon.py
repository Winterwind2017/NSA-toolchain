# -*- coding: utf-8 -*-
"""宿主侧无头常驻 NX Daemon 管理器（告别每次调用 15 秒冷启动）。

特性：
- 仅启动并追踪自己派生的 `run_journal.exe` PID，**绝不误杀用户交互式 `ugraf.exe`**；
- 每次启动生成 32 字节加密随机 Token，经回环地址 `127.0.0.1` 通信；
- 自动健康检查与崩溃拉起；支持批量能力、有状态零件建模、稳定拓扑寻址与 Feature Graph 编译。
"""

from __future__ import annotations

import json
import os
import secrets
import socket
import subprocess
import tempfile
import threading
import time
import uuid
from typing import Any

from . import session


DEFAULT_STATE_DIR = os.path.join(tempfile.gettempdir(), "nxkit_daemon")


def _worker_script() -> str:
    return os.path.join(session.code_root(), "nxkit", "runtime", "worker.py")


def _pid_alive(pid: int) -> bool:
    if not pid or pid <= 0:
        return False
    try:
        if os.name == "nt":
            out = subprocess.run(
                ["tasklist", "/FI", "PID eq %d" % pid, "/NH"],
                capture_output=True, text=True, timeout=5,
            )
            return str(pid) in (out.stdout or "")
        os.kill(pid, 0)
        return True
    except Exception:
        return False


def _kill_pid_only(pid: int) -> None:
    """精确终止自己派生的子进程树，绝不使用全局 `taskkill /IM ugraf.exe` 误杀用户界面。"""
    if not pid or pid <= 0:
        return
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                capture_output=True, timeout=15,
            )
        else:
            os.kill(pid, 9)
    except Exception:
        pass


class NXDaemon:
    """线程安全的无头常驻 NX 会话客户端与生命周期控制器。"""

    def __init__(
        self,
        workdir: str | None = None,
        state_dir: str | None = None,
        port: int = 0,
        allow_abs_paths: bool = True,
        allow_exec: bool = False,
        idle_timeout_s: float = 1800.0,
    ):
        self.state_dir = os.path.abspath(state_dir or DEFAULT_STATE_DIR)
        os.makedirs(self.state_dir, exist_ok=True)
        self.workdir = os.path.abspath(workdir or os.path.join(self.state_dir, "work"))
        os.makedirs(self.workdir, exist_ok=True)
        self.port_hint = int(port)
        self.allow_abs_paths = bool(allow_abs_paths)
        self.allow_exec = bool(allow_exec)
        self.idle_timeout_s = float(idle_timeout_s)
        self._lock = threading.Lock()
        self._proc: subprocess.Popen | None = None
        self._host = "127.0.0.1"
        self._port: int | None = None
        self._token: str | None = None
        self._worker_pid: int | None = None
        self._state_file = os.path.join(self.state_dir, "daemon_state.json")

    def _load_persisted_state(self) -> bool:
        if not os.path.isfile(self._state_file):
            return False
        try:
            data = json.loads(open(self._state_file, encoding="utf-8").read())
            self._host = data["host"]
            self._port = int(data["port"])
            self._token = str(data["token"])
            self._worker_pid = int(data["pid"])
            return True
        except Exception:
            return False

    def _save_persisted_state(self) -> None:
        tmp = self._state_file + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(
                {
                    "host": self._host,
                    "port": self._port,
                    "token": self._token,
                    "pid": self._worker_pid,
                    "workdir": self.workdir,
                    "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                },
                fh,
                indent=2,
            )
        os.replace(tmp, self._state_file)

    def _clear_persisted_state(self) -> None:
        try:
            if os.path.exists(self._state_file):
                os.remove(self._state_file)
        except OSError:
            pass

    def _raw_rpc(self, method: str, params: dict[str, Any] | None = None, timeout: float = 300.0) -> dict[str, Any]:
        if not self._port or not self._token:
            raise RuntimeError("NX daemon is not running")
        req_id = uuid.uuid4().hex[:12]
        payload = {
            "id": req_id,
            "token": self._token,
            "method": method,
            "params": params or {},
        }
        raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"
        with socket.create_connection((self._host, self._port), timeout=min(timeout, 15.0)) as sock:
            sock.settimeout(timeout)
            sock.sendall(raw)
            buf = bytearray()
            while True:
                chunk = sock.recv(65536)
                if not chunk:
                    raise RuntimeError("NX daemon closed connection mid-response")
                nl = chunk.find(b"\n")
                buf.extend(chunk if nl < 0 else chunk[:nl])
                if nl >= 0:
                    break
        resp = json.loads(bytes(buf).decode("utf-8"))
        if not resp.get("ok"):
            err = resp.get("error") or {}
            raise RuntimeError("%s: %s" % (err.get("type", "NXDaemonError"), err.get("message", "unknown error")))
        return resp.get("result") or {}

    def is_alive(self) -> bool:
        if not self._port or not self._token:
            self._load_persisted_state()
        if not self._port or not self._token:
            return False
        if self._worker_pid and not _pid_alive(self._worker_pid):
            return False
        try:
            res = self._raw_rpc("ping", {}, timeout=5.0)
            return bool(res.get("ok"))
        except Exception:
            return False

    def start(self, startup_timeout: float = 90.0) -> dict[str, Any]:
        with self._lock:
            if self.is_alive():
                return self._raw_rpc("ping", {}, timeout=5.0)

            ok, why = session.available()
            if not ok:
                raise RuntimeError(why)

            token = secrets.token_hex(24)
            tag = uuid.uuid4().hex[:8]
            cfg_path = os.path.join(self.state_dir, "cfg_%s.json" % tag)
            ready_path = os.path.join(self.state_dir, "ready_%s.json" % tag)
            log_out = os.path.join(self.state_dir, "worker_%s.stdout.log" % tag)
            log_err = os.path.join(self.state_dir, "worker_%s.stderr.log" % tag)

            with open(cfg_path, "w", encoding="utf-8") as fh:
                json.dump(
                    {
                        "src": session.code_root(),
                        "workdir": self.workdir,
                        "port": self.port_hint,
                        "token": token,
                        "ready_file": ready_path,
                        "allow_abs_paths": self.allow_abs_paths,
                        "allow_exec": self.allow_exec,
                        "idle_timeout_s": self.idle_timeout_s,
                    },
                    fh,
                    indent=2,
                )

            env = dict(os.environ)
            env.setdefault("UGII_BASE_DIR", session.DEFAULT_BASE_DIR)
            env.setdefault("PYTHONIOENCODING", "utf-8")
            cmd = [session.run_journal_path(), _worker_script(), "-nx", "-args", cfg_path]

            out_fh = open(log_out, "w", encoding="utf-8", errors="replace")
            err_fh = open(log_err, "w", encoding="utf-8", errors="replace")
            creationflags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
            t0 = time.time()
            self._proc = subprocess.Popen(
                cmd,
                cwd=self.workdir,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=out_fh,
                stderr=err_fh,
                creationflags=creationflags,
            )

            deadline = t0 + startup_timeout
            ready_info = None
            while time.time() < deadline:
                if os.path.isfile(ready_path):
                    try:
                        ready_info = json.loads(open(ready_path, encoding="utf-8").read())
                        break
                    except Exception:
                        pass
                if self._proc.poll() is not None:
                    break
                time.sleep(0.2)

            out_fh.close()
            err_fh.close()
            # 配置文件含敏感随机 token，worker 启动读取后立即清理，防止落盘泄露
            try:
                if os.path.exists(cfg_path):
                    os.remove(cfg_path)
            except OSError:
                pass
            if ready_info is None:
                _kill_pid_only(self._proc.pid)
                tail = ""
                try:
                    tail = open(log_err, encoding="utf-8", errors="replace").read()[-600:]
                except Exception:
                    pass
                raise RuntimeError("NX headless daemon failed to start within %.0fs: %s" % (startup_timeout, tail))

            self._host = ready_info["host"]
            self._port = int(ready_info["port"])
            self._token = token
            self._worker_pid = int(ready_info["pid"])
            self._save_persisted_state()
            ping = self._raw_rpc("ping", {}, timeout=10.0)
            ping["startup_seconds"] = round(time.time() - t0, 2)
            return ping

    def request(self, method: str, params: dict[str, Any] | None = None, timeout: float = 300.0, auto_start: bool = True) -> dict[str, Any]:
        with self._lock:
            if not self.is_alive():
                if not auto_start:
                    raise RuntimeError("NX daemon is not running")
        if not self.is_alive() and auto_start:
            self.start()
        with self._lock:
            try:
                return self._raw_rpc(method, params, timeout=timeout)
            except (ConnectionError, OSError):
                if not auto_start:
                    raise
        # 连接中断时做一次崩溃自愈重启并重试幂等读操作（写操作不盲重试，只重连报错）
        self.stop()
        self.start()
        with self._lock:
            return self._raw_rpc(method, params, timeout=timeout)

    def status(self) -> dict[str, Any]:
        alive = self.is_alive()
        if alive:
            info = self._raw_rpc("ping", {}, timeout=5.0)
            info["alive"] = True
            info["port"] = self._port
            return info
        return {
            "alive": False,
            "state_dir": self.state_dir,
            "workdir": self.workdir,
            "port": self._port,
            "pid": self._worker_pid,
        }

    def stop(self) -> dict[str, Any]:
        with self._lock:
            if not self._port or not self._token:
                self._load_persisted_state()
            graceful = False
            if self._port and self._token:
                try:
                    self._raw_rpc("shutdown", {}, timeout=5.0)
                    graceful = True
                except Exception:
                    pass
            if self._proc is not None:
                try:
                    self._proc.wait(timeout=8)
                except Exception:
                    _kill_pid_only(self._proc.pid)
                self._proc = None
            if self._worker_pid and _pid_alive(self._worker_pid):
                time.sleep(0.5)
                if _pid_alive(self._worker_pid):
                    _kill_pid_only(self._worker_pid)
            self._port = None
            self._token = None
            self._worker_pid = None
            self._clear_persisted_state()
            return {"stopped": True, "graceful": graceful}


_DEFAULT_DAEMON: NXDaemon | None = None


def get_default_daemon(**kwargs) -> NXDaemon:
    global _DEFAULT_DAEMON
    if _DEFAULT_DAEMON is None:
        _DEFAULT_DAEMON = NXDaemon(**kwargs)
    return _DEFAULT_DAEMON
