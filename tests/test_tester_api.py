from __future__ import annotations

import http.client
import importlib.util
import json
import pathlib
import socket
import sys
import threading
import time
import unittest

import uvicorn

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

try:
    from fastapi.testclient import TestClient
except Exception:  # pragma: no cover - optional in local env
    TestClient = None  # type: ignore[assignment]

from backend.server import app


class TestTesterApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._use_test_client = TestClient is not None
        if cls._use_test_client:
            cls._client = TestClient(app)
            return
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            cls._port = int(s.getsockname()[1])
        cfg = uvicorn.Config(app=app, host="127.0.0.1", port=cls._port, log_level="error")
        cls._server = uvicorn.Server(cfg)
        cls._thread = threading.Thread(target=cls._server.run, daemon=True)
        cls._thread.start()
        deadline = time.time() + 8.0
        while time.time() < deadline:
            try:
                conn = http.client.HTTPConnection("127.0.0.1", cls._port, timeout=1.0)
                conn.request("GET", "/health")
                res = conn.getresponse()
                if res.status == 200:
                    res.read()
                    conn.close()
                    return
            except Exception:
                time.sleep(0.1)
        raise RuntimeError("Timed out waiting for tester API server")

    @classmethod
    def tearDownClass(cls) -> None:
        if getattr(cls, "_use_test_client", False):
            return
        cls._server.should_exit = True
        cls._thread.join(timeout=5.0)

    def _get(self, path: str) -> tuple[int, str]:
        if getattr(self, "_use_test_client", False):
            res = self._client.get(path)
            return int(res.status_code), str(res.text)
        conn = http.client.HTTPConnection("127.0.0.1", self._port, timeout=2.0)
        conn.request("GET", path)
        res = conn.getresponse()
        body = res.read().decode("utf-8", errors="replace")
        conn.close()
        return int(res.status), body

    def _post_json(self, path: str, payload: dict) -> tuple[int, dict]:
        if getattr(self, "_use_test_client", False):
            res = self._client.post(path, json=payload)
            return int(res.status_code), dict(res.json())
        body = json.dumps(payload)
        conn = http.client.HTTPConnection("127.0.0.1", self._port, timeout=2.0)
        conn.request("POST", path, body=body, headers={"Content-Type": "application/json"})
        res = conn.getresponse()
        parsed = json.loads(res.read().decode("utf-8"))
        conn.close()
        return int(res.status), parsed

    def test_root_contains_console_controls(self) -> None:
        status, body = self._get("/")
        self.assertEqual(status, 200)
        self.assertIn("OGBarin Test Console", body)
        self.assertIn("player_id", body)
        self.assertIn("role_id", body)

    def test_health_ok(self) -> None:
        status, body = self._get("/health")
        self.assertEqual(status, 200)
        parsed = json.loads(body)
        self.assertTrue(bool(parsed.get("ok")))

    def test_api_chat_returns_lines_with_barin_prefix(self) -> None:
        status, body = self._post_json(
            "/api/chat",
            {"player_id": "tester_api_a", "role_id": "barkeep", "text": "hello"},
        )
        self.assertEqual(status, 200)
        self.assertIn("lines", body)
        self.assertIsInstance(body["lines"], list)
        self.assertGreaterEqual(len(body["lines"]), 1)
        self.assertTrue(any(("Barin:" in str(x)) or ("Barkeep:" in str(x)) for x in body["lines"]))

    def test_api_chat_vendor_role_works(self) -> None:
        status, body = self._post_json(
            "/api/chat",
            {"player_id": "tester_api_vendor", "role_id": "vendor", "text": "what are you selling"},
        )
        self.assertEqual(status, 200)
        self.assertTrue(any("Vendor:" in str(x) for x in body["lines"]))

    def test_seed_determinism_same_input(self) -> None:
        payload_a = {"player_id": "seed_user_a", "role_id": "barkeep", "text": "hello", "seed": 4242}
        payload_b = {"player_id": "seed_user_b", "role_id": "barkeep", "text": "hello", "seed": 4242}
        status_a, body_a = self._post_json("/api/chat", payload_a)
        status_b, body_b = self._post_json("/api/chat", payload_b)
        self.assertEqual(status_a, 200)
        self.assertEqual(status_b, 200)
        self.assertEqual(body_a["lines"], body_b["lines"])

    def test_api_roles_contains_barkeep(self) -> None:
        status, body = self._get("/api/roles")
        self.assertEqual(status, 200)
        parsed = json.loads(body)
        self.assertIn("roles", parsed)
        self.assertIsInstance(parsed["roles"], list)
        self.assertIn("barkeep", parsed["roles"])
        if importlib.util.find_spec("backend.barin.roles.librarian") is not None:
            self.assertIn("librarian", parsed["roles"])

    def test_api_chat_npc_id_variants_work(self) -> None:
        status_a, body_a = self._post_json(
            "/api/chat",
            {"npc_id": "barin", "player_id": "npc_variant_user", "text": "hello"},
        )
        status_b, body_b = self._post_json(
            "/api/chat",
            {"npc_id": "sable", "player_id": "npc_variant_user", "text": "hello"},
        )
        self.assertEqual(status_a, 200)
        self.assertEqual(status_b, 200)
        self.assertTrue(any("Barkeep:" in str(x) for x in body_a.get("lines", [])))
        self.assertTrue(any("Librarian:" in str(x) for x in body_b.get("lines", [])))


if __name__ == "__main__":
    unittest.main(verbosity=2)
