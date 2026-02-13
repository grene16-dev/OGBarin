from __future__ import annotations

import unittest

from backend.barin.engine import create_runtime, orchestrate_turn
from backend.barin.roles import BarkeepRole, VendorRole


class TestRumorsIntegration(unittest.TestCase):
    def test_rumor_state_shared_within_faction(self) -> None:
        runtime = create_runtime(role_plugin=BarkeepRole(), persist_enabled=False)
        a = orchestrate_turn(
            runtime,
            npc_id="ogbarin",
            player_id="rumor_user",
            text="hello",
            session_id="rumor-share-s1",
            seed=11,
            role_plugin=BarkeepRole(),
        )
        self.assertTrue(bool(a.debug.get("rumor_tick")))
        # Same player, different npc in same faction ("house" via profiles)
        b = orchestrate_turn(
            runtime,
            npc_id="ogvendor",
            player_id="rumor_user",
            text="hello there",
            session_id="rumor-share-s2",
            seed=11,
            role_plugin=VendorRole(),
        )
        self.assertIn("house", runtime.mind.faction_rumors)
        self.assertIn("rumor_user", runtime.mind.faction_rumors["house"])
        self.assertTrue(bool(b.debug.get("active_faction_rumor")))

    def test_rumor_isolated_across_factions(self) -> None:
        runtime = create_runtime(role_plugin=BarkeepRole(), persist_enabled=False)
        orchestrate_turn(
            runtime,
            npc_id="ogbarin",
            player_id="rumor_iso_user",
            text="hello",
            session_id="rumor-iso-s1",
            seed=21,
            role_plugin=BarkeepRole(),
        )
        orchestrate_turn(
            runtime,
            npc_id="oglibrarian",
            player_id="rumor_iso_user",
            text="hello",
            session_id="rumor-iso-s2",
            seed=21,
        )
        self.assertIn("house", runtime.mind.faction_rumors)
        self.assertIn("archive", runtime.mind.faction_rumors)
        self.assertIn("rumor_iso_user", runtime.mind.faction_rumors["house"])
        self.assertIn("rumor_iso_user", runtime.mind.faction_rumors["archive"])
        self.assertNotEqual(
            runtime.mind.faction_rumors["house"]["rumor_iso_user"]["faction_id"],
            runtime.mind.faction_rumors["archive"]["rumor_iso_user"]["faction_id"],
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
