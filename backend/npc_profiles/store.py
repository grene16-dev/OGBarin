from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

from .defaults import default_profiles
from .schema import NPCProfile, profile_from_dict, profile_to_dict, utc_now_iso

_STORE_PATH = Path(__file__).resolve().parents[1] / "data" / "npc_profiles.json"
_PROFILE_CACHE: Optional[Dict[str, NPCProfile]] = None


def _load_raw() -> Dict[str, dict]:
    if not _STORE_PATH.exists():
        return {}
    try:
        data = json.loads(_STORE_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_raw(raw: Dict[str, dict]) -> None:
    _STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(raw, indent=2, ensure_ascii=False)
    tmp_file = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            delete=False,
            dir=str(_STORE_PATH.parent),
            suffix=".tmp",
        ) as fh:
            fh.write(payload)
            tmp_file = fh.name
        if tmp_file:
            os.replace(tmp_file, _STORE_PATH)
    finally:
        if tmp_file and os.path.exists(tmp_file):
            try:
                os.remove(tmp_file)
            except OSError:
                pass


def load_profiles() -> Dict[str, NPCProfile]:
    global _PROFILE_CACHE
    if _PROFILE_CACHE is not None:
        return {k: v.normalized() for k, v in _PROFILE_CACHE.items()}

    raw = _load_raw()
    out: Dict[str, NPCProfile] = {}
    for key, val in raw.items():
        if not isinstance(val, dict):
            continue
        p = profile_from_dict(val)
        out[p.npc_id] = p
    if not out:
        out = default_profiles()
        save_profiles(out)
    else:
        seeded = default_profiles()
        changed = False
        for key, val in seeded.items():
            if key not in out:
                out[key] = val
                changed = True
        if changed:
            save_profiles(out)
    _PROFILE_CACHE = {k: v.normalized() for k, v in out.items()}
    return {k: v.normalized() for k, v in _PROFILE_CACHE.items()}


def save_profiles(profiles: Dict[str, NPCProfile]) -> None:
    global _PROFILE_CACHE
    raw: Dict[str, dict] = {}
    for key, p in profiles.items():
        if not isinstance(p, NPCProfile):
            continue
        normalized = p.normalized()
        raw[str(key).strip().lower() or normalized.npc_id] = profile_to_dict(normalized)
    _save_raw(raw)
    _PROFILE_CACHE = {k: profile_from_dict(v) for k, v in raw.items() if isinstance(v, dict)}


def list_npc_ids() -> list[str]:
    ids = sorted(load_profiles().keys())
    if "barin" in ids:
        ids.remove("barin")
        ids.insert(0, "barin")
    return ids or ["barin"]


def list_profiles() -> list[NPCProfile]:
    return [p.normalized() for p in load_profiles().values()]


def list_npc_summaries() -> list[Dict[str, Any]]:
    profiles = load_profiles()
    ids = list_npc_ids()
    out: list[Dict[str, Any]] = []
    for npc_id in ids:
        p = profiles.get(npc_id)
        if p is None:
            continue
        out.append(
            {
                "npc_id": p.npc_id,
                "display_name": p.display_name,
                "default_role_id": p.default_role_id,
                "faction_id": p.faction_id,
            }
        )
    return out


def get_profile(npc_id: str) -> Optional[NPCProfile]:
    key = str(npc_id or "").strip().lower()
    if not key:
        return None
    p = load_profiles().get(key)
    return p.normalized() if p is not None else None


def get_or_create_profile(npc_id: str) -> NPCProfile:
    key = str(npc_id or "barin").strip().lower() or "barin"
    profiles = load_profiles()
    p = profiles.get(key)
    if p is None:
        p = NPCProfile(
            npc_id=key,
            display_name=key.title(),
            default_role_id="barkeep",
            faction_id="neutral",
            inventory=[],
        ).normalized()
        profiles[key] = p
        save_profiles(profiles)
    return p.normalized()


def upsert_profile(profile: NPCProfile) -> NPCProfile:
    profiles = load_profiles()
    normalized = profile.normalized()
    profiles[normalized.npc_id] = normalized
    save_profiles(profiles)
    return profiles[normalized.npc_id]


def upsert_profile_fields(
    *,
    npc_id: str,
    default_role_id: Optional[str] = None,
    faction_id: Optional[str] = None,
    display_name: Optional[str] = None,
    inventory: Optional[Iterable[str]] = None,
    job_title: Optional[str] = None,
    traits: Optional[dict] = None,
) -> NPCProfile:
    key = str(npc_id or "barin").strip().lower() or "barin"
    profiles = load_profiles()
    existing = profiles.get(
        key,
        NPCProfile(
            npc_id=key,
            display_name=key.title(),
            default_role_id="barkeep",
            faction_id="neutral",
            inventory=[],
        ).normalized(),
    )
    if default_role_id is not None:
        existing.default_role_id = str(default_role_id).strip().lower() or existing.default_role_id
    if faction_id is not None:
        existing.faction_id = str(faction_id).strip().lower() or existing.faction_id
    if display_name is not None:
        existing.display_name = str(display_name).strip() or existing.display_name
    if inventory is not None:
        existing.inventory = [str(x).strip() for x in list(inventory) if str(x).strip()]
    if job_title is not None:
        existing.job_title = str(job_title).strip()
    if traits is not None:
        existing.traits = dict(traits)
    if not existing.created_at_iso:
        existing.created_at_iso = utc_now_iso()
    existing.updated_at_iso = utc_now_iso()
    return upsert_profile(existing.normalized())
