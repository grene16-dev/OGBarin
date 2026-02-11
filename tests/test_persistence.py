from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from backend.barin import engine
from backend.barin.engine import create_runtime, orchestrate_turn, relationship_key, sanitize_identifier
from backend.barin.roles.barkeep import BarkeepRole
from backend.barin.state_store import load_mind


class TestPersistenceKeys(unittest.TestCase):
    def test_sanitize_identifier_replaces_colons(self) -> None:
        self.assertEqual(sanitize_identifier("vendor:stall"), "vendor_stall")
        self.assertEqual(sanitize_identifier("john:doe"), "john_doe")

    def test_relationship_key_safe_and_non_conflicting(self) -> None:
        key_a = relationship_key("npc:one", "player")
        key_b = relationship_key("npc", "one:player")
        self.assertEqual(key_a, "npc_one:player")
        self.assertEqual(key_b, "npc:one_player")
        self.assertNotEqual(key_a, key_b)

    def test_colon_npc_id_persists_as_sanitized_composite_key(self) -> None:
        old_state_path = engine.STATE_PATH
        try:
            with tempfile.TemporaryDirectory(prefix="ogbarin_persist_") as td:
                engine.STATE_PATH = Path(td) / "persist.json"
                runtime = create_runtime(role_plugin=BarkeepRole(), persist_enabled=True)
                _ = orchestrate_turn(
                    runtime,
                    npc_id="vendor:stall",
                    player_id="john:doe",
                    text="hello",
                    session_id="s-colon",
                    seed=1,
                    include_greeting=True,
                    role_plugin=BarkeepRole(),
                )
                loaded = load_mind(engine.STATE_PATH)
                self.assertIn("vendor_stall:john_doe", loaded.players)
        finally:
            engine.STATE_PATH = old_state_path


if __name__ == "__main__":
    unittest.main(verbosity=2)

