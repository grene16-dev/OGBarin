from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from backend.city_integration import CityAdapter, NPCDefinition, NPCRegistry


class TestCityAdapter(unittest.TestCase):
    def test_arrival_event_and_talk(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            registry = NPCRegistry(base_data_dir=Path(td) / "npcs", persist_enabled=False)
            adapter = CityAdapter(registry)
            adapter.register_npc(
                NPCDefinition(
                    npc_id="city_vendor",
                    display_name="Vendor",
                    role_id="vendor",
                    faction_id="market",
                    inventory_seed="paper_keys",
                    personality_tags=["precise"],
                    inventory=["ledger"],
                )
            )

            out = adapter.handle_event(
                "PLAYER_ARRIVAL_ARTIFACT",
                {
                    "player_id": "p1",
                    "npc_id": "city_vendor",
                    "faction_id": "market",
                    "micro_territory": {"artifact": "folding cot"},
                    "seed": 3,
                },
            )
            self.assertTrue(bool(out.get("ok")))

            ctx = adapter.get_player_context("p1")
            self.assertEqual(ctx.get("arrival_artifact", {}).get("artifact"), "folding cot")

            res = adapter.talk_to_npc(
                player_id="p1",
                npc_id="city_vendor",
                text="hello",
                session_id="city-s1",
                seed=11,
            )
            self.assertTrue(bool(res.get("lines")))
            self.assertTrue(str(res["lines"][0]).startswith("Vendor:"))
            self.assertEqual(res.get("debug", {}).get("city", {}).get("arrival_artifact", {}).get("artifact"), "folding cot")


if __name__ == "__main__":
    unittest.main(verbosity=2)
