import http.client
import json
import socket
import threading
import time
import unittest

import uvicorn

from backend.server import app


def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class _UvicornThread(threading.Thread):
    def __init__(self, port: int):
        super().__init__(daemon=True)
        self.port = port
        self.server: uvicorn.Server | None = None

    def run(self) -> None:
        cfg = uvicorn.Config(app=app, host="127.0.0.1", port=self.port, log_level="error")
        self.server = uvicorn.Server(cfg)
        self.server.run()


class TestWebConsole(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.port = _pick_free_port()
        cls._thread = _UvicornThread(cls.port)
        cls._thread.start()
        deadline = time.time() + 8.0
        while time.time() < deadline:
            try:
                conn = http.client.HTTPConnection("127.0.0.1", cls.port, timeout=1.0)
                conn.request("GET", "/health")
                res = conn.getresponse()
                if res.status == 200:
                    res.read()
                    conn.close()
                    return
            except Exception:
                time.sleep(0.1)
        raise RuntimeError("Timed out waiting for local test server")

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._thread.server is not None:
            cls._thread.server.should_exit = True
        cls._thread.join(timeout=5.0)

    def test_index_contains_console_title(self) -> None:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=2.0)
        conn.request("GET", "/")
        res = conn.getresponse()
        body = res.read().decode("utf-8", errors="replace")
        conn.close()
        self.assertEqual(res.status, 200)
        self.assertIn("OGBarin Test Console", body)

    def test_api_chat_returns_lines(self) -> None:
        payload = json.dumps({"player_id": "webtester", "role_id": "barkeep", "text": "hello"})
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=2.0)
        conn.request("POST", "/api/chat", body=payload, headers={"Content-Type": "application/json"})
        res = conn.getresponse()
        body = json.loads(res.read().decode("utf-8"))
        conn.close()
        self.assertEqual(res.status, 200)
        self.assertIn("lines", body)
        self.assertIsInstance(body["lines"], list)
        self.assertGreaterEqual(len(body["lines"]), 1)


if __name__ == "__main__":
    unittest.main()
