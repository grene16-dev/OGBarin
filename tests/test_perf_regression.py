from __future__ import annotations

import time
import unittest

from backend.barin.engine import create_runtime, orchestrate_turn
from backend.barin.roles.barkeep import BarkeepRole

SCRIPTED_TURNS = (
    "why does this matter?",
    "i think i understand what you're doing.",
    "what do you want from me?",
    "i am sorry for pressing earlier.",
    "maybe we can trade information.",
)


class TestPerformanceRegression(unittest.TestCase):
    def test_20k_turns_under_threshold(self) -> None:
        n = 20000
        threshold_seconds = 8.0
        runtime = create_runtime(role_plugin=BarkeepRole(), persist_enabled=False)
        session_id = None

        started = time.perf_counter()
        for i in range(n):
            text = SCRIPTED_TURNS[i % len(SCRIPTED_TURNS)]
            result = orchestrate_turn(
                runtime,
                player_id="perf_regression_user",
                text=text,
                session_id=session_id,
                seed=1337,
                include_greeting=True,
                role_plugin=runtime.role_plugin,
            )
            session_id = result.session_id
        elapsed = time.perf_counter() - started

        self.assertLess(
            elapsed,
            threshold_seconds,
            f"Performance regression: {n} turns took {elapsed:.3f}s (threshold {threshold_seconds:.3f}s)",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)

