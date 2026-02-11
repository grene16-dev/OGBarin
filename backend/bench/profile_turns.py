from __future__ import annotations

import argparse
import cProfile
import io
import pstats
import tempfile
import time
from pathlib import Path

from backend.barin import engine
from backend.barin.engine import create_runtime, orchestrate_turn
from backend.barin.roles.barkeep import BarkeepRole

SCRIPTED_TURNS = (
    "why does this matter?",
    "i think i understand what you're doing.",
    "what do you want from me?",
    "i am sorry for pressing earlier.",
    "maybe we can trade information.",
)


def run_profile(
    *,
    n: int,
    seed: int,
    persist: bool,
    persist_every_n_turns: int,
    top: int,
) -> None:
    old_state_path = engine.STATE_PATH
    tmp_dir: tempfile.TemporaryDirectory[str] | None = None
    try:
        if persist:
            tmp_dir = tempfile.TemporaryDirectory(prefix="ogbarin_bench_")
            engine.STATE_PATH = Path(tmp_dir.name) / "bench_state.json"

        runtime = create_runtime(
            role_plugin=BarkeepRole(),
            persist_enabled=persist,
            persist_every_n_turns=persist_every_n_turns,
        )

        session_id = None
        profile = cProfile.Profile()
        started = time.perf_counter()
        profile.enable()
        for i in range(n):
            text = SCRIPTED_TURNS[i % len(SCRIPTED_TURNS)]
            result = orchestrate_turn(
                runtime,
                player_id="bench_user",
                text=text,
                session_id=session_id,
                seed=seed,
                include_greeting=True,
                role_plugin=runtime.role_plugin,
            )
            session_id = result.session_id
        profile.disable()
        elapsed = time.perf_counter() - started

        print(
            {
                "n": n,
                "seed": seed,
                "persist": persist,
                "persist_every_n_turns": persist_every_n_turns,
                "seconds": round(elapsed, 4),
                "turns_per_sec": round(n / elapsed, 2),
                "ms_per_turn": round((elapsed / n) * 1000, 4),
            }
        )
        buff = io.StringIO()
        pstats.Stats(profile, stream=buff).sort_stats("cumtime").print_stats(top)
        print(buff.getvalue())
    finally:
        engine.STATE_PATH = old_state_path
        if tmp_dir is not None:
            tmp_dir.cleanup()


def main() -> None:
    parser = argparse.ArgumentParser(description="Repeatable cProfile run for orchestrated turns.")
    parser.add_argument("--n", type=int, default=20000, help="Number of orchestrated turns to run.")
    parser.add_argument("--seed", type=int, default=1337, help="Deterministic seed for session RNG.")
    parser.add_argument("--persist", action="store_true", help="Enable persistence during benchmark.")
    parser.add_argument("--persist-every-n-turns", type=int, default=1, help="Persistence batch size.")
    parser.add_argument("--top", type=int, default=12, help="Top profile rows to print.")
    args = parser.parse_args()

    run_profile(
        n=max(1, args.n),
        seed=args.seed,
        persist=bool(args.persist),
        persist_every_n_turns=max(1, args.persist_every_n_turns),
        top=max(1, args.top),
    )


if __name__ == "__main__":
    main()

