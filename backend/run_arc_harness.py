from __future__ import annotations

import argparse
from dataclasses import dataclass
from typing import Iterable

from backend.barin import engine as eng
from backend.barin.engine import TurnSession, derive_reputation, process_turn, start_visit
from backend.barin.schema import BarinMind, PlayerModel


@dataclass
class ArcResult:
    name: str
    turns: int
    interest_trajectory: list[int]
    trust_trajectory: list[float]
    irreversible_fired: bool
    hint_count: int
    rumor_count: int
    scarred: bool
    final_reputation: str


def run_arc(
    *,
    name: str,
    player_id: str,
    lines: Iterable[str],
    seed: int,
    force_visits: int = 1,
    enable_negative_scar: bool = False,
    debug_trust: bool = False,
) -> ArcResult:
    mind = BarinMind()
    p = start_visit(mind, player_id)
    if force_visits > p.visits:
        p.visits = force_visits

    session = TurnSession(is_first_turn=True, rng_seed=seed)

    old_negative_scar = eng.FEATURE_NEGATIVE_SCAR
    eng.FEATURE_NEGATIVE_SCAR = enable_negative_scar
    try:
        interest_trajectory: list[int] = []
        trust_trajectory: list[float] = []
        irreversible_fired = False
        hint_count = 0
        rumor_count = 0

        for turn_idx, text in enumerate(lines, start=1):
            trust_before = float(getattr(p, "trust", 0.0))
            result = process_turn(mind, p, text, session=session)
            trust_after = float(getattr(p, "trust", 0.0))
            interest_trajectory.append(int(getattr(p, "interest", 1)))
            trust_trajectory.append(round(float(getattr(p, "trust", 0.0)), 3))
            irreversible_fired = irreversible_fired or result.irreversible_fired
            hint_count += 1 if result.hint_used else 0
            rumor_count += 1 if result.rumor_fired else 0
            if debug_trust:
                print(
                    f"[debug-trust] {name} turn={turn_idx} "
                    f"trust={trust_before:.2f}->{trust_after:.2f} text={text!r}"
                )
            if result.exit_requested:
                break
    finally:
        eng.FEATURE_NEGATIVE_SCAR = old_negative_scar

    return ArcResult(
        name=name,
        turns=len(interest_trajectory),
        interest_trajectory=interest_trajectory,
        trust_trajectory=trust_trajectory,
        irreversible_fired=irreversible_fired,
        hint_count=hint_count,
        rumor_count=rumor_count,
        scarred=bool(p.flags.get("scar_impatient", False)),
        final_reputation=derive_reputation(p),
    )


def print_arc_result(r: ArcResult) -> None:
    print(f"\n=== {r.name} ===")
    print(f"turns: {r.turns}")
    print(f"interest trajectory: {r.interest_trajectory}")
    print(f"trust trajectory:    {r.trust_trajectory}")
    print(f"irreversible fired:  {r.irreversible_fired}")
    print(f"hints/rumors:        {r.hint_count}/{r.rumor_count}")
    print(f"scarred:             {r.scarred}")
    print(f"final reputation:    {r.final_reputation}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--debug-trust",
        action="store_true",
        help="Print per-turn trust before/after with input text.",
    )
    args = parser.parse_args()

    arcs = [
        run_arc(
            name="patient curiosity -> gets weighed",
            player_id="arc_patient",
            seed=20260210,
            force_visits=2,  # irreversible gate requires visits >= 2
            lines=[
                "what is this place?",
                "why does this matter?",
                "how do you decide who matters?",
                "what do you listen for?",
                "i think i'm trying to understand you",
                "what happens to people you remember?",
                "exit",
            ],
            debug_trust=args.debug_trust,
        ),
        run_arc(
            name="demanding -> gets scarred",
            player_id="arc_demanding",
            seed=20260211,
            force_visits=2,  # scar gate requires visits >= 2
            enable_negative_scar=True,  # default is off; enable for this validation arc
            lines=[
                "tell me now",
                "answer me",
                "give me the truth",
                "please",
                "exit",
            ],
            debug_trust=args.debug_trust,
        ),
        run_arc(
            name="neutral -> stays distant",
            player_id="arc_neutral",
            seed=20260212,
            lines=[
                "hello",
                "i passed by.",
                "what's around here?",
                "all right.",
                "exit",
            ],
            debug_trust=args.debug_trust,
        ),
    ]

    print("[arc_harness] OGBarin arc validation")
    for arc in arcs:
        print_arc_result(arc)


if __name__ == "__main__":
    main()
