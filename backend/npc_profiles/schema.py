from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class NPCProfile:
    npc_id: str
    display_name: str
    default_role_id: str
    faction_id: str
    inventory: List[str] = field(default_factory=list)
    job_title: str = ""
    traits: Dict[str, Any] = field(default_factory=dict)
    created_at_iso: str = field(default_factory=utc_now_iso)
    updated_at_iso: str = field(default_factory=utc_now_iso)

    @property
    def role_id(self) -> str:
        # Backward-compatible alias for older call sites.
        return self.default_role_id

    @role_id.setter
    def role_id(self, value: str) -> None:
        self.default_role_id = str(value or "").strip().lower()

    def normalized(self) -> "NPCProfile":
        self.npc_id = str(self.npc_id or "barin").strip().lower() or "barin"
        self.default_role_id = str(self.default_role_id or "barkeep").strip().lower() or "barkeep"
        self.faction_id = str(self.faction_id or "neutral").strip().lower() or "neutral"
        self.display_name = str(self.display_name or self.default_role_id.title()).strip() or self.default_role_id.title()
        self.inventory = [str(x).strip() for x in list(self.inventory or []) if str(x).strip()]
        self.job_title = str(self.job_title or "").strip()
        self.traits = dict(self.traits or {})
        self.created_at_iso = str(self.created_at_iso or utc_now_iso())
        self.updated_at_iso = str(self.updated_at_iso or utc_now_iso())
        return self


def profile_from_dict(raw: Dict[str, Any]) -> NPCProfile:
    default_role_id = str(raw.get("default_role_id", raw.get("role_id", "barkeep")))
    p = NPCProfile(
        npc_id=str(raw.get("npc_id", "barin")),
        display_name=str(raw.get("display_name", "")),
        default_role_id=default_role_id,
        faction_id=str(raw.get("faction_id", "neutral")),
        inventory=[str(x) for x in list(raw.get("inventory", []) or [])],
        job_title=str(raw.get("job_title", "")),
        traits=dict(raw.get("traits", {}) or {}),
        created_at_iso=str(raw.get("created_at_iso", "")),
        updated_at_iso=str(raw.get("updated_at_iso", "")),
    )
    return p.normalized()


def profile_to_dict(profile: NPCProfile) -> Dict[str, Any]:
    return asdict(profile.normalized())
