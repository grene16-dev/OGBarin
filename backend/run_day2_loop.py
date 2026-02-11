import argparse
import logging

from backend.barin.engine import (
    create_runtime,
    orchestrate_turn,
)
from backend.barin.roles import BarkeepRole, ROLE_MAP

DEFAULT_NPC_BY_ROLE = {"barkeep": "ogbarin", "vendor": "ogvendor"}
logger = logging.getLogger(__name__)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=None, help="Deterministic RNG seed for this session.")
    parser.add_argument("--role-id", type=str, default="barkeep", help="Role plugin id (barkeep/vendor).")
    parser.add_argument("--npc-id", type=str, default=None, help="NPC relationship id (defaults by role).")
    args = parser.parse_args()

    role_key = str(args.role_id).lower()
    role_cls = ROLE_MAP.get(role_key, BarkeepRole)
    if role_key not in ROLE_MAP:
        logger.warning("Unknown role_id '%s'; falling back to barkeep", args.role_id)
    role_plugin = role_cls()
    resolved_npc_id = (args.npc_id or DEFAULT_NPC_BY_ROLE.get(role_plugin.role_id) or "ogbarin").strip()
    runtime = create_runtime(role_plugin=role_plugin, persist_enabled=True)
    print("\n[OGBarin Day 2 Loop] (type 'exit' to quit)\n")
    print(f"[role={role_plugin.role_id} npc_id={resolved_npc_id}]")

    player_id = input("Enter player_id (e.g., john): ").strip() or "anon"
    session_id = None

    try:
        while True:
            user_text = input("\nYou: ")
            result = orchestrate_turn(
                runtime,
                npc_id=resolved_npc_id,
                player_id=player_id,
                text=user_text,
                session_id=session_id,
                seed=args.seed,
                include_greeting=True,
                role_plugin=role_plugin,
            )
            session_id = result.session_id
            if result.exit_requested:
                break
            for line in result.lines:
                print("\n" + line)
    finally:
        print("\n[Saved Barin state. Goodbye.]\n")


if __name__ == "__main__":
    main()
