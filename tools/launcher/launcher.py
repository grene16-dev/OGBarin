from __future__ import annotations

import argparse
import ctypes
import json
import os
import signal
import socket
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path
from typing import TextIO


def _is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def _base_dir() -> Path:
    if _is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def _logs_dir() -> Path:
    d = _base_dir() / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _launcher_log_path() -> Path:
    return _logs_dir() / "launcher.log"


def _server_log_path() -> Path:
    return _logs_dir() / "server.log"


def _pid_file_path() -> Path:
    return _logs_dir() / "server.pid"


def _open_server_log_handle() -> tuple[TextIO, Path]:
    primary = _server_log_path()
    try:
        return primary.open("a", encoding="utf-8"), primary
    except OSError:
        fallback = _logs_dir() / f"server-{time.strftime('%Y%m%d-%H%M%S')}.log"
        return fallback.open("a", encoding="utf-8"), fallback


def _log(msg: str) -> None:
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n"
    with _launcher_log_path().open("a", encoding="utf-8") as fh:
        fh.write(line)
    print(msg)


def _show_error_dialog(title: str, message: str) -> None:
    if os.name != "nt":
        return
    try:
        ctypes.windll.user32.MessageBoxW(0, message, title, 0x10)
    except Exception:
        pass


def _read_pid_file() -> dict[str, int] | None:
    p = _pid_file_path()
    if not p.exists():
        return None
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        pid = int(raw.get("pid", 0))
        port = int(raw.get("port", 0))
        if pid <= 0 or port <= 0:
            return None
        return {"pid": pid, "port": port}
    except Exception:
        return None


def _write_pid_file(pid: int, port: int) -> None:
    payload = {"pid": int(pid), "port": int(port), "written_at": int(time.time())}
    _pid_file_path().write_text(json.dumps(payload), encoding="utf-8")


def _remove_pid_file() -> None:
    try:
        _pid_file_path().unlink(missing_ok=True)
    except Exception:
        pass


def _is_pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        if os.name == "nt":
            rc = subprocess.run(
                ["tasklist", "/FI", f"PID eq {int(pid)}"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
            )
            return str(pid) in (rc.stdout or "")
        os.kill(pid, 0)
        return True
    except Exception:
        return False


def _commandline_for_pid_windows(pid: int) -> str:
    if os.name != "nt":
        return ""
    ps = (
        f"Get-CimInstance Win32_Process -Filter \"ProcessId={int(pid)}\" | "
        "Select-Object -ExpandProperty CommandLine"
    )
    try:
        rc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=5,
        )
        if rc.returncode != 0:
            return ""
        return (rc.stdout or "").strip()
    except Exception:
        return ""


def _is_our_server_process(pid: int) -> bool:
    if not _is_pid_alive(pid):
        return False
    cmdline = _commandline_for_pid_windows(pid).lower()
    if not cmdline:
        # Non-Windows fallback: if alive and pid came from our pid file, treat as ours.
        return os.name != "nt"
    needles = ("backend.run_server", "uvicorn backend.server:app", "--server-process")
    return any(n in cmdline for n in needles)


def _terminate_pid_tree(pid: int) -> None:
    if pid <= 0:
        return
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(int(pid)), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=8,
            )
            return
        os.kill(pid, signal.SIGTERM)
    except Exception:
        pass


def _port_candidates() -> list[int]:
    preferred = os.getenv("OGBARIN_PORT", "").strip()
    base = list(range(8010, 8021))
    if preferred.isdigit():
        port = int(preferred)
        if port in base:
            return [port, *[p for p in base if p != port]]
    return base


def _port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def _health_ok(port: int) -> bool:
    for path in ("/health", "/"):
        url = f"http://127.0.0.1:{port}{path}"
        try:
            with urllib.request.urlopen(url, timeout=0.8) as r:
                if r.status != 200:
                    continue
                if path == "/health":
                    body = r.read().decode("utf-8", errors="replace")
                    try:
                        parsed = json.loads(body)
                        if bool(parsed.get("ok")):
                            return True
                    except Exception:
                        continue
                else:
                    return True
        except (urllib.error.URLError, TimeoutError, OSError):
            continue
    return False


def _wait_ready(port: int, timeout_s: float = 20.0) -> bool:
    deadline = time.time() + timeout_s
    attempts = 0
    while time.time() < deadline:
        attempts += 1
        if attempts == 1 or attempts % 10 == 0:
            _log(f"wait_ready_attempt port={port} attempt={attempts}")
        if _health_ok(port):
            _log(f"wait_ready_ok port={port} attempts={attempts}")
            return True
        time.sleep(0.25)
    _log(f"wait_ready_timeout port={port} attempts={attempts}")
    return False


def open_browser_new_window(url: str) -> None:
    _log(f"browser_open_attempt url={url}")
    try:
        if os.name == "nt":
            edge_path = shutil.which("msedge")
            if not edge_path:
                edge_candidates = (
                    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
                )
                for candidate in edge_candidates:
                    if Path(candidate).exists():
                        edge_path = candidate
                        break
            if edge_path:
                subprocess.Popen(
                    [edge_path, "--new-window", url],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                    | getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                _log("browser_opened_edge")
                return
            subprocess.Popen(
                ["cmd", "/c", "start", "", url],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            _log("browser_opened_fallback")
            return
        webbrowser.open_new(url)
        _log("browser_opened_fallback")
    except Exception as exc:
        _log(f"browser_open_failed error={exc}")


def _server_cmd(port: int) -> tuple[list[str], dict[str, str]]:
    env = dict(os.environ)
    env["OGBARIN_PORT"] = str(port)
    env["OGBARIN_LOG_PATH"] = str(_server_log_path())
    if _is_frozen():
        return [sys.executable, "--server-process", "--port", str(port)], env
    return [sys.executable, "-m", "backend.run_server"], env


def _run_server_process_mode(port: int) -> int:
    os.environ["OGBARIN_PORT"] = str(port)
    os.environ.setdefault("OGBARIN_LOG_PATH", str(_server_log_path()))
    from backend.run_server import main as run_server_main

    return int(run_server_main() or 0)


def _pick_port() -> int:
    for port in _port_candidates():
        if _health_ok(port):
            return port
        if _port_free(port):
            return port
    raise RuntimeError("No free port available in 8010..8020")


def _maybe_reuse_or_cleanup_recorded_server() -> tuple[bool, int | None]:
    # Launcher PID state machine:
    # - Reuse known healthy server from logs/server.pid.
    # - If tracked process is unhealthy and ours, terminate and clear pid file.
    # - If pid file is stale or points to non-owned process, ignore and start fresh.
    info = _read_pid_file()
    if not info:
        return False, None
    pid = int(info["pid"])
    port = int(info["port"])
    if not _is_pid_alive(pid):
        _log(f"pidfile_stale pid={pid} port={port}")
        _remove_pid_file()
        return False, None
    if not _is_our_server_process(pid):
        _log(f"pidfile_not_our_process pid={pid} port={port}")
        _remove_pid_file()
        return False, None
    if _health_ok(port):
        _log(f"pidfile_reuse pid={pid} port={port}")
        return True, port
    _log(f"pidfile_unhealthy_terminating pid={pid} port={port}")
    _terminate_pid_tree(pid)
    time.sleep(0.5)
    _remove_pid_file()
    return False, None


def main() -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--server-process", action="store_true")
    parser.add_argument("--port", type=int, default=8010)
    args, _ = parser.parse_known_args()

    if args.server_process:
        return _run_server_process_mode(args.port)

    os.chdir(_base_dir())
    reused, reused_port = _maybe_reuse_or_cleanup_recorded_server()
    if reused and reused_port is not None:
        url = f"http://127.0.0.1:{reused_port}/"
        _log(f"reusing_existing_server url={url}")
        open_browser_new_window(url)
        return 0

    port = _pick_port()
    if _health_ok(port):
        url = f"http://127.0.0.1:{port}/"
        _log(f"reusing_healthy_server url={url}")
        open_browser_new_window(url)
        return 0
    url = f"http://127.0.0.1:{port}/"
    cmd, env = _server_cmd(port)
    _log(f"launcher_start port={port} cmd={' '.join(cmd)}")

    server_log, server_log_path = _open_server_log_handle()
    _log(f"server_log_path={server_log_path}")
    creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) if os.name == "nt" else 0
    proc = subprocess.Popen(
        cmd,
        stdout=server_log,
        stderr=subprocess.STDOUT,
        env=env,
        creationflags=creationflags,
    )
    _write_pid_file(proc.pid, port)
    _log(f"server_started pid={proc.pid} port={port}")

    try:
        if not _wait_ready(port, timeout_s=20.0):
            msg = "Server did not become ready within 20 seconds. Check logs/server.log."
            _log(msg)
            _show_error_dialog("OGBarin Launcher", msg)
            _remove_pid_file()
            return 1

        _log(f"server_ready url={url}")
        open_browser_new_window(url)
        print("OGBarin is running. Close this window to stop.")

        while True:
            rc = proc.poll()
            if rc is not None:
                msg = f"Server exited unexpectedly with code {rc}. See logs/server.log."
                _log(msg)
                _show_error_dialog("OGBarin Launcher", msg)
                _remove_pid_file()
                return int(rc)
            time.sleep(0.5)
    except KeyboardInterrupt:
        _log("keyboard_interrupt")
        return 0
    finally:
        if proc.poll() is None:
            try:
                if os.name == "nt":
                    proc.send_signal(signal.CTRL_BREAK_EVENT)  # type: ignore[attr-defined]
                else:
                    proc.terminate()
                time.sleep(1.0)
            except Exception:
                pass
            if proc.poll() is None:
                proc.terminate()
                time.sleep(1.0)
            if proc.poll() is None:
                proc.kill()
        _remove_pid_file()
        server_log.close()


if __name__ == "__main__":
    raise SystemExit(main())
