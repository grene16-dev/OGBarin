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

import backend.server as server_module

app = server_module.app


class TestNpcProfilesApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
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
        cls._server.should_exit = True
        cls._thread.join(timeout=5.0)

    def _get(self, path: str) -> tuple[int, dict]:
        conn = http.client.HTTPConnection("127.0.0.1", self._port, timeout=2.0)
        conn.request("GET", path)
        res = conn.getresponse()
        body = json.loads(res.read().decode("utf-8"))
        conn.close()
        return int(res.status), body

    def _post_json(self, path: str, payload: dict) -> tuple[int, dict]:
        conn = http.client.HTTPConnection("127.0.0.1", self._port, timeout=2.0)
        conn.request("POST", path, body=json.dumps(payload), headers={"Content-Type": "application/json"})
        res = conn.getresponse()
        body = json.loads(res.read().decode("utf-8"))
        conn.close()
        return int(res.status), body

    def test_get_npcs_includes_barin(self) -> None:
        status, body = self._get("/api/npcs")
        self.assertEqual(status, 200)
        self.assertIn("npcs", body)
        npc_ids = [str(x.get("npc_id", "")) for x in body["npcs"] if isinstance(x, dict)]
        self.assertIn("barin", npc_ids)

    def test_post_npcs_upsert_sable(self) -> None:
        status, body = self._post_json(
            "/api/npcs",
            {
                "npc_id": "sable",
                "display_name": "Librarian",
                "default_role_id": "librarian",
                "faction_id": "archive",
                "inventory": ["index cards", "sealed book"],
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(body.get("npc_id"), "sable")

        status, listed = self._get("/api/npcs")
        self.assertEqual(status, 200)
        npc_ids = [str(x.get("npc_id", "")) for x in listed["npcs"] if isinstance(x, dict)]
        self.assertIn("sable", npc_ids)

    def test_api_chat_accepts_multiple_npc_ids(self) -> None:
        player_id = "npc_api_user"
        status_a, body_a = self._post_json(
            "/api/chat",
            {"npc_id": "barin", "player_id": player_id, "text": "hello"},
        )
        status_b, body_b = self._post_json(
            "/api/chat",
            {"npc_id": "sable", "player_id": player_id, "text": "hello"},
        )
        self.assertEqual(status_a, 200)
        self.assertEqual(status_b, 200)
        self.assertTrue(any("Barkeep:" in str(x) for x in body_a.get("lines", [])))
        self.assertTrue(any("Librarian:" in str(x) for x in body_b.get("lines", [])))
        barin_mod = server_module.REGISTRY.get_module("barin")
        sable_mod = server_module.REGISTRY.get_module("sable")
        barin_players = dict(getattr(barin_mod.runtime.mind, "players", {}) or {})
        sable_players = dict(getattr(sable_mod.runtime.mind, "players", {}) or {})
        self.assertIn(f"barin:{player_id}", barin_players)
        self.assertIn(f"sable:{player_id}", sable_players)


if __name__ == "__main__":
    unittest.main(verbosity=2)
