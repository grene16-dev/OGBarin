from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from backend.barin.rumors import load_rumor_state_from_mind
from backend.city_integration import CityAdapter, NPCDefinition, NPCRegistry


class TestFactionRumorBridge(unittest.TestCase):
    def test_same_faction_rumor_bridge_and_twist(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            registry = NPCRegistry(base_data_dir=Path(td) / "npcs", persist_enabled=False)
            adapter = CityAdapter(registry)
            adapter.register_npc(
                NPCDefinition(
                    npc_id="house_one",
                    display_name="Barkeep",
                    role_id="barkeep",
                    faction_id="house",
                    inventory_seed="empty_bar",
                    personality_tags=["guarded"],
                    inventory=["mug"],
                )
            )
            adapter.register_npc(
                NPCDefinition(
                    npc_id="house_two",
                    display_name="Vendor",
                    role_id="vendor",
                    faction_id="house",
                    inventory_seed="paper_keys",
                    personality_tags=["quiet_power"],
                    inventory=["ledger"],
                )
            )

            adapter.handle_event(
                "PLAYER_ARRIVAL_ARTIFACT",
                {
                    "player_id": "player_x",
                    "npc_id": "house_one",
                    "faction_id": "house",
                    "seed": 9,
                },
            )
            before_a = adapter.get_rumor_snapshot(npc_id="house_one", faction_id="house", player_id="player_x")
            before_b = adapter.get_rumor_snapshot(npc_id="house_two", faction_id="house", player_id="player_x")
            self.assertTrue(bool(before_a))
            self.assertEqual(before_a.get("text"), before_b.get("text"))

            adapter.share_faction_rumor(
                faction_id="house",
                player_id="player_x",
                from_npc_id="house_two",
                to_npc_id="house_one",
                seed=2,
                known_players=["player_x", "other_player"],
            )
            after_a = adapter.get_rumor_snapshot(npc_id="house_one", faction_id="house", player_id="player_x")
            after_b = adapter.get_rumor_snapshot(npc_id="house_two", faction_id="house", player_id="player_x")

            self.assertNotEqual(before_a.get("text"), after_a.get("text"))
            self.assertEqual(after_a.get("text"), after_b.get("text"))
            self.assertGreaterEqual(int(after_a.get("revision", 0)), 1)
            self.assertTrue(bool(after_a.get("includes_other_player")))
            self.assertEqual(after_a.get("other_player_id"), "other_player")

            state_one = load_rumor_state_from_mind(registry.resolve_module("house_one").runtime.mind)
            state_two = load_rumor_state_from_mind(registry.resolve_module("house_two").runtime.mind)
            self.assertEqual(len(state_one.rumors_by_faction.get("house", {})), 1)
            self.assertEqual(len(state_two.rumors_by_faction.get("house", {})), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
