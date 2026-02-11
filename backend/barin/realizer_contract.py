from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class TurnPlan:
    player_id: str
    npc_id: str
    role_id: str
    intent: str
    seed: int | None = None
    session_id: str | None = None
    tone_profile: dict[str, Any] = field(default_factory=dict)
    domain_rules: dict[str, Any] = field(default_factory=dict)
    required_beats: dict[str, Any] = field(default_factory=dict)
    selected_memory_snippets: list[str] = field(default_factory=list)
    key_facts: list[str] = field(default_factory=list)
    banned_phrases: list[str] = field(default_factory=list)
    max_lines: int = 1


@dataclass
class RealizedText:
    lines: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)


class TextRealizer(ABC):
    realizer_id: str

    @abstractmethod
    def realize(self, plan: TurnPlan) -> RealizedText:
        raise NotImplementedError

