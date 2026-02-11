"""
Smoke + invariants for process_turn (Barin engine)

Run:
  python backend/tests_smoke_turns.py

What this covers (robust, low-coupling):
- check_irreversible_flag fires once (then never again)
- low-effort path decreases interest + emits a scold
- rumor firing can be forced via seed search; if fired, rumor memory is recorded (when FEATURE_RUMOR_TO_MEMORY=True)
- basic "no crash" scripted turns through process_turn

Notes:
- These tests avoid depending on exact phrasing of Barin lines.
- They try multiple ways to access memory buckets so schema refactors don't break tests easily.
"""

from __future__ import annotations

import pathlib
import copy
import sys
import unittest
from dataclasses import is_dataclass
from typing import Any, Optional

# allow `python backend/tests_smoke_turns.py` from repo root
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))


# --- Imports (keep these exact for your repo layout) ---
from backend.barin.schema import BarinMind, PlayerModel, MemoryEvent
from backend.barin.engine import (
    TurnSession,
    process_turn,
    check_irreversible_flag,
    # These exist in your engine per reports; if you rename, update here:
    start_visit,
    barin_greeting,
    FEATURE_RUMOR_TO_MEMORY,
)


# -------------------------
# Helpers (schema-tolerant)
# -------------------------

def make_fresh_mind() -> BarinMind:
    """
    Prefer in-memory fresh mind to keep tests hermetic.
    Assumes BarinMind has sensible defaults (your reports suggest this).
    """
    mind = BarinMind()  # type: ignore[arg-type]
    return mind


def ensure_player(mind: BarinMind, player_id: str) -> PlayerModel:
    """
    Your CLI uses start_visit(...) which gets/creates player internally.
    We mimic that to keep test behavior aligned with runtime.
    """
    p = start_visit(mind, player_id)  # type: ignore[misc]
    return p


def get_flag(p: PlayerModel, key: str, default: Any = None) -> Any:
    flags = getattr(p, "flags", None)
    if isinstance(flags, dict):
        return flags.get(key, default)
    return default


def set_flag(p: PlayerModel, key: str, value: Any) -> None:
    flags = getattr(p, "flags", None)
    if isinstance(flags, dict):
        flags[key] = value


def count_bucket(p: PlayerModel, bucket: str) -> int:
    """
    Try multiple likely storage layouts for memory buckets.
    Returns 0 if not found.
    """
    # Common patterns:
    # - p.short / p.medium / p.long / p.myth
    direct = getattr(p, bucket, None)
    if isinstance(direct, list):
        return len(direct)

    # - p.memory_buckets: dict[str, list]
    mb = getattr(p, "memory_buckets", None)
    if isinstance(mb, dict) and isinstance(mb.get(bucket), list):
        return len(mb[bucket])

    # - p.memories: dict[str, list]
    mem = getattr(p, "memories", None)
    if isinstance(mem, dict) and isinstance(mem.get(bucket), list):
        return len(mem[bucket])

    # - p.memory: dict[str, list]
    mem2 = getattr(p, "memory", None)
    if isinstance(mem2, dict) and isinstance(mem2.get(bucket), list):
        return len(mem2[bucket])

    return 0


def find_any_rumor_memory(p: PlayerModel) -> bool:
    """
    Look inside myth bucket for an event with source == "rumor"
    or tags/meta marking rumor-seed behavior.
    """
    myth_list = getattr(p, "myth", None)
    if myth_list is None:
        # fall back to generic access
        # try to fetch the list object itself
        for attr in ("memory_buckets", "memories", "memory"):
            d = getattr(p, attr, None)
            if isinstance(d, dict) and isinstance(d.get("myth"), list):
                myth_list = d["myth"]
                break

    if not isinstance(myth_list, list):
        return False

    for ev in myth_list:
        # ev may be a dataclass MemoryEvent or a dict
        if is_dataclass(ev):
            src = getattr(ev, "source", None)
            tags = getattr(ev, "tags", None)
            meta = getattr(ev, "meta", None)
            world_truth = getattr(ev, "world_truth", None)
        elif isinstance(ev, dict):
            src = ev.get("source")
            tags = ev.get("tags")
            meta = ev.get("meta")
            world_truth = ev.get("world_truth")
        else:
            continue

        if src == "rumor":
            return True
        if isinstance(tags, (list, tuple)) and any("rumor" in str(t) for t in tags):
            return True
        if isinstance(meta, dict) and ("rumor" in str(meta.get("kind", "")) or "rumor" in str(meta)):
            return True
        if world_truth and "rumor" in str(world_truth).lower():
            return True

    return False


def find_seed_that_hints(
    mind: BarinMind,
    p: PlayerModel,
    text: str,
    *,
    max_seed: int = 5000,
) -> Optional[int]:
    for seed in range(max_seed):
        mind_probe = copy.deepcopy(mind)
        p_probe = copy.deepcopy(p)
        session = TurnSession(is_first_turn=False, rng_seed=seed)
        r = process_turn(mind_probe, p_probe, text, session=session)
        if r.hint_used:
            return seed
    return None


# -------------
# The tests
# -------------

class TestProcessTurnSmoke(unittest.TestCase):
    def setUp(self) -> None:
        self.mind = make_fresh_mind()
        self.player_id = "tests_smoke_user"
        self.p = ensure_player(self.mind, self.player_id)
        self.session = TurnSession(is_first_turn=True, rng_seed=None)

        # greet once (should not crash); not asserting text
        _ = barin_greeting(self.mind, self.p)

    def test_irreversible_flag_fires_once(self) -> None:
        # Arrange: set gates satisfied
        self.p.trust = 0.5  # trust range in your engine is -1..1
        self.p.visits = max(getattr(self.p, "visits", 0), 2)
        self.p.interest = 2
        set_flag(self.p, "last_intent", "question")
        # ensure not already weighed
        set_flag(self.p, "has_been_weighed", False)

        # Act: first check should fire
        first = check_irreversible_flag(self.p)

        # Assert: it returned something AND set flag
        self.assertIsNotNone(first)
        self.assertTrue(get_flag(self.p, "has_been_weighed", False))

        # Act: second check should not fire
        second = check_irreversible_flag(self.p)
        self.assertIsNone(second)

    def test_low_effort_decreases_interest_and_scolds(self) -> None:
        # Arrange
        self.p.interest = 2

        # Act
        result = process_turn(self.mind, self.p, "please", session=self.session)

        # Assert
        self.assertTrue(result.low_effort, "Expected 'please' to take low-effort path")
        self.assertLessEqual(self.p.interest, 1, "Low-effort should decrease interest by at least 1")
        self.assertTrue(any("Barin:" in ln for ln in result.lines), "Should emit at least one Barin line on scold path")

    def test_rumor_seed_records_myth_memory_when_fired(self) -> None:
        self.assertTrue(
            FEATURE_RUMOR_TO_MEMORY,
            "Rumor-to-memory feature flag is off; this smoke suite expects it enabled.",
        )
        # Arrange: high interest to allow rumor, and ensure no myth memories initially
        self.p.interest = 3
        before_myth = count_bucket(self.p, "myth")

        # We don't know which seed will trigger random.random() < 0.25, so search deterministically.
        fired = False
        for seed in range(0, 500):
            session = TurnSession(is_first_turn=False, rng_seed=seed)
            # Use a neutral, non-low-effort input
            r = process_turn(self.mind, self.p, "why does this matter?", session=session)
            if r.rumor_fired:
                fired = True
                break

        self.assertTrue(fired, "Expected to find a seed that triggers rumor within 0..499")

        after_myth = count_bucket(self.p, "myth")

        # We expect either myth count increased OR a rumor-tagged memory exists in myth.
        self.assertTrue(
            (after_myth > before_myth) or find_any_rumor_memory(self.p),
            "Rumor fired but did not observe myth memory recording (count or source/tag check failed).",
        )

    def test_basic_no_crash_script(self) -> None:
        # A tiny scripted arc, mostly ensuring no exceptions and state updates are plausible.
        script = [
            "what is this place?",
            "tell me now",               # demand-style input
            "why do you care who I am?", # question/reflection
            "ok",                        # could be low-effort depending on your detector
        ]

        for text in script:
            r = process_turn(self.mind, self.p, text, session=self.session)
            # Should always return a TurnResult
            self.assertIsNotNone(r)
            # Should typically emit at least one line unless your engine intentionally stays silent
            self.assertTrue(isinstance(r.lines, list))
            # Should never request exit
            self.assertFalse(r.exit_requested)

        # Exit should be caught engine-side
        r_exit = process_turn(self.mind, self.p, "exit", session=self.session)
        self.assertTrue(r_exit.exit_requested)
        self.assertEqual(r_exit.lines, [])

    def test_demand_over_hint_precedence_non_skipping(self) -> None:
        # Make hint path eligible.
        # Keep trust high enough for hint chance, but below status-branch cutoff (>0.3).
        self.p.trust = 0.3
        self.p.interest = 3
        set_flag(self.p, "last_intent", "question")
        self.p.medium.append(
            MemoryEvent(
                layer="medium",
                fact="Player said something that felt personal.",
                barin_belief="Player said something that felt personal.",
                influence=0.7,
                emotion=0.6,
            )
        )
        demand_text = "tell me now"

        # Find a seed that triggers hint on a non-demand input.
        seed = find_seed_that_hints(self.mind, self.p, "why does this matter?", max_seed=8000)
        self.assertIsNotNone(seed, "Could not find a seed that triggers hint_used; hint pipeline may be broken or too strict.")

        # Same seed on a demand should not hint.
        session = TurnSession(is_first_turn=False, rng_seed=seed)
        r = process_turn(self.mind, self.p, demand_text, session=session)
        self.assertFalse(r.hint_used, "Demand must suppress memory hint (hint_used should be False).")

    def test_hint_pause_gate_blocks_consecutive_hints_non_skipping(self) -> None:
        # Keep trust high enough for hint chance, but below status-branch cutoff (>0.3).
        self.p.trust = 0.3
        self.p.interest = 3
        set_flag(self.p, "last_intent", "question")
        self.p.medium.append(
            MemoryEvent(
                layer="medium",
                fact="Player said something that felt personal.",
                barin_belief="Player said something that felt personal.",
                influence=0.7,
                emotion=0.6,
            )
        )

        seed = find_seed_that_hints(self.mind, self.p, "why does this matter?", max_seed=8000)
        self.assertIsNotNone(seed, "Could not find a seed that triggers hint_used; hint pipeline may be broken or too strict.")

        # Turn 1: should hint.
        session1 = TurnSession(is_first_turn=False, rng_seed=seed)
        r1 = process_turn(self.mind, self.p, "why does this matter?", session=session1)
        self.assertTrue(r1.hint_used, "Expected first turn to use a memory hint with the chosen seed.")

        # Turn 2: same seed should still be blocked by pause gate.
        session2 = TurnSession(is_first_turn=False, rng_seed=seed)
        r2 = process_turn(self.mind, self.p, "why does this matter?", session=session2)
        self.assertFalse(r2.hint_used, "Pause gate should prevent consecutive hints even under identical RNG.")


if __name__ == "__main__":
    unittest.main(verbosity=2)
