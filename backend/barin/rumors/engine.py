from __future__ import annotations

import random
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, Optional

from .datamodel import Rumor, RumorState
from .persistence import load_rumor_state_from_mind, save_rumor_state_to_mind
from .templates import maybe_with_other_player_reference, mutate_rumor_text, starter_text

BAND_STEP = 0.20
EXPIRY_LAG = 0.12
REFRESH_CHANCE = 1.0
SURFACE_CHANCE = 0.10


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def clamp01(x: float) -> float:
    return max(0.0, min(1.0, float(x)))


def trust01_from_trust(trust: float) -> float:
    return clamp01((float(trust) + 1.0) / 2.0)


def trust_pct_from_trust(trust: float) -> int:
    return int(round((float(trust) + 1.0) * 50.0))


def trust_boundary(trust01: float) -> float:
    t = clamp01(trust01)
    if t >= 1.0:
        return 1.0
    return min(0.8, int(t / BAND_STEP) * BAND_STEP)


def band_index_from_trust(t: float, step: float = BAND_STEP) -> int:
    tt = max(-1.0, min(1.0, float(t)))
    n = min(1.0, max(0.0, ((tt + 1.0) / 2.0) + 1e-12))
    idx = int(n / float(step))
    return max(0, min(4, idx))


def boundary_n_for_transition(old_band: int, new_band: int, step: float = BAND_STEP) -> tuple[float, int]:
    old_idx = max(0, min(4, int(old_band)))
    new_idx = max(0, min(4, int(new_band)))
    if new_idx > old_idx:
        return min(1.0, float(old_idx + 1) * float(step)), 1
    if new_idx < old_idx:
        return max(0.0, float(old_idx) * float(step)), -1
    return max(0.0, min(1.0, float(old_idx) * float(step))), 1


def should_update_rumor(old_t: float, new_t: float) -> bool:
    return band_index_from_trust(old_t) != band_index_from_trust(new_t)


def should_expire_rumor(current_t: float, last_boundary_n: float, last_direction: int, lag: float = EXPIRY_LAG) -> bool:
    n = trust01_from_trust(float(current_t))
    boundary_n = clamp01(float(last_boundary_n))
    direction = 1 if int(last_direction) >= 0 else -1
    progress = n - boundary_n if direction > 0 else boundary_n - n
    return float(progress) + 1e-12 >= float(lag)


def _normalize_faction_id(faction_id: str) -> str:
    return str(faction_id).strip().lower() or "neutral"


def _normalize_player_id(player_id: str) -> str:
    return str(player_id).strip()


def _make_rumor(
    *,
    faction_id: str,
    player_id: str,
    anchor: float,
    text: str,
    revision: int = 0,
    includes_other_player: bool = False,
    other_player_id: Optional[str] = None,
    last_band_index: int = 0,
    last_boundary_n: float = 0.5,
    last_direction: int = 1,
    active: bool = True,
) -> Rumor:
    return Rumor(
        faction_id=_normalize_faction_id(faction_id),
        about_player_id=_normalize_player_id(player_id),
        created_at_iso=_utc_now_iso(),
        trust_anchor=float(anchor),
        expires_above=min(1.0, float(anchor) + 0.12),
        expires_below=max(0.0, float(anchor) - 0.12),
        text=str(text).strip(),
        revision=int(revision),
        includes_other_player=bool(includes_other_player),
        other_player_id=(str(other_player_id).strip() if other_player_id else None),
        last_band_index=max(0, min(4, int(last_band_index))),
        last_boundary_n=clamp01(float(last_boundary_n)),
        last_direction=1 if int(last_direction) >= 0 else -1,
        active=bool(active),
    )


def _pick_style_bias(rng: random.Random) -> str:
    return rng.choice(["light", "default", "wild"])


def _starter_or_mutated_text(base_text: str, rng: random.Random) -> str:
    return mutate_rumor_text(base_text, _pick_style_bias(rng), rng)


def _get_active(state: RumorState, faction_id: str, player_id: str) -> Optional[Rumor]:
    return state.get(_normalize_faction_id(faction_id), _normalize_player_id(player_id))


def ensure_rumor_for_player(
    faction_id: str,
    player_id: str,
    known_players: Iterable[str],
    *,
    state: Optional[RumorState] = None,
    rng: Optional[random.Random] = None,
    trust01: float = 0.5,
) -> Rumor:
    """Ensure a starter rumor exists for (faction, player)."""
    active_state = state if state is not None else RumorState()
    rr = rng or random.Random()
    fid = _normalize_faction_id(faction_id)
    pid = _normalize_player_id(player_id)
    existing = _get_active(active_state, fid, pid)
    if existing is not None:
        return existing

    start_n = clamp01(float(trust01))
    start_band = band_index_from_trust(start_n * 2.0 - 1.0)
    base = starter_text(pid, rr)
    text, inc_other, other = maybe_with_other_player_reference(
        base,
        player_id=pid,
        other_player_ids=known_players,
        rng=rr,
        chance=0.20,
    )
    rumor = _make_rumor(
        faction_id=fid,
        player_id=pid,
        anchor=start_n,
        text=text,
        revision=0,
        includes_other_player=inc_other,
        other_player_id=other,
        last_band_index=start_band,
        last_boundary_n=start_n,
        last_direction=1,
        active=True,
    )
    active_state.set(rumor)
    return rumor


def maybe_update_rumor(
    faction_id: str,
    player_id: str,
    old_trust: float,
    new_trust: float,
    known_players: Iterable[str],
    rng: random.Random,
    *,
    state: Optional[RumorState] = None,
    refresh_chance: float = REFRESH_CHANCE,
) -> Optional[Rumor]:
    """
    Update rumor only when trust crosses a 20% boundary and chance allows.
    Rumors expire when trust moves >=12% beyond their anchor boundary.
    """
    active_state = state if state is not None else RumorState()
    fid = _normalize_faction_id(faction_id)
    pid = _normalize_player_id(player_id)

    old_tt = max(-1.0, min(1.0, float(old_trust)))
    new_tt = max(-1.0, min(1.0, float(new_trust)))
    old01 = trust01_from_trust(old_tt)
    new01 = trust01_from_trust(new_tt)
    old_band = band_index_from_trust(old_tt)
    new_band = band_index_from_trust(new_tt)
    update_trigger = should_update_rumor(old_tt, new_tt)
    active = _get_active(active_state, fid, pid)
    active_before = active

    if active is not None and should_expire_rumor(
        new_tt,
        getattr(active, "last_boundary_n", active.trust_anchor),
        getattr(active, "last_direction", 1),
        lag=EXPIRY_LAG,
    ):
        active_state.remove(fid, pid)
        active = None

    # Starter rumor first: first contact with faction/player.
    if active is None:
        if active_before is not None and not update_trigger:
            return None
        if active_before is not None and rng.random() >= float(refresh_chance):
            return None
        if active_before is None:
            return ensure_rumor_for_player(fid, pid, known_players, state=active_state, rng=rng, trust01=new01)
        boundary_n, direction = boundary_n_for_transition(old_band, new_band, step=BAND_STEP)
        base = starter_text(pid, rng)
        text, inc_other, other = maybe_with_other_player_reference(
            base,
            player_id=pid,
            other_player_ids=known_players,
            rng=rng,
            chance=0.20,
        )
        refreshed_from_expiry = _make_rumor(
            faction_id=fid,
            player_id=pid,
            anchor=boundary_n,
            text=text,
            revision=int(getattr(active_before, "revision", 0)) + 1,
            includes_other_player=inc_other,
            other_player_id=other,
            last_band_index=new_band,
            last_boundary_n=boundary_n,
            last_direction=direction,
            active=True,
        )
        active_state.set(refreshed_from_expiry)
        return refreshed_from_expiry

    if not update_trigger:
        return None

    if rng.random() >= float(refresh_chance):
        return None

    boundary_n, direction = boundary_n_for_transition(old_band, new_band, step=BAND_STEP)
    base = _starter_or_mutated_text(active.text, rng)
    text, inc_other, other = maybe_with_other_player_reference(
        base,
        player_id=pid,
        other_player_ids=known_players,
        rng=rng,
        chance=0.20,
    )
    updated = _make_rumor(
        faction_id=fid,
        player_id=pid,
        anchor=boundary_n,
        text=text,
        revision=active.revision + 1,
        includes_other_player=inc_other,
        other_player_id=other,
        last_band_index=new_band,
        last_boundary_n=boundary_n,
        last_direction=direction,
        active=True,
    )
    active_state.set(updated)
    return updated


def twist_rumor_on_share(
    faction_id: str,
    player_id: str,
    known_players: Iterable[str],
    rng: random.Random,
    *,
    state: RumorState,
) -> Optional[Rumor]:
    """Mutate rumor text each time it is surfaced/shared."""
    rumor = _get_active(state, faction_id, player_id)
    if rumor is None:
        return None
    base = mutate_rumor_text(rumor.text, _pick_style_bias(rng), rng)
    text, inc_other, other = maybe_with_other_player_reference(
        base,
        player_id=_normalize_player_id(player_id),
        other_player_ids=known_players,
        rng=rng,
        chance=0.20,
    )
    updated = _make_rumor(
        faction_id=rumor.faction_id,
        player_id=rumor.about_player_id,
        anchor=rumor.trust_anchor,
        text=text,
        revision=rumor.revision + 1,
        includes_other_player=inc_other,
        other_player_id=other,
    )
    updated.expires_above = rumor.expires_above
    updated.expires_below = rumor.expires_below
    state.set(updated)
    return updated


def get_active_rumor(
    faction_id: str,
    player_id: str,
    *,
    state: Optional[RumorState] = None,
) -> Optional[Rumor]:
    active_state = state if state is not None else RumorState()
    return _get_active(active_state, faction_id, player_id)


def process_rumor_state(
    mind: Any,
    player_model: Any,
    role_id: str,
    old_trust: float,
    new_trust: float,
    rng: random.Random,
    *,
    faction_id: Optional[str] = None,
    known_player_ids_in_faction: Optional[Iterable[str]] = None,
    npc_id: str = "",
    refresh_chance: float = REFRESH_CHANCE,
) -> Dict[str, Any]:
    """
    Thin integration hook for the main engine.
    Keeps rumor logic isolated while returning debug-friendly metadata.
    """
    state = load_rumor_state_from_mind(mind)
    pid = str(getattr(player_model, "player_id", "")).strip()
    player_flags = getattr(player_model, "flags", {}) or {}
    flag_faction_id = ""
    if isinstance(player_flags, dict):
        flag_faction_id = str(player_flags.get("faction_id", "")).strip()
    fid = _normalize_faction_id(faction_id or flag_faction_id or role_id or "neutral")
    known = list(known_player_ids_in_faction or [pid])

    before = get_active_rumor(fid, pid, state=state)
    updated = maybe_update_rumor(
        fid,
        pid,
        old_trust,
        new_trust,
        known,
        rng,
        state=state,
        refresh_chance=refresh_chance,
    )
    after = get_active_rumor(fid, pid, state=state)
    save_rumor_state_to_mind(mind, state)

    return {
        "npc_id": str(npc_id),
        "role_id": str(role_id),
        "faction_id": fid,
        "trust01": trust01_from_trust(new_trust),
        "trust_pct": trust_pct_from_trust(new_trust),
        "anchor": trust_boundary(trust01_from_trust(new_trust)),
        "created": before is None and after is not None,
        "refreshed": updated is not None and before is not None,
        "expired": before is not None and after is None,
        "active_rumor": (after.text if after else ""),
    }


# Compatibility wrappers used by current engine integration.
def maybe_update_rumor_state(
    *,
    mind: Any,
    npc_id: str,
    player: Any,
    role_id: str,
    faction_id: str,
    rng: random.Random,
    known_player_ids_in_faction: Iterable[str],
    refresh_chance: float = REFRESH_CHANCE,
) -> Dict[str, object]:
    flags = getattr(player, "flags", {})
    prev_key = f"rumor_prev_trust01:{_normalize_faction_id(faction_id)}"
    new01 = trust01_from_trust(float(getattr(player, "trust", 0.0)))
    old01 = float(flags.get(prev_key, new01))

    tick = process_rumor_state(
        mind,
        player,
        role_id,
        old01 * 2.0 - 1.0,
        float(getattr(player, "trust", 0.0)),
        rng,
        faction_id=faction_id,
        known_player_ids_in_faction=known_player_ids_in_faction,
        npc_id=npc_id,
        refresh_chance=refresh_chance,
    )

    tick["prev_anchor"] = trust_boundary(old01)
    flags[prev_key] = new01
    setattr(player, "flags", flags)

    return tick


def maybe_surface_rumor_line(
    *,
    mind: Any,
    faction_id: str,
    player_id: str,
    rng: random.Random,
    known_player_ids_in_faction: Iterable[str],
    chance: float = SURFACE_CHANCE,
) -> Optional[str]:
    state = load_rumor_state_from_mind(mind)
    active = get_active_rumor(faction_id, player_id, state=state)
    if active is None:
        return None
    if rng.random() >= float(chance):
        return None
    updated = twist_rumor_on_share(
        faction_id,
        player_id,
        known_player_ids_in_faction,
        rng,
        state=state,
    )
    save_rumor_state_to_mind(mind, state)
    return updated.text if updated else None
