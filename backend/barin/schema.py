# Alpha NPC
# Copyright (c) 2026 John Monroe
# All rights reserved.

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional
import uuid

ReputationBucket = Literal[
    "forgotten",
    "noted",
    "remembered",
    "spoken_of",
    "warned_about",
    "mythic",
]

MemoryLayer = Literal["short", "medium", "long", "myth"]
MemorySource = Literal["world", "player_claim", "rumor", "barin_belief"]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class MemoryEvent:
    """
    Canon: Memory is scarce, biased, and sometimes wrong.
    We store compact 'scars' not full transcripts.
    """

    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    layer: MemoryLayer = "short"
    created_at: str = field(default_factory=utc_now_iso)

    # Truth vs Influence split:
    fact: str = ""  # What happened (best-effort)
    player_claim: str = ""
    world_truth: str = ""
    barin_belief: str = ""
    source: MemorySource = "barin_belief"
    influence: float = 0.0  # How much it affected Barin (0..1)

    # Optional context:
    emotion: float = 0.0  # 0..1 (how emotionally charged it felt)
    tags: List[str] = field(default_factory=list)

    # Distortion controls:
    distorted: bool = False
    distortion_note: str = ""  # how/why it's skewed (internal only)


@dataclass
class PlayerModel:
    player_id: str
    first_seen_at: str = field(default_factory=utc_now_iso)
    last_seen_at: str = field(default_factory=utc_now_iso)
    visits: int = 0
    flags: Dict[str, Any] = field(default_factory=dict)
    interest: int = 1
    last_barin_line: Optional[str] = None

    trust: float = 0.0  # internal scalar (not shown). suggested range -1..+1
    # We DO NOT store "reputation" as a value; we derive it from trust+memories+items.
    # But we keep a cached bucket for speed if desired (can always be recomputed).
    reputation_cache: ReputationBucket = "forgotten"

    # Memory buckets (capped elsewhere):
    short: List[MemoryEvent] = field(default_factory=list)
    medium: List[MemoryEvent] = field(default_factory=list)
    long: List[MemoryEvent] = field(default_factory=list)
    myth: List[MemoryEvent] = field(default_factory=list)

    # Item perception (shadow leaderboard signal)
    # Store only "highest item tier observed" and let perception be non-linear.
    highest_item_tier: int = 0  # 0=none, 1..100


@dataclass
class BarinMind:
    """
    Canon: Barin is the game.
    This is his internal, persistent mind.
    """

    version: str = "barin_mind_v2"
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)

    # Personality constants (immutable-ish)
    persona: Dict[str, str] = field(
        default_factory=lambda: {
            "baseline": "aloof",
            "traits": "observant, selective, biased, guarded, socially intelligent",
            "fear": "irrelevance",  # hidden driver
        }
    )

    # Mutable state (changes frequently)
    mood: Dict[str, float] = field(
        default_factory=lambda: {
            "guarded": 0.6,  # 0..1
            "curious": 0.4,  # 0..1
            "irritated": 0.2,  # 0..1
        }
    )

    # Internal self-role state used for identity replies and trust alignment.
    role: str = "observer"
    role_tags: List[str] = field(default_factory=lambda: ["observer", "watcher", "keeper"])

    # Players Barin has met
    players: Dict[str, PlayerModel] = field(default_factory=dict)

    # Faction-scoped active rumor records:
    # faction_id -> player_id -> rumor payload dict.
    faction_rumors: Dict[str, Dict[str, Dict[str, Any]]] = field(default_factory=dict)

    # Global memory caps (scarcity is canon)
    caps: Dict[str, int] = field(
        default_factory=lambda: {
            "short": 8,
            "medium": 12,
            "long": 6,
            "myth": 6,
        }
    )
