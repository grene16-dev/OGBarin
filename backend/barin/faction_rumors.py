from __future__ import annotations

import random
from typing import Any, Dict, Iterable, Optional

from .rumor_distortion import choose_distortion_tier, distort_rumor_text
from .schema import BarinMind, utc_now_iso

RUMOR_START_CHANCE = 0.18
RUMOR_OTHER_PLAYER_CHANCE = 0.20
RUMOR_DECAY_TRUST01_DELTA = 0.12

STARTER_RUMORS = (
    "People say you ask a lot of questions.",
    "Some folks say you walk in like the room owes you an answer.",
    "Word is you test every door before picking one.",
    "They say you collect details like they're chips at a table.",
)

BAND_RUMORS = {
    0: (
        "People are saying you leave more doubt than trust behind.",
        "Word is your name travels with a warning attached.",
    ),
    1: (
        "Some are saying you're still a risk, just quieter about it.",
        "The talk says you're learning the room, but not trusted yet.",
    ),
    2: (
        "People say you're becoming readable, which is new.",
        "Word is you've started sounding less like trouble.",
    ),
    3: (
        "Some say you've earned a little patience around here.",
        "They say your name now buys a moment before judgment.",
    ),
    4: (
        "People say your name opens doors before you knock.",
        "Word is you've become the kind of story others repeat with respect.",
    ),
}


def normalize_trust01(trust: float) -> float:
    raw = (float(trust) + 1.0) / 2.0
    return max(0.0, min(1.0, raw))


def trust_band(trust01: float) -> int:
    t = max(0.0, min(1.0, float(trust01)))
    return min(4, int(t / 0.20))


def _bucket(mind: BarinMind, faction_id: str) -> Dict[str, Dict[str, Any]]:
    faction_key = str(faction_id or "neutral").strip().lower() or "neutral"
    if not isinstance(mind.faction_rumors, dict):
        mind.faction_rumors = {}
    existing = mind.faction_rumors.get(faction_key)
    if not isinstance(existing, dict):
        existing = {}
        mind.faction_rumors[faction_key] = existing
    return existing


def get_active_rumor(mind: BarinMind, faction_id: str, player_id: str) -> Optional[Dict[str, Any]]:
    b = _bucket(mind, faction_id)
    rec = b.get(str(player_id))
    return rec if isinstance(rec, dict) else None


def _pick_other_player(player_id: str, all_player_ids: Iterable[str], rng: random.Random) -> Optional[str]:
    others = sorted({str(pid).strip() for pid in all_player_ids if str(pid).strip() and str(pid) != str(player_id)})
    return rng.choice(others) if others else None


def _compose_record(
    *,
    text: str,
    origin_band: int,
    origin_trust01: float,
    includes_other_player: bool,
    other_player_id: Optional[str],
) -> Dict[str, Any]:
    return {
        "text": str(text).strip(),
        "created_at": utc_now_iso(),
        "origin_band": int(origin_band),
        "origin_trust01": float(origin_trust01),
        "share_count": 0,
        "last_shared_at": None,
        "includes_other_player": bool(includes_other_player),
        "other_player_id": str(other_player_id) if other_player_id else None,
    }


def _rumor_text_with_optional_other(
    *,
    base_text: str,
    player_id: str,
    all_player_ids: Iterable[str],
    rng: random.Random,
) -> tuple[str, bool, Optional[str]]:
    other_player_id = None
    includes_other = False
    text = str(base_text).strip()
    if rng.random() < RUMOR_OTHER_PLAYER_CHANCE:
        other_player_id = _pick_other_player(player_id, all_player_ids, rng)
        if other_player_id:
            includes_other = True
            text = f"{text} Some even compare you to {other_player_id}."
    return text, includes_other, other_player_id


def maybe_create_starter_rumor(
    mind: BarinMind,
    *,
    faction_id: str,
    player_id: str,
    trust01: float,
    band: int,
    rng: random.Random,
    all_player_ids: Iterable[str],
) -> Optional[Dict[str, Any]]:
    if get_active_rumor(mind, faction_id, player_id) is not None:
        return None
    base = rng.choice(STARTER_RUMORS)
    text, includes_other, other_player_id = _rumor_text_with_optional_other(
        base_text=base,
        player_id=player_id,
        all_player_ids=all_player_ids,
        rng=rng,
    )
    rec = _compose_record(
        text=text,
        origin_band=band,
        origin_trust01=trust01,
        includes_other_player=includes_other,
        other_player_id=other_player_id,
    )
    _bucket(mind, faction_id)[str(player_id)] = rec
    return rec


def maybe_create_band_rumor(
    mind: BarinMind,
    *,
    faction_id: str,
    player_id: str,
    prev_band: int,
    current_band: int,
    trust01: float,
    rng: random.Random,
    all_player_ids: Iterable[str],
) -> Optional[Dict[str, Any]]:
    if int(prev_band) == int(current_band):
        return None
    if rng.random() >= RUMOR_START_CHANCE:
        return None
    pool = BAND_RUMORS.get(int(current_band), BAND_RUMORS[2])
    base = rng.choice(pool)
    text, includes_other, other_player_id = _rumor_text_with_optional_other(
        base_text=base,
        player_id=player_id,
        all_player_ids=all_player_ids,
        rng=rng,
    )
    rec = _compose_record(
        text=text,
        origin_band=current_band,
        origin_trust01=trust01,
        includes_other_player=includes_other,
        other_player_id=other_player_id,
    )
    # one active rumor per player per faction: replace in place.
    _bucket(mind, faction_id)[str(player_id)] = rec
    return rec


def maybe_expire_rumor(
    mind: BarinMind,
    *,
    faction_id: str,
    player_id: str,
    current_trust01: float,
) -> bool:
    rec = get_active_rumor(mind, faction_id, player_id)
    if rec is None:
        return False
    origin = float(rec.get("origin_trust01", 0.5))
    if abs(float(current_trust01) - origin) < RUMOR_DECAY_TRUST01_DELTA:
        return False
    _bucket(mind, faction_id).pop(str(player_id), None)
    return True


def twist_rumor_on_share(
    mind: BarinMind,
    *,
    faction_id: str,
    player_id: str,
    rng: random.Random,
    role_id: str = "barkeep",
) -> Optional[str]:
    rec = get_active_rumor(mind, faction_id, player_id)
    if rec is None:
        return None
    raw = str(rec.get("text", "")).strip()
    if not raw:
        return None
    share_count = int(rec.get("share_count", 0)) + 1
    rec["share_count"] = share_count
    rec["last_shared_at"] = utc_now_iso()
    confidence = max(0.15, 0.90 - (share_count * 0.15))
    mem_layer = "myth" if share_count >= 4 else "long"
    tier = choose_distortion_tier(confidence=confidence, memory_layer=mem_layer, role_id=role_id)
    twisted = distort_rumor_text(raw, tier=tier, confidence=confidence, rng=rng)
    rec["text"] = twisted
    return twisted
