from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from backend.barin.rumor_mill import (
    get_active_rumor,
    maybe_surface_rumor,
    on_trust_tick,
    trust_pct_to_band,
    trust_to_pct,
)
from backend.barin.schema import BarinMind, PlayerModel
from backend.barin.state_store import load_mind, save_mind


class _StubRng:
    def __init__(self, random_values: list[float], choice_index: int = 0) -> None:
        self._values = list(random_values)
        self._idx = 0
        self._choice_index = choice_index

    def random(self) -> float:
        if self._idx < len(self._values):
            value = float(self._values[self._idx])
            self._idx += 1
            return value
        return 0.99

    def choice(self, seq):  # noqa: ANN001
        if not seq:
            raise IndexError("cannot choose from empty sequence")
        idx = max(0, min(len(seq) - 1, int(self._choice_index)))
        return seq[idx]


class TestRumorMill(unittest.TestCase):
    def test_one_rumor_per_faction_player(self) -> None:
        mind = BarinMind()
        p = PlayerModel(player_id="alice", trust=0.0)
        on_trust_tick(mind, p, faction_id="house", trust=0.0, rng=_StubRng([0.9]), all_player_ids=["alice"])
        first = dict(get_active_rumor(mind, "house", "alice") or {})
        # Force a band crossing and refresh chance.
        on_trust_tick(
            mind,
            p,
            faction_id="house",
            trust=0.9,
            rng=_StubRng([0.0]),
            all_player_ids=["alice"],
        )
        second = dict(get_active_rumor(mind, "house", "alice") or {})
        self.assertTrue(first)
        self.assertTrue(second)
        self.assertNotEqual(first.get("text"), second.get("text"))
        self.assertEqual(len(mind.faction_rumors.get("house", {})), 1)

    def test_deterministic_mutation_with_seed(self) -> None:
        def _run_once() -> str:
            mind = BarinMind()
            p = PlayerModel(player_id="alice", trust=0.0)
            on_trust_tick(mind, p, faction_id="house", trust=0.0, rng=_StubRng([0.9]), all_player_ids=["alice", "bob"])
            text = maybe_surface_rumor(
                mind,
                faction_id="house",
                player_id="alice",
                rng=_StubRng([0.0, 0.9], choice_index=0),  # surface, then no other-player reference
                all_player_ids=["alice", "bob"],
                role_id="barkeep",
                surface_chance=1.0,
            )
            return str(text or "")

        self.assertEqual(_run_once(), _run_once())

    def test_other_player_reference_one_in_five(self) -> None:
        mind = BarinMind()
        p = PlayerModel(player_id="alice", trust=0.0)
        on_trust_tick(mind, p, faction_id="house", trust=0.0, rng=_StubRng([0.9]), all_player_ids=["alice", "bob"])
        mutated = maybe_surface_rumor(
            mind,
            faction_id="house",
            player_id="alice",
            rng=_StubRng([0.0, 0.1], choice_index=0),  # surface + include other-player
            all_player_ids=["alice", "bob"],
            role_id="barkeep",
            surface_chance=1.0,
        )
        active = get_active_rumor(mind, "house", "alice") or {}
        self.assertIn("bob", str(mutated))
        self.assertTrue(bool(active.get("includes_other_player")))
        self.assertEqual(active.get("other_player_id"), "bob")

    def test_trust_band_transition_eligibility(self) -> None:
        self.assertEqual(trust_pct_to_band(trust_to_pct(-1.0)), 0)
        self.assertEqual(trust_pct_to_band(trust_to_pct(-0.2)), 2)
        self.assertEqual(trust_pct_to_band(trust_to_pct(1.0)), 4)

    def test_12_percent_expiry_lag(self) -> None:
        mind = BarinMind()
        p = PlayerModel(player_id="alice", trust=0.0)
        on_trust_tick(mind, p, faction_id="house", trust=0.0, rng=_StubRng([0.9]), all_player_ids=["alice"])
        self.assertIsNotNone(get_active_rumor(mind, "house", "alice"))
        # Move trust within lag window after band entry.
        on_trust_tick(mind, p, faction_id="house", trust=0.02, rng=_StubRng([0.9]), all_player_ids=["alice"])
        self.assertIsNotNone(get_active_rumor(mind, "house", "alice"))
        # Cross the lag boundary for expiry.
        on_trust_tick(mind, p, faction_id="house", trust=0.04, rng=_StubRng([0.9]), all_player_ids=["alice"])
        self.assertIsNone(get_active_rumor(mind, "house", "alice"))

    def test_persistence_save_load(self) -> None:
        mind = BarinMind()
        p = PlayerModel(player_id="alice", trust=0.0)
        on_trust_tick(mind, p, faction_id="house", trust=0.0, rng=_StubRng([0.9]), all_player_ids=["alice"])
        with tempfile.TemporaryDirectory(prefix="rumor_mill_state_") as td:
            path = Path(td) / "state.json"
            save_mind(path, mind)
            loaded = load_mind(path)
        self.assertIn("house", loaded.faction_rumors)
        self.assertIn("alice", loaded.faction_rumors["house"])

    def test_no_cross_npc_state_leakage(self) -> None:
        mind = BarinMind()
        p_a = PlayerModel(player_id="alice", trust=-0.5)
        p_b = PlayerModel(player_id="alice", trust=0.8)
        on_trust_tick(mind, p_a, faction_id="house", trust=p_a.trust, rng=_StubRng([0.9]), all_player_ids=["alice"])
        before = p_a.trust
        on_trust_tick(mind, p_b, faction_id="house", trust=p_b.trust, rng=_StubRng([0.0]), all_player_ids=["alice"])
        # Rumor shared at faction layer, but player model trust remains isolated.
        self.assertEqual(p_a.trust, before)
        self.assertEqual(len(mind.faction_rumors.get("house", {})), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
