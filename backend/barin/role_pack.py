from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Set


@dataclass
class RolePack:
    role_id: str
    display_name: str
    faction_id: str
    self_role: str
    role_tags: List[str]
    identity_lines: List[str]
    misclassification_lines: List[str]
    opening_lines_cold: List[str]
    opening_lines_neutral: List[str]
    opening_lines_warm: List[str]
    alignment_tags: Set[str] = field(default_factory=set)
    misclass_tags: Set[str] = field(default_factory=set)

    def __post_init__(self) -> None:
        self.role_id = str(self.role_id or "unknown").strip().lower() or "unknown"
        self.display_name = str(self.display_name or self.role_id.title()).strip() or self.role_id.title()
        self.faction_id = str(self.faction_id or self.role_id).strip().lower() or self.role_id
        self.self_role = str(self.self_role or "observer").strip() or "observer"

        self.role_tags = [str(x).strip().lower() for x in list(self.role_tags or []) if str(x).strip()]
        if not self.role_tags:
            self.role_tags = [self.self_role.lower()]

        self.identity_lines = [str(x).strip() for x in list(self.identity_lines or []) if str(x).strip()]
        if not self.identity_lines:
            self.identity_lines = [f"I keep to my role as {self.self_role}."]

        self.misclassification_lines = [str(x).strip() for x in list(self.misclassification_lines or []) if str(x).strip()]
        if not self.misclassification_lines:
            self.misclassification_lines = [f"You're reading me wrong. I am {self.self_role}."]

        self.opening_lines_cold = [str(x).strip() for x in list(self.opening_lines_cold or []) if str(x).strip()]
        self.opening_lines_neutral = [str(x).strip() for x in list(self.opening_lines_neutral or []) if str(x).strip()]
        self.opening_lines_warm = [str(x).strip() for x in list(self.opening_lines_warm or []) if str(x).strip()]
        if not self.opening_lines_cold:
            self.opening_lines_cold = [f"Mind your footing. I am {self.self_role} here."]
        if not self.opening_lines_neutral:
            self.opening_lines_neutral = [f"Speak clearly. I serve as {self.self_role}."]
        if not self.opening_lines_warm:
            self.opening_lines_warm = [f"Welcome back. I remain {self.self_role} in this place."]

        self.alignment_tags = {str(x).strip().lower() for x in set(self.alignment_tags or set()) if str(x).strip()}
        self.misclass_tags = {str(x).strip().lower() for x in set(self.misclass_tags or set()) if str(x).strip()}


def _default_pack(role_id: str) -> RolePack:
    rid = str(role_id or "observer").strip().lower() or "observer"
    return RolePack(
        role_id=rid,
        display_name=rid.title(),
        faction_id=rid,
        self_role="observer",
        role_tags=["observer", "keeper"],
        identity_lines=["I am an observer in this room."],
        misclassification_lines=["That's not my role here."],
        opening_lines_cold=["I am watching first, speaking second."],
        opening_lines_neutral=["You have my attention. Speak clearly."],
        opening_lines_warm=["Go on. I'm listening."],
        alignment_tags={"protective_framing"},
        misclass_tags={"meta_ai"},
    )


def get_role_pack(role_id: str) -> RolePack:
    from backend.barin.roles import ROLE_PACKS

    rid = str(role_id or "").strip().lower()
    if rid in ROLE_PACKS:
        return ROLE_PACKS[rid]
    if "barkeep" in ROLE_PACKS:
        return ROLE_PACKS["barkeep"]
    first = next(iter(ROLE_PACKS.values()), None)
    if first is not None:
        return first
    return _default_pack(rid or "barkeep")
