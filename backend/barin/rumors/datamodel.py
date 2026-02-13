from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Optional


@dataclass
class Rumor:
    faction_id: str
    about_player_id: str
    created_at_iso: str
    trust_anchor: float
    expires_above: float
    expires_below: float
    text: str
    revision: int = 0
    includes_other_player: bool = False
    other_player_id: Optional[str] = None
    last_band_index: int = 0
    last_boundary_n: float = 0.5
    last_direction: int = 1
    active: bool = True


@dataclass
class RumorState:
    # faction_id -> about_player_id -> rumor
    rumors_by_faction: Dict[str, Dict[str, Rumor]] = field(default_factory=dict)

    def get(self, faction_id: str, player_id: str) -> Optional[Rumor]:
        fid = str(faction_id).strip().lower()
        pid = str(player_id).strip()
        if not fid or not pid:
            return None
        return self.rumors_by_faction.get(fid, {}).get(pid)

    def set(self, rumor: Rumor) -> Rumor:
        fid = str(rumor.faction_id).strip().lower() or "neutral"
        pid = str(rumor.about_player_id).strip()
        if fid not in self.rumors_by_faction:
            self.rumors_by_faction[fid] = {}
        self.rumors_by_faction[fid][pid] = rumor
        return rumor

    def remove(self, faction_id: str, player_id: str) -> bool:
        fid = str(faction_id).strip().lower() or "neutral"
        pid = str(player_id).strip()
        bucket = self.rumors_by_faction.get(fid)
        if not isinstance(bucket, dict) or pid not in bucket:
            return False
        bucket.pop(pid, None)
        if not bucket:
            self.rumors_by_faction.pop(fid, None)
        return True


def rumor_from_dict(raw: Dict[str, Any]) -> Rumor:
    trust_anchor = float(raw.get("trust_anchor", 0.0))
    return Rumor(
        faction_id=str(raw.get("faction_id", "neutral")).strip().lower() or "neutral",
        about_player_id=str(raw.get("about_player_id", "")).strip(),
        created_at_iso=str(raw.get("created_at_iso", "")).strip(),
        trust_anchor=trust_anchor,
        expires_above=float(raw.get("expires_above", 0.12)),
        expires_below=float(raw.get("expires_below", -0.12)),
        text=str(raw.get("text", "")).strip(),
        revision=int(raw.get("revision", 0)),
        includes_other_player=bool(raw.get("includes_other_player", False)),
        other_player_id=(str(raw.get("other_player_id")).strip() if raw.get("other_player_id") else None),
        last_band_index=int(raw.get("last_band_index", 0)),
        last_boundary_n=float(raw.get("last_boundary_n", trust_anchor)),
        last_direction=int(raw.get("last_direction", 1)),
        active=bool(raw.get("active", True)),
    )


def rumor_to_dict(rumor: Rumor) -> Dict[str, Any]:
    return asdict(rumor)


def rumor_state_from_store(raw: Dict[str, Any]) -> RumorState:
    state = RumorState()
    if not isinstance(raw, dict):
        return state
    for faction_id, players in raw.items():
        fid = str(faction_id).strip().lower()
        if not fid or not isinstance(players, dict):
            continue
        faction_bucket: Dict[str, Rumor] = {}
        for player_id, rumor_raw in players.items():
            if not isinstance(rumor_raw, dict):
                continue
            pid = str(player_id).strip()
            if not pid:
                continue
            rumor = rumor_from_dict(rumor_raw)
            if not rumor.about_player_id:
                rumor.about_player_id = pid
            if not rumor.faction_id:
                rumor.faction_id = fid
            faction_bucket[pid] = rumor
        if faction_bucket:
            state.rumors_by_faction[fid] = faction_bucket
    return state


def rumor_state_to_store(state: RumorState) -> Dict[str, Dict[str, Dict[str, Any]]]:
    out: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for faction_id, players in state.rumors_by_faction.items():
        if not isinstance(players, dict):
            continue
        fid = str(faction_id).strip().lower()
        if not fid:
            continue
        out[fid] = {}
        for player_id, rumor in players.items():
            pid = str(player_id).strip()
            if not pid:
                continue
            out[fid][pid] = rumor_to_dict(rumor)
    return out
