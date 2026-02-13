from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from backend.barin.engine import relationship_key
from backend.barin.state_store import load_mind
from backend.city_integration import NPCDefinition, NPCRegistry


class TestCityNpcRegistry(unittest.TestCase):
    def test_register_and_isolated_persistence_paths(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            registry = NPCRegistry(base_data_dir=Path(td) / "npcs", persist_enabled=True)
            registry.register(
                NPCDefinition(
                    npc_id="dock_keeper",
                    display_name="Dock Keeper",
                    role_id="barkeep",
                    faction_id="house",
                    inventory_seed="empty_bar",
                    personality_tags=["guarded"],
                    inventory=["cup"],
                )
            )
            registry.register(
                NPCDefinition(
                    npc_id="market_dealer",
                    display_name="Market Dealer",
                    role_id="vendor",
                    faction_id="market",
                    inventory_seed="scrap_goods",
                    personality_tags=["transactional"],
                    inventory=["coin"],
                )
            )

            mod_a = registry.resolve_module("dock_keeper")
            mod_b = registry.resolve_module("market_dealer")
            self.assertNotEqual(mod_a.config.state_path, mod_b.config.state_path)

            registry.talk(player_id="player_a", npc_id="dock_keeper", text="hello", session_id="s-a", seed=7)
            registry.talk(player_id="player_a", npc_id="market_dealer", text="hello", session_id="s-b", seed=7)

            path_a = Path(str(mod_a.config.state_path))
            path_b = Path(str(mod_b.config.state_path))
            self.assertTrue(path_a.exists())
            self.assertTrue(path_b.exists())

            mind_a = load_mind(path_a)
            mind_b = load_mind(path_b)
            key_a = relationship_key("dock_keeper", "player_a")
            key_b = relationship_key("market_dealer", "player_a")

            self.assertIn(key_a, mind_a.players)
            self.assertIn(key_b, mind_b.players)
            self.assertNotIn(key_b, mind_a.players)
            self.assertNotIn(key_a, mind_b.players)


if __name__ == "__main__":
    unittest.main(verbosity=2)
