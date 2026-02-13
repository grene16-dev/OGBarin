from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from backend.barin.faction_rumors import (
    get_active_rumor,
    maybe_create_band_rumor,
    maybe_create_starter_rumor,
    maybe_expire_rumor,
    normalize_trust01,
    trust_band,
    twist_rumor_on_share,
)
from backend.barin.schema import BarinMind
from backend.barin.state_store import load_mind, save_mind


class _FixedRng:
    def __init__(self, random_values: list[float], choice_index: int = 0) -> None:
        self._vals = list(random_values)
        self._idx = 0
        self._choice_index = choice_index

    def random(self) -> float:
        if self._idx < len(self._vals):
            v = float(self._vals[self._idx])
            self._idx += 1
            return v
        return 0.99

    def choice(self, seq):  # noqa: ANN001
        if not seq:
            raise IndexError("empty sequence")
        idx = max(0, min(len(seq) - 1, int(self._choice_index)))
        return seq[idx]


class TestFactionRumors(unittest.TestCase):
    def test_starter_rumor_creation(self) -> None:
        mind = BarinMind()
        rng = _FixedRng([0.9])  # no other-player reference
        trust01 = normalize_trust01(0.0)
        rec = maybe_create_starter_rumor(
            mind,
            faction_id="house",
            player_id="alice",
            trust01=trust01,
            band=trust_band(trust01),
            rng=rng,
            all_player_ids=["alice"],
        )
        self.assertIsNotNone(rec)
        self.assertIn("text", rec or {})
        self.assertIn("created_at", rec or {})
        self.assertEqual(get_active_rumor(mind, "house", "alice"), rec)

    def test_only_one_active_rumor_per_player_per_faction(self) -> None:
        mind = BarinMind()
        starter_rng = _FixedRng([0.9], choice_index=0)
        band_rng = _FixedRng([0.0, 0.9], choice_index=1)  # create chance hits; no other-player reference
        t0 = normalize_trust01(-0.2)
        first = maybe_create_starter_rumor(
            mind,
            faction_id="house",
            player_id="alice",
            trust01=t0,
            band=trust_band(t0),
            rng=starter_rng,
            all_player_ids=["alice", "bob"],
        )
        self.assertIsNotNone(first)
        second = maybe_create_band_rumor(
            mind,
            faction_id="house",
            player_id="alice",
            prev_band=1,
            current_band=3,
            trust01=normalize_trust01(0.5),
            rng=band_rng,
            all_player_ids=["alice", "bob"],
        )
        self.assertIsNotNone(second)
        active = get_active_rumor(mind, "house", "alice")
        self.assertEqual(active, second)
        self.assertNotEqual(first.get("text"), active.get("text"))

    def test_persistence_after_save_load(self) -> None:
        mind = BarinMind()
        rng = _FixedRng([0.9])
        maybe_create_starter_rumor(
            mind,
            faction_id="house",
            player_id="alice",
            trust01=0.5,
            band=2,
            rng=rng,
            all_player_ids=["alice"],
        )
        with tempfile.TemporaryDirectory(prefix="faction_rumor_state_") as td:
            path = Path(td) / "mind.json"
            save_mind(path, mind)
            loaded = load_mind(path)
        self.assertIn("house", loaded.faction_rumors)
        self.assertIn("alice", loaded.faction_rumors["house"])

    def test_band_crossing_creation(self) -> None:
        mind = BarinMind()
        rng = _FixedRng([0.0, 0.9])  # start chance passes
        rec = maybe_create_band_rumor(
            mind,
            faction_id="house",
            player_id="alice",
            prev_band=1,
            current_band=2,
            trust01=0.53,
            rng=rng,
            all_player_ids=["alice"],
        )
        self.assertIsNotNone(rec)
        self.assertEqual(rec.get("origin_band"), 2)

    def test_12_percent_lag_decay(self) -> None:
        mind = BarinMind()
        rng = _FixedRng([0.9])
        maybe_create_starter_rumor(
            mind,
            faction_id="house",
            player_id="alice",
            trust01=0.50,
            band=2,
            rng=rng,
            all_player_ids=["alice"],
        )
        self.assertFalse(maybe_expire_rumor(mind, faction_id="house", player_id="alice", current_trust01=0.61))
        self.assertTrue(maybe_expire_rumor(mind, faction_id="house", player_id="alice", current_trust01=0.62))
        self.assertIsNone(get_active_rumor(mind, "house", "alice"))

    def test_other_player_reference_20_percent_seeded(self) -> None:
        mind = BarinMind()
        rng = _FixedRng([0.10], choice_index=0)  # triggers include-other-player
        rec = maybe_create_starter_rumor(
            mind,
            faction_id="house",
            player_id="alice",
            trust01=0.5,
            band=2,
            rng=rng,
            all_player_ids=["alice", "bob"],
        )
        self.assertIsNotNone(rec)
        self.assertTrue(bool(rec.get("includes_other_player")))
        self.assertEqual(rec.get("other_player_id"), "bob")
        self.assertIn("bob", str(rec.get("text", "")))

    def test_faction_isolation(self) -> None:
        mind = BarinMind()
        rng_house = _FixedRng([0.9], choice_index=0)
        rng_archive = _FixedRng([0.9], choice_index=1)
        maybe_create_starter_rumor(
            mind,
            faction_id="house",
            player_id="alice",
            trust01=0.5,
            band=2,
            rng=rng_house,
            all_player_ids=["alice"],
        )
        maybe_create_starter_rumor(
            mind,
            faction_id="archive",
            player_id="alice",
            trust01=0.5,
            band=2,
            rng=rng_archive,
            all_player_ids=["alice"],
        )
        house_before = dict(get_active_rumor(mind, "house", "alice") or {})
        shared = twist_rumor_on_share(mind, faction_id="archive", player_id="alice", rng=_FixedRng([0.5]), role_id="librarian")
        self.assertIsNotNone(shared)
        house_after = dict(get_active_rumor(mind, "house", "alice") or {})
        self.assertEqual(house_before.get("text"), house_after.get("text"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
