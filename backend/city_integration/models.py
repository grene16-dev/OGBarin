from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Optional


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class NPCDefinition:
    npc_id: str
    display_name: str
    role_id: str
    faction_id: str = "neutral"
    inventory_seed: str = ""
    personality_tags: list[str] = field(default_factory=list)
    inventory: list[str] = field(default_factory=list)
    personality: Dict[str, Any] = field(default_factory=dict)


@dataclass
class CityEvent:
    event_type: str
    player_id: str
    npc_id: Optional[str] = None
    faction_id: Optional[str] = None
    payload: Dict[str, Any] = field(default_factory=dict)
    created_at_iso: str = field(default_factory=utc_now_iso)
