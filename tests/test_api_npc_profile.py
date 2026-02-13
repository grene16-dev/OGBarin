from __future__ import annotations

import pathlib
import sys
import unittest
from uuid import uuid4

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

try:
    from fastapi.testclient import TestClient
except Exception:  # pragma: no cover - optional in local env
    TestClient = None  # type: ignore[assignment]

from backend.server import app


@unittest.skipIf(TestClient is None, "fastapi test client unavailable")
class TestApiNpcProfile(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_get_profile_returns_defaults(self) -> None:
        npc_id = f"npc_profile_{uuid4().hex[:8]}"
        res = self.client.get("/api/npc_profile", params={"npc_id": npc_id})
        self.assertEqual(res.status_code, 200)
        body = dict(res.json())
        self.assertEqual(body.get("npc_id"), npc_id)
        self.assertEqual(body.get("role_id"), "barkeep")
        self.assertIn("faction_id", body)

    def test_post_profile_updates_are_visible_on_get(self) -> None:
        npc_id = f"npc_profile_{uuid4().hex[:8]}"
        post = self.client.post(
            "/api/npc_profile",
            json={
                "npc_id": npc_id,
                "role_id": "librarian",
                "faction_id": "archive",
                "display_name": "Archivist",
                "inventory": ["catalog", "ink pen"],
            },
        )
        self.assertEqual(post.status_code, 200)
        posted = dict(post.json()).get("profile", {})
        self.assertEqual(posted.get("role_id"), "librarian")
        self.assertEqual(posted.get("display_name"), "Archivist")

        get = self.client.get("/api/npc_profile", params={"npc_id": npc_id})
        self.assertEqual(get.status_code, 200)
        body = dict(get.json())
        self.assertEqual(body.get("role_id"), "librarian")
        self.assertEqual(body.get("faction_id"), "archive")
        self.assertEqual(body.get("display_name"), "Archivist")
        self.assertEqual(body.get("inventory"), ["catalog", "ink pen"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
