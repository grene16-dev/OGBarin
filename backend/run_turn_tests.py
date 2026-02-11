from __future__ import annotations

from backend.barin.engine import TurnSession, load_engine, process_turn, save_engine, start_visit


def run_script(player_id: str, inputs: list[str], seed: int = 1337) -> None:
    mind = load_engine()
    p = start_visit(mind, player_id)
    session = TurnSession(is_first_turn=True, rng_seed=seed)

    print(f"[run_turn_tests] player={player_id} seed={seed}")
    for i, text in enumerate(inputs, start=1):
        result = process_turn(mind, p, text, session=session)
        print(f"\nTurn {i} | You: {text}")
        print(
            "meta:",
            {
                "exit": result.exit_requested,
                "intent": result.intent,
                "low_effort": result.low_effort,
                "rumor": result.rumor_fired,
                "irreversible": result.irreversible_fired,
                "need_prompt_next": result.need_prompt_next,
                "brief_reply": result.brief_reply,
            },
        )
        for line in result.lines:
            print(line)
        if result.exit_requested:
            break

    save_engine(mind)
    print("\n[run_turn_tests] done")


if __name__ == "__main__":
    run_script(
        player_id="turn_test_user",
        inputs=[
            "why does this matter?",
            "tell me know",
            "please",
            "what if I leave?",
            "exit",
        ],
        seed=20260210,
    )
