from __future__ import annotations

from dataclasses import asdict, dataclass
import random
from typing import Any, Dict, Iterable, Optional

from .rumor_distortion import choose_distortion_tier, distort_rumor_text
from .schema import BarinMind, PlayerModel, utc_now_iso

RUMOR_REFRESH_CHANCE = 0.35
RUMOR_SURFACE_CHANCE = 0.10
OTHER_PLAYER_REFERENCE_CHANCE = 0.20
RUMOR_LAG_PCT = 12

_STARTER_SEEDS = (
    "People say you ask questions like you're billing by the answer.",
    "Word is you can turn one simple chat into a full investigation.",
    "Some are saying you collect awkward silences on purpose.",
    "People say you arrive curious and leave with three new suspicions.",
)

_BAND_SEEDS = {
    0: (
        "People are saying your name comes with a cautionary sigh.",
        "Word is your timing still sets teeth on edge.",
    ),
    1: (
        "Some say you're less chaos than before, but still not easy.",
        "People say you are improving, slowly, loudly.",
    ),
    2: (
        "Word is you're becoming readable, which surprises everyone.",
        "Some say you've started sounding like you belong here.",
    ),
    3: (
        "People say your name now buys a little patience.",
        "Word is you've become the person they mention before doors open.",
    ),
    4: (
        "Some say your reputation arrives before your footsteps do.",
        "People say even your mistakes now sound intentional.",
    ),
}

_MUTATION_WRAPPERS = (
    "They've started saying {text}",
    "The room keeps repeating that {text}",
    "By now people swear that {text}",
    "I keep hearing that {text}",
)

_OTHER_PLAYER_WRAPPERS = (
    "They compare you to {other_player_id}, and somehow you're both offended.",
    "Someone said you're the mirror image of {other_player_id}, only louder.",
    "Word is even {other_player_id} sounds subtle next to you.",
)


@dataclass
class RumorRecord:
    text: str
    created_at: str
    origin_band: int
    origin_trust01: float
    share_count: int
    last_shared_at: Optional[str]
    includes_other_player: bool
    other_player_id: Optional[str]
    direction: int = 1
    expires_at_pct: int = 0


def trust_to_pct(trust: float) -> int:
    pct = round((float(trust) + 1.0) * 50.0)
    return max(0, min(100, int(pct)))


def trust_pct_to_band(trust_pct: int) -> int:
    pct = max(0, min(100, int(trust_pct)))
    return min(4, pct // 20)


def _band_floor(band: int) -> int:
    return int(max(0, min(4, band)) * 20)


def _band_ceiling(band: int) -> int:
    b = max(0, min(4, int(band)))
    return 100 if b == 4 else (b * 20) + 19


def _trust01_from_pct(trust_pct: int) -> float:
    return max(0.0, min(1.0, float(trust_pct) / 100.0))


def _bucket(mind: BarinMind, faction_id: str) -> Dict[str, Dict[str, Any]]:
    fid = str(faction_id or "neutral").strip().lower() or "neutral"
    if not isinstance(mind.faction_rumors, dict):
        mind.faction_rumors = {}
    raw = mind.faction_rumors.get(fid)
    if not isinstance(raw, dict):
        raw = {}
        mind.faction_rumors[fid] = raw
    return raw


def _other_players(player_id: str, all_player_ids: Iterable[str]) -> list[str]:
    out = sorted({str(pid).strip() for pid in all_player_ids if str(pid).strip() and str(pid) != str(player_id)})
    return out


def _record_to_dict(rec: RumorRecord) -> Dict[str, Any]:
    return asdict(rec)


def _dict_to_record(raw: Dict[str, Any]) -> RumorRecord:
    return RumorRecord(
        text=str(raw.get("text", "")).strip(),
        created_at=str(raw.get("created_at", "")).strip() or utc_now_iso(),
        origin_band=int(raw.get("origin_band", 0)),
        origin_trust01=float(raw.get("origin_trust01", 0.0)),
        share_count=int(raw.get("share_count", 0)),
        last_shared_at=raw.get("last_shared_at"),
        includes_other_player=bool(raw.get("includes_other_player", False)),
        other_player_id=(str(raw.get("other_player_id")).strip() if raw.get("other_player_id") else None),
        direction=int(raw.get("direction", 1) or 1),
        expires_at_pct=int(raw.get("expires_at_pct", 0) or 0),
    )


def get_active_rumor(mind: BarinMind, faction_id: str, player_id: str) -> Optional[Dict[str, Any]]:
    rec = _bucket(mind, faction_id).get(str(player_id))
    return rec if isinstance(rec, dict) else None


def _spawn_seed_for_band(band: int, rng: random.Random, starter: bool) -> str:
    if starter:
        return rng.choice(_STARTER_SEEDS)
    return rng.choice(_BAND_SEEDS.get(int(band), _BAND_SEEDS[2]))


def _make_record(
    *,
    text: str,
    trust_pct: int,
    band: int,
    direction: int,
) -> RumorRecord:
    if int(direction) < 0:
        start_pct = _band_ceiling(band)
        expires_at = max(0, start_pct - RUMOR_LAG_PCT)
    else:
        start_pct = _band_floor(band)
        expires_at = min(100, start_pct + RUMOR_LAG_PCT)
    return RumorRecord(
        text=str(text).strip(),
        created_at=utc_now_iso(),
        origin_band=int(band),
        origin_trust01=_trust01_from_pct(trust_pct),
        share_count=0,
        last_shared_at=None,
        includes_other_player=False,
        other_player_id=None,
        direction=-1 if int(direction) < 0 else 1,
        expires_at_pct=expires_at,
    )


def _should_expire(rec: RumorRecord, trust_pct: int) -> bool:
    if rec.direction < 0:
        return int(trust_pct) <= int(rec.expires_at_pct)
    return int(trust_pct) >= int(rec.expires_at_pct)


def _create_or_replace_rumor(
    mind: BarinMind,
    *,
    faction_id: str,
    player_id: str,
    trust_pct: int,
    band: int,
    direction: int,
    rng: random.Random,
    starter: bool,
) -> Dict[str, Any]:
    text = _spawn_seed_for_band(band, rng, starter=starter)
    rec = _make_record(text=text, trust_pct=trust_pct, band=band, direction=direction)
    data = _record_to_dict(rec)
    _bucket(mind, faction_id)[str(player_id)] = data
    return data


def on_trust_tick(
    mind: BarinMind,
    player: PlayerModel,
    *,
    faction_id: str,
    trust: float,
    rng: random.Random,
    all_player_ids: Iterable[str],
) -> Dict[str, Any]:
    trust_pct = trust_to_pct(trust)
    band = trust_pct_to_band(trust_pct)
    prev_band_key = f"_rumor_prev_band:{faction_id}"
    seen_key = f"_rumor_seen:{faction_id}"
    prev_band = int(player.flags.get(prev_band_key, band))
    direction = 1 if band >= prev_band else -1

    active_raw = get_active_rumor(mind, faction_id, player.player_id)
    active = _dict_to_record(active_raw) if isinstance(active_raw, dict) else None
    expired = False
    created = False
    refreshed = False

    if active is not None and _should_expire(active, trust_pct):
        _bucket(mind, faction_id).pop(str(player.player_id), None)
        active = None
        expired = True

    if not bool(player.flags.get(seen_key, False)):
        active_raw = _create_or_replace_rumor(
            mind,
            faction_id=faction_id,
            player_id=player.player_id,
            trust_pct=trust_pct,
            band=band,
            direction=direction,
            rng=rng,
            starter=True,
        )
        active = _dict_to_record(active_raw)
        player.flags[seen_key] = True
        created = True
    elif band != prev_band and rng.random() < RUMOR_REFRESH_CHANCE:
        active_raw = _create_or_replace_rumor(
            mind,
            faction_id=faction_id,
            player_id=player.player_id,
            trust_pct=trust_pct,
            band=band,
            direction=direction,
            rng=rng,
            starter=False,
        )
        active = _dict_to_record(active_raw)
        refreshed = True

    player.flags[prev_band_key] = band
    return {
        "trust_pct": trust_pct,
        "band": band,
        "prev_band": prev_band,
        "rumor_created": created,
        "rumor_refreshed": refreshed,
        "rumor_expired": expired,
        "active_rumor": _record_to_dict(active) if active is not None else {},
    }


def maybe_surface_rumor(
    mind: BarinMind,
    *,
    faction_id: str,
    player_id: str,
    rng: random.Random,
    all_player_ids: Iterable[str],
    role_id: str = "barkeep",
    surface_chance: float = RUMOR_SURFACE_CHANCE,
) -> Optional[str]:
    raw = get_active_rumor(mind, faction_id, player_id)
    if not isinstance(raw, dict):
        return None
    if rng.random() >= float(surface_chance):
        return None

    rec = _dict_to_record(raw)
    base = str(rec.text).strip()
    if not base:
        return None

    rec.share_count += 1
    rec.last_shared_at = utc_now_iso()

    wrapped = rng.choice(_MUTATION_WRAPPERS).format(text=base.rstrip(".") + ".")
    includes_other = False
    other_player_id = None
    others = _other_players(player_id, all_player_ids)
    if others and rng.random() < OTHER_PLAYER_REFERENCE_CHANCE:
        includes_other = True
        other_player_id = rng.choice(others)
        wrapped = f"{wrapped} {rng.choice(_OTHER_PLAYER_WRAPPERS).format(other_player_id=other_player_id)}"

    confidence = max(0.2, 0.9 - (0.12 * rec.share_count))
    layer = "myth" if rec.share_count >= 4 else "long"
    tier = choose_distortion_tier(confidence=confidence, memory_layer=layer, role_id=role_id)
    twisted = distort_rumor_text(wrapped, tier=tier, confidence=confidence, rng=rng)
    rec.text = twisted
    rec.includes_other_player = includes_other
    rec.other_player_id = other_player_id

    _bucket(mind, faction_id)[str(player_id)] = _record_to_dict(rec)
    return twisted
