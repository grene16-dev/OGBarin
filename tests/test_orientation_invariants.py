from __future__ import annotations

import unittest

from backend.barin.engine import create_runtime, orchestrate_turn
from backend.barin.roles import VendorRole


class TestOrientationInvariants(unittest.TestCase):
    def test_identity_phrase_boundary_does_not_false_positive(self) -> None:
        runtime = create_runtime(role_plugin=VendorRole(), persist_enabled=False)
        result = orchestrate_turn(
            runtime,
            npc_id="ogvendor",
            player_id="orientation_boundary_user",
            text="what are your terms?",
            session_id="orientation-boundary-s1",
            include_greeting=False,
            role_plugin=VendorRole(),
        )
        self.assertNotEqual((result.debug or {}).get("orientation_override"), "identity")

    def test_identity_query_sets_orientation_override(self) -> None:
        runtime = create_runtime(role_plugin=VendorRole(), persist_enabled=False)
        result = orchestrate_turn(
            runtime,
            npc_id="ogvendor",
            player_id="orientation_identity_user",
            text="who are you?",
            session_id="orientation-identity-s1",
            include_greeting=False,
            role_plugin=VendorRole(),
        )
        self.assertEqual((result.debug or {}).get("orientation_override"), "identity")
        self.assertGreaterEqual(len(result.lines or []), 1)
        self.assertTrue(str(result.lines[0]).startswith("Vendor:"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
