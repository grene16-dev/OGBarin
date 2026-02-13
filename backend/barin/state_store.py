# Alpha NPC
# Copyright (c) 2026 John Monroe
# All rights reserved.

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from .schema import BarinMind, PlayerModel, MemoryEvent


def _from_dict_barin(data: Dict[str, Any]) -> BarinMind:
    mind = BarinMind()
    # Shallow fields
    for key in [
        "version",
        "created_at",
        "updated_at",
        "persona",
        "mood",
        "caps",
        "role",
        "role_tags",
        "faction_rumors",
    ]:
        if key in data:
            setattr(mind, key, data[key])
    if not isinstance(getattr(mind, "faction_rumors", None), dict):
        mind.faction_rumors = {}

    # Players
    players_raw = data.get("players", {}) or {}
    mind.players = {}
    for pid, p in players_raw.items():
        npc_id = "ogbarin"
        player_id = pid
        if ":" in pid:
            maybe_npc, maybe_player = pid.split(":", 1)
            if maybe_npc and maybe_player:
                npc_id = maybe_npc
                player_id = maybe_player
        pm = PlayerModel(player_id=player_id)
        for k in [
            "first_seen_at",
            "last_seen_at",
            "visits",
            "trust",
            "reputation_cache",
            "highest_item_tier",
            "flags",
            "interest",
            "last_barin_line",
        ]:
            if k in p:
                setattr(pm, k, p[k])
        if "npc_id" not in pm.flags:
            pm.flags["npc_id"] = npc_id

        # Memories
        for layer in ["short", "medium", "long", "myth"]:
            events = []
            for e in (p.get(layer, []) or []):
                me = MemoryEvent(
                    id=e.get("id", me_id()),
                    layer=e.get("layer", layer),
                    created_at=e.get("created_at", ""),
                    fact=e.get("fact", ""),
                    player_claim=e.get("player_claim", ""),
                    world_truth=e.get("world_truth", ""),
                    barin_belief=e.get("barin_belief", ""),
                    source=e.get("source", "barin_belief"),
                    influence=float(e.get("influence", 0.0)),
                    emotion=float(e.get("emotion", 0.0)),
                    tags=list(e.get("tags", []) or []),
                    distorted=bool(e.get("distorted", False)),
                    distortion_note=e.get("distortion_note", ""),
                )
                if not me.created_at:
                    me.created_at = pm.last_seen_at
                events.append(me)
            setattr(pm, layer, events)

        safe_npc = sanitize_identifier(npc_id)
        safe_player = sanitize_identifier(player_id)
        key = f"{safe_npc}:{safe_player}"
        mind.players[key] = pm

    return mind


def me_id() -> str:
    # fallback id generator without importing uuid here
    import time
    return f"evt_{int(time.time() * 1000)}"


def sanitize_identifier(text: str) -> str:
    return (text or "").replace(":", "_")


def _serialize_event(event: MemoryEvent) -> Dict[str, Any]:
    return {
        "id": event.id,
        "layer": event.layer,
        "created_at": event.created_at,
        "fact": event.fact,
        "player_claim": event.player_claim,
        "world_truth": event.world_truth,
        "barin_belief": event.barin_belief,
        "source": event.source,
        "influence": event.influence,
        "emotion": event.emotion,
        "tags": list(event.tags),
        "distorted": event.distorted,
        "distortion_note": event.distortion_note,
    }


def _serialize_player(player: PlayerModel) -> Dict[str, Any]:
    # Drop helper/cache flags from persistence payload.
    clean_flags = {k: v for k, v in player.flags.items() if not str(k).startswith("_")}
    return {
        "player_id": player.player_id,
        "first_seen_at": player.first_seen_at,
        "last_seen_at": player.last_seen_at,
        "visits": player.visits,
        "trust": player.trust,
        "reputation_cache": player.reputation_cache,
        "highest_item_tier": player.highest_item_tier,
        "flags": clean_flags,
        "interest": player.interest,
        "last_barin_line": player.last_barin_line,
        "short": [_serialize_event(e) for e in player.short],
        "medium": [_serialize_event(e) for e in player.medium],
        "long": [_serialize_event(e) for e in player.long],
        "myth": [_serialize_event(e) for e in player.myth],
    }


def _serialize_mind(mind: BarinMind) -> Dict[str, Any]:
    players: Dict[str, Any] = {}
    for player in mind.players.values():
        npc_id = str(player.flags.get("npc_id", "ogbarin"))
        safe_key = f"{sanitize_identifier(npc_id)}:{sanitize_identifier(player.player_id)}"
        players[safe_key] = _serialize_player(player)
    return {
        "version": mind.version,
        "created_at": mind.created_at,
        "updated_at": mind.updated_at,
        "persona": dict(mind.persona),
        "mood": dict(mind.mood),
        "role": str(getattr(mind, "role", "observer")),
        "role_tags": list(getattr(mind, "role_tags", []) or []),
        "faction_rumors": dict(getattr(mind, "faction_rumors", {}) or {}),
        "caps": dict(mind.caps),
        "players": players,
    }


def save_mind(path: Path, mind: BarinMind) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = _serialize_mind(mind)
    data = json.dumps(payload, indent=2, ensure_ascii=False)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(data, encoding="utf-8")
    tmp.replace(path)


def load_mind(path: Path) -> BarinMind:
    if not path.exists():
        return BarinMind()
    data = json.loads(path.read_text(encoding="utf-8"))
    return _from_dict_barin(data)
