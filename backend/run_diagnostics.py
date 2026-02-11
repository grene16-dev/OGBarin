from __future__ import annotations

from pathlib import Path

from backend.barin.engine import STATE_PATH
from backend.barin.state_store import load_mind


def _fmt_ok(value: bool) -> str:
    return "OK" if value else "FAIL"


def _is_int_like(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def main() -> None:
    state_path = Path(STATE_PATH)
    state_exists = state_path.exists()

    if not state_exists:
        print(f"[STATE] FAIL path={state_path} reason=missing")
        print("[SUMMARY] players=0 checks=0 failed=1")
        return

    try:
        mind = load_mind(state_path)
    except Exception as exc:
        print(f"[STATE] FAIL path={state_path} reason=load_error error={exc}")
        print("[SUMMARY] players=0 checks=0 failed=1")
        return

    print(f"[STATE] OK path={state_path}")

    caps = {
        "short": int(mind.caps.get("short", 0)),
        "medium": int(mind.caps.get("medium", 0)),
        "long": int(mind.caps.get("long", 0)),
        "myth": int(mind.caps.get("myth", 0)),
    }
    print(
        f"[CAPS] short={caps['short']} medium={caps['medium']} "
        f"long={caps['long']} myth={caps['myth']}"
    )

    total_checks = 0
    total_failed = 0

    players = mind.players or {}
    if not players:
        print("[PLAYERS] none")

    for pid in sorted(players.keys()):
        p = players[pid]

        trust_ok = isinstance(p.trust, (int, float)) and -1.0 <= float(p.trust) <= 1.0
        visits_ok = _is_int_like(p.visits) and p.visits >= 0
        flags_ok = isinstance(p.flags, dict)

        mem_counts = {
            "short": len(p.short),
            "medium": len(p.medium),
            "long": len(p.long),
            "myth": len(p.myth),
        }
        cap_ok = all(mem_counts[layer] <= caps[layer] for layer in ["short", "medium", "long", "myth"])

        checks = [trust_ok, visits_ok, flags_ok, cap_ok]
        failed = sum(1 for ok in checks if not ok)

        total_checks += len(checks)
        total_failed += failed

        print(
            f"[P] {pid} "
            f"trust={p.trust:.2f}:{_fmt_ok(trust_ok)} "
            f"visits={p.visits}:{_fmt_ok(visits_ok)} "
            f"flags={len(p.flags) if isinstance(p.flags, dict) else 'n/a'}:{_fmt_ok(flags_ok)} "
            f"mem={mem_counts['short']}/{mem_counts['medium']}/{mem_counts['long']}/{mem_counts['myth']} "
            f"cap={_fmt_ok(cap_ok)}"
        )

    print(
        f"[SUMMARY] players={len(players)} checks={total_checks} failed={total_failed} "
        f"status={'OK' if total_failed == 0 else 'FAIL'}"
    )


if __name__ == "__main__":
    main()
