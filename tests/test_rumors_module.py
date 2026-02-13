from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from backend.barin.rumors import (
    RumorState,
    band_index_from_trust,
    boundary_n_for_transition,
    ensure_rumor_for_player,
    get_active_rumor,
    load_rumor_state,
    maybe_update_rumor,
    mutate_rumor_text,
    save_rumor_state,
    should_expire_rumor,
    should_update_rumor,
    trust01_from_trust,
    twist_rumor_on_share,
)


class _Rng:
    def __init__(self, values: list[float], choice_index: int = 0) -> None:
        self.values = list(values)
        self.i = 0
        self.choice_index = int(choice_index)

    def random(self) -> float:
        if self.i < len(self.values):
            v = float(self.values[self.i])
            self.i += 1
            return v
        return 0.99

    def choice(self, seq):  # noqa: ANN001
        if not seq:
            raise IndexError("empty")
        idx = max(0, min(len(seq) - 1, self.choice_index))
        return seq[idx]


class TestRumorsModule(unittest.TestCase):
    def test_starter_rumor_exists_for_new_player(self) -> None:
        state = RumorState()
        rumor = ensure_rumor_for_player(
            "house",
            "alice",
            known_players=["alice"],
            state=state,
            rng=_Rng([0.9]),
            trust01=0.5,
        )
        self.assertEqual(rumor.faction_id, "house")
        self.assertEqual(rumor.about_player_id, "alice")
        self.assertIsNotNone(get_active_rumor("house", "alice", state=state))

    def test_update_only_on_boundary_crossing(self) -> None:
        state = RumorState()
        ensure_rumor_for_player("house", "alice", ["alice"], state=state, rng=_Rng([0.9]), trust01=0.5)

        same_band = maybe_update_rumor(
            "house",
            "alice",
            old_trust=-0.20,
            new_trust=-0.10,
            known_players=["alice"],
            rng=_Rng([0.0]),
            state=state,
            refresh_chance=1.0,
        )
        self.assertIsNone(same_band)

        crossed = maybe_update_rumor(
            "house",
            "alice",
            old_trust=-0.20,
            new_trust=0.30,
            known_players=["alice"],
            rng=_Rng([0.0]),
            state=state,
            refresh_chance=1.0,
        )
        self.assertIsNotNone(crossed)

    def test_expiry_uses_twelve_percent_lag(self) -> None:
        state = RumorState()
        ensure_rumor_for_player("house", "alice", ["alice"], state=state, rng=_Rng([0.9]), trust01=0.20)
        before = get_active_rumor("house", "alice", state=state)
        self.assertIsNotNone(before)

        # Still inside lag window (anchor 0.2, expires at >=0.32)
        maybe_update_rumor(
            "house",
            "alice",
            old_trust=-0.60,
            new_trust=-0.40,
            known_players=["alice"],
            rng=_Rng([0.99]),
            state=state,
            refresh_chance=0.0,
        )
        still_active = get_active_rumor("house", "alice", state=state)
        self.assertEqual(still_active.created_at_iso, before.created_at_iso)

        # Crosses lag expiry bound with no band change; rumor expires and stays inactive.
        maybe_update_rumor(
            "house",
            "alice",
            old_trust=-0.40,
            new_trust=-0.34,
            known_players=["alice"],
            rng=_Rng([0.9]),
            state=state,
            refresh_chance=0.0,
        )
        after = get_active_rumor("house", "alice", state=state)
        self.assertIsNone(after)

    def test_mutation_produces_variation(self) -> None:
        state = RumorState()
        ensure_rumor_for_player("house", "alice", ["alice", "bob"], state=state, rng=_Rng([0.9]), trust01=0.5)
        before = get_active_rumor("house", "alice", state=state)
        updated = twist_rumor_on_share(
            "house",
            "alice",
            ["alice", "bob"],
            _Rng([0.9], choice_index=0),
            state=state,
        )
        self.assertIsNotNone(updated)
        self.assertNotEqual(before.text, updated.text)

        line = mutate_rumor_text("People say Alice asks too much.", "wild", _Rng([0.9], choice_index=0))
        self.assertTrue(bool(line.strip()))

    def test_one_in_five_other_player_reference(self) -> None:
        state = RumorState()
        rumor = ensure_rumor_for_player(
            "house",
            "alice",
            known_players=["alice", "bob"],
            state=state,
            rng=_Rng([0.1], choice_index=0),
            trust01=0.5,
        )
        self.assertTrue(rumor.includes_other_player)
        self.assertEqual(rumor.other_player_id, "bob")

    def test_persistence_roundtrip(self) -> None:
        state = RumorState()
        ensure_rumor_for_player("house", "alice", ["alice"], state=state, rng=_Rng([0.9]), trust01=0.5)
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "rumors.json"
            save_rumor_state(p, state)
            loaded = load_rumor_state(p)
        self.assertIsNotNone(get_active_rumor("house", "alice", state=loaded))

    def test_scale_helper(self) -> None:
        self.assertAlmostEqual(trust01_from_trust(-1.0), 0.0, places=6)
        self.assertAlmostEqual(trust01_from_trust(1.0), 1.0, places=6)

    def test_band_indices_exact_boundaries(self) -> None:
        # n boundaries: 0.0,0.2,0.4,0.6,0.8,1.0 => t = 2n-1
        self.assertEqual(band_index_from_trust(-1.0), 0)
        self.assertEqual(band_index_from_trust(-0.6), 1)
        self.assertEqual(band_index_from_trust(-0.2), 2)
        self.assertEqual(band_index_from_trust(0.2), 3)
        self.assertEqual(band_index_from_trust(0.6), 4)
        self.assertEqual(band_index_from_trust(1.0), 4)

    def test_upward_transition_boundary_first_crossed(self) -> None:
        boundary_n, direction = boundary_n_for_transition(1, 3)
        self.assertAlmostEqual(boundary_n, 0.4, places=6)
        self.assertEqual(direction, 1)

    def test_big_jump_uses_first_boundary_crossed(self) -> None:
        up_boundary, up_direction = boundary_n_for_transition(0, 4)
        down_boundary, down_direction = boundary_n_for_transition(4, 0)
        self.assertAlmostEqual(up_boundary, 0.2, places=6)
        self.assertEqual(up_direction, 1)
        self.assertAlmostEqual(down_boundary, 0.8, places=6)
        self.assertEqual(down_direction, -1)

    def test_expiry_exactly_at_twelve_percent(self) -> None:
        # boundary_n=0.4, +direction, expires at n=0.52 => t=0.04
        self.assertTrue(should_expire_rumor(0.04, 0.4, 1, lag=0.12))

    def test_hovering_inside_dead_zone_does_not_expire(self) -> None:
        # n=0.519 => progress 0.119
        t = 2.0 * 0.519 - 1.0
        self.assertFalse(should_expire_rumor(t, 0.4, 1, lag=0.12))
        self.assertFalse(should_update_rumor(-0.19, -0.18))


if __name__ == "__main__":
    unittest.main(verbosity=2)
