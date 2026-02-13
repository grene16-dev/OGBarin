from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class NpcConfig:
    npc_id: str
    default_role_id: str = "barkeep"
    faction_id: Optional[str] = None
    persist_enabled: bool = True
    state_path: Optional[str] = None
    speaker_label_override: Optional[str] = None


@dataclass
class TurnReq:
    player_id: str
    text: str
    role_id: Optional[str] = None
    session_id: Optional[str] = None
    seed: Optional[int] = None
    include_greeting: bool = True


@dataclass
class TurnRes:
    lines: list[str] = field(default_factory=list)
    session_id: str = ""
    debug: dict[str, Any] = field(default_factory=dict)
    exit_requested: bool = False
    hint_used: bool = False
    rumor_fired: bool = False
    irreversible_fired: bool = False
    need_prompt_next: bool = False
    brief_reply: bool = False
    meta: dict[str, Any] = field(default_factory=dict)
