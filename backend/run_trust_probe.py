from __future__ import annotations

import random

from backend.barin.engine import TurnSession, process_turn, start_visit
from backend.barin.schema import BarinMind


def main() -> int:
    mind = BarinMind()
    p = start_visit(mind, "probe_user")
    session = TurnSession(is_first_turn=True, rng_seed=123)
    session.rng = random.Random(123)

    inputs = [
        "thank you",
        "please",
        "i understand",
        "i will not rush you",
        "i'll keep listening",
    ]

    print("[trust_probe] deterministic trust probe")
    for text in inputs:
        result = process_turn(mind, p, text, session=session)
        branch = None
        if isinstance(result.debug, dict):
            branch = result.debug.get("branch_type")
        print(
            f"text={text!r} | trust={p.trust:.2f} | interest={int(getattr(p, 'interest', 1))} "
            f"| intent={result.intent} | low_effort={result.low_effort} | branch={branch}"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
