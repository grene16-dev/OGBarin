from __future__ import annotations

from backend.npc_module.contracts import TurnReq
from backend.npc_module.registry import NpcRegistry


def execute_turn(
    registry: NpcRegistry,
    *,
    npc_id: str,
    player_id: str,
    text: str,
    role_id: str | None = None,
    session_id: str | None = None,
    seed: int | None = None,
    include_greeting: bool = True,
    default_role_id: str = "barkeep",
    speaker_label_override: str | None = None,
):
    return registry.turn(
        npc_id=npc_id,
        req=TurnReq(
            player_id=player_id,
            text=text,
            role_id=role_id,
            session_id=session_id,
            seed=seed,
            include_greeting=include_greeting,
        ),
        default_role_id=default_role_id,
        speaker_label_override=speaker_label_override,
    )

