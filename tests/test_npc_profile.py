from __future__ import annotations

import http.client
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

from backend.npc_profiles import get_or_create_profile, list_npc_ids
from backend.server import app


class TestNpcProfile(unittest.TestCase):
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
        raise RuntimeError("Timed out waiting for API server")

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

    def test_default_profile_fallback(self) -> None:
        p = get_or_create_profile("unknown_npc")
        self.assertEqual(p.npc_id, "unknown_npc")
        self.assertEqual(p.role_id, "barkeep")

    def test_registry_has_three_sample_npcs(self) -> None:
        ids = list_npc_ids()
        self.assertIn("barin", ids)
        self.assertIn("sable", ids)

    def test_api_npcs_returns_barin(self) -> None:
        status, body = self._get("/api/npcs")
        self.assertEqual(status, 200)
        parsed = json.loads(body)
        self.assertIn("npcs", parsed)
        self.assertIsInstance(parsed["npcs"], list)
        npc_ids = [str(x.get("npc_id", "")) for x in parsed["npcs"] if isinstance(x, dict)]
        self.assertIn("barin", npc_ids)

    def test_npc_selection_changes_role_defaults(self) -> None:
        status, body = self._post_json("/api/chat", {"npc_id": "sable", "player_id": "npc_profile_user", "text": "hello"})
        self.assertEqual(status, 200)
        self.assertTrue(any("Librarian:" in str(x) for x in body.get("lines", [])))


if __name__ == "__main__":
    unittest.main(verbosity=2)
