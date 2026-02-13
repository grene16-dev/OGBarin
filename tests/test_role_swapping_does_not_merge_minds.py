from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from backend.barin.engine import create_runtime, orchestrate_turn, relationship_key
from backend.barin.roles import BarkeepRole, VendorRole


class TestRoleSwappingDoesNotMergeMinds(unittest.TestCase):
    def test_same_npc_role_swap_keeps_relationship_state(self) -> None:
        runtime = create_runtime(role_plugin=BarkeepRole(), persist_enabled=False)
        npc_id = "ogswaptest"
        player_id = "role_swap_user"
        rel_key = relationship_key(npc_id, player_id)

        first = orchestrate_turn(
            runtime,
            npc_id=npc_id,
            player_id=player_id,
            text="hello",
            session_id="swap-s1",
            seed=11,
            include_greeting=True,
            role_plugin=BarkeepRole(),
        )
        self.assertGreaterEqual(len(first.lines), 1)
        visits_before = int(runtime.mind.players[rel_key].visits)

        second = orchestrate_turn(
            runtime,
            npc_id=npc_id,
            player_id=player_id,
            text="who are you",
            session_id="swap-s2",
            seed=11,
            include_greeting=True,
            role_plugin=VendorRole(),
        )
        self.assertGreaterEqual(len(second.lines), 1)
        visits_after = int(runtime.mind.players[rel_key].visits)
        self.assertGreater(visits_after, visits_before)
        self.assertIn(rel_key, runtime.mind.players)

    def test_different_npc_ids_keep_separate_memory(self) -> None:
        runtime = create_runtime(role_plugin=BarkeepRole(), persist_enabled=False)
        player_id = "role_swap_user_2"
        a_key = relationship_key("ogbarin", player_id)
        b_key = relationship_key("ogvendor", player_id)

        orchestrate_turn(
            runtime,
            npc_id="ogbarin",
            player_id=player_id,
            text="hello",
            session_id="sep-a1",
            seed=7,
            include_greeting=True,
            role_plugin=BarkeepRole(),
        )
        orchestrate_turn(
            runtime,
            npc_id="ogvendor",
            player_id=player_id,
            text="hello",
            session_id="sep-b1",
            seed=7,
            include_greeting=True,
            role_plugin=VendorRole(),
        )

        self.assertIn(a_key, runtime.mind.players)
        self.assertIn(b_key, runtime.mind.players)
        self.assertNotEqual(a_key, b_key)


if __name__ == "__main__":
    unittest.main(verbosity=2)
