from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from backend.npc_module import NpcConfig, NpcModule, TurnReq


class TestNpcModuleWrapper(unittest.TestCase):
    def test_modules_do_not_share_state(self) -> None:
        a = NpcModule(NpcConfig(npc_id="npc_a", default_role_id="barkeep", persist_enabled=False))
        b = NpcModule(NpcConfig(npc_id="npc_b", default_role_id="barkeep", persist_enabled=False))

        a.turn(TurnReq(player_id="shared_player", text="hello"))
        b.turn(TurnReq(player_id="shared_player", text="hello"))

        self.assertIn("npc_a:shared_player", a.runtime.mind.players)
        self.assertNotIn("npc_b:shared_player", a.runtime.mind.players)
        self.assertIn("npc_b:shared_player", b.runtime.mind.players)
        self.assertNotIn("npc_a:shared_player", b.runtime.mind.players)

    def test_role_swap_changes_speaker_label(self) -> None:
        mod = NpcModule(NpcConfig(npc_id="npc_role", default_role_id="barkeep", persist_enabled=False))
        first = mod.turn(TurnReq(player_id="p1", text="hello"))
        self.assertTrue(any(("Barkeep:" in str(x)) or ("Barin:" in str(x)) for x in first.lines))

        mod.set_role("vendor")
        second = mod.turn(TurnReq(player_id="p2", text="hello"))
        self.assertTrue(any("Vendor:" in str(x) for x in second.lines))

    def test_export_import_roundtrip(self) -> None:
        src = NpcModule(NpcConfig(npc_id="npc_src", default_role_id="barkeep", persist_enabled=False))
        src.turn(TurnReq(player_id="carry_player", text="hello"))
        payload = src.export_state()
        self.assertIsInstance(payload, dict)
        self.assertIn("players", payload)

        dst = NpcModule(NpcConfig(npc_id="npc_dst", default_role_id="barkeep", persist_enabled=False))
        dst.import_state(payload)
        out = dst.turn(TurnReq(player_id="carry_player", text="who are you"))
        self.assertGreaterEqual(len(out.lines), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
