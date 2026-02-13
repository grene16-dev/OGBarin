from __future__ import annotations

import logging
import os
import secrets
import socket
import threading
import time
import webbrowser
from pathlib import Path

import uvicorn

from backend.runtime_paths import user_data_path
from backend.server import app, register_shutdown_handler


def _pick_port(start: int = 8010, end: int = 8020) -> int:
    for port in range(start, end + 1):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise RuntimeError(f"No free port found in range {start}-{end}")


def _wait_for_port(port: int, timeout_s: float = 20.0) -> bool:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.2)
    return False


def _setup_runtime_env(port: int, logs_dir: Path) -> str:
    logs_dir.mkdir(parents=True, exist_ok=True)
    log_path = logs_dir / "tester_server.log"
    os.environ["OGBARIN_PORT"] = str(port)
    os.environ["OGBARIN_LOG_PATH"] = str(log_path)
    os.environ["BARIN_PERSIST"] = "1"
    state_path = user_data_path() / "barin_state.json"
    os.environ["BARIN_STATE_PATH"] = str(state_path)
    token = secrets.token_urlsafe(16)
    os.environ["OGBARIN_SHUTDOWN_TOKEN"] = token

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        handlers=[logging.FileHandler(log_path, encoding="utf-8"), logging.StreamHandler()],
    )
    logging.getLogger(__name__).info("tester_server_init port=%s state_path=%s", port, state_path)
    return token


def main() -> int:
    repo_root = Path.cwd()
    logs_dir = repo_root / "logs"
    port = _pick_port(8010, 8020)
    _setup_runtime_env(port, logs_dir)
    url = f"http://127.0.0.1:{port}/"

    config = uvicorn.Config(app=app, host="127.0.0.1", port=port, log_level="info")
    server = uvicorn.Server(config=config)
    register_shutdown_handler(lambda: setattr(server, "should_exit", True))

    def _open_browser_when_ready() -> None:
        if _wait_for_port(port, timeout_s=25.0):
            webbrowser.open(url)

    threading.Thread(target=_open_browser_when_ready, daemon=True).start()
    print(f"[OGBarinTester] Running at {url}")
    print("[OGBarinTester] Close this window to stop.")
    server.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
