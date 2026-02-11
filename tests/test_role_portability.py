from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from backend.barin import engine
from backend.barin.engine import create_runtime, orchestrate_turn
from backend.barin.roles import BarkeepRole, VendorRole
from backend.barin.state_store import load_mind


class TestRolePortability(unittest.TestCase):
    def test_surface_diff_and_persisted_npc_isolation(self) -> None:
        old_state_path = engine.STATE_PATH
        try:
            with tempfile.TemporaryDirectory(prefix="ogbarin_role_port_") as td:
                engine.STATE_PATH = Path(td) / "portable.json"
                runtime = create_runtime(role_plugin=BarkeepRole(), persist_enabled=True)
                player_id = "portable_user"

                barkeep_result = orchestrate_turn(
                    runtime,
                    npc_id="ogbarin",
                    player_id=player_id,
                    text="why does this matter?",
                    session_id="portable-bk",
                    seed=123,
                    include_greeting=True,
                    role_plugin=BarkeepRole(),
                )
                vendor_result = orchestrate_turn(
                    runtime,
                    npc_id="ogvendor",
                    player_id=player_id,
                    text="why does this matter?",
                    session_id="portable-vd",
                    seed=123,
                    include_greeting=True,
                    role_plugin=VendorRole(),
                )

                self.assertTrue(any(line.startswith("Barkeep:") for line in barkeep_result.lines))
                self.assertTrue(any(line.startswith("Vendor:") for line in vendor_result.lines))
                self.assertNotEqual(barkeep_result.lines, vendor_result.lines)

                loaded = load_mind(engine.STATE_PATH)
                self.assertIn("ogbarin:portable_user", loaded.players)
                self.assertIn("ogvendor:portable_user", loaded.players)
        finally:
            engine.STATE_PATH = old_state_path


if __name__ == "__main__":
    unittest.main(verbosity=2)

