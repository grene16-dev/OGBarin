from __future__ import annotations

import random
from typing import Any, Dict, Iterable, Optional

from backend.barin.engine import relationship_key
from backend.barin.rumors import (
    Rumor,
    RumorState,
    ensure_rumor_for_player,
    get_active_rumor,
    load_rumor_state_from_mind,
    maybe_update_rumor,
    save_rumor_state_to_mind,
    twist_rumor_on_share,
)

from .models import CityEvent, NPCDefinition
from .npc_registry import NPCRegistry


class CityAdapter:
    """Thin host adapter for City events and NPC dialogue."""

    def __init__(self, registry: NPCRegistry):
        self.registry = registry
        self._player_context: dict[str, Dict[str, Any]] = {}
        self._events: list[CityEvent] = []
        self._known_players_by_faction: dict[str, set[str]] = {}

    def register_npc(self, definition: NPCDefinition) -> NPCDefinition:
        return self.registry.register(definition)

    def _remember_player_in_faction(self, faction_id: str, player_id: str) -> None:
        fid = str(faction_id or "neutral").strip().lower() or "neutral"
        pid = str(player_id or "").strip()
        if not pid:
            return
        bucket = self._known_players_by_faction.setdefault(fid, set())
        bucket.add(pid)

    def _known_players(self, faction_id: str) -> list[str]:
        fid = str(faction_id or "neutral").strip().lower() or "neutral"
        return sorted(self._known_players_by_faction.get(fid, set()))

    def _faction_for_npc(self, npc_id: str, fallback: str = "neutral") -> str:
        definition = self.registry.get_definition(npc_id)
        if definition is not None:
            return str(definition.faction_id or fallback).strip().lower() or fallback
        return str(fallback or "neutral").strip().lower() or "neutral"

    def _sync_rumor_across_faction(self, *, faction_id: str, rumor: Rumor) -> None:
        for npc_id in self.registry.npc_ids_for_faction(faction_id):
            module = self.registry.resolve_module(npc_id)
            state = load_rumor_state_from_mind(module.runtime.mind)
            if not isinstance(state, RumorState):
                state = RumorState()
            state.set(
                Rumor(
                    faction_id=rumor.faction_id,
                    about_player_id=rumor.about_player_id,
                    trust_anchor=rumor.trust_anchor,
                    expires_above=rumor.expires_above,
                    expires_below=rumor.expires_below,
                    text=rumor.text,
                    revision=rumor.revision,
                    includes_other_player=rumor.includes_other_player,
                    other_player_id=rumor.other_player_id,
                    created_at_iso=rumor.created_at_iso,
                )
            )
            save_rumor_state_to_mind(module.runtime.mind, state)

    def _ensure_starter_rumor(
        self,
        *,
        npc_id: str,
        faction_id: str,
        player_id: str,
        seed: Optional[int] = None,
    ) -> None:
        module = self.registry.resolve_module(npc_id)
        state = load_rumor_state_from_mind(module.runtime.mind)
        rr = random.Random(int(seed) if seed is not None else 0)
        known = self._known_players(faction_id)
        if player_id not in known:
            known.append(player_id)
        rumor = ensure_rumor_for_player(
            faction_id,
            player_id,
            known_players=known,
            state=state,
            rng=rr,
        )
        save_rumor_state_to_mind(module.runtime.mind, state)
        self._sync_rumor_across_faction(faction_id=faction_id, rumor=rumor)

    def _normalize_event(
        self,
        event_type: str | CityEvent | dict[str, Any],
        payload: Optional[dict[str, Any]],
    ) -> tuple[str, dict[str, Any]]:
        if isinstance(event_type, CityEvent):
            return str(event_type.event_type), {
                "player_id": event_type.player_id,
                "npc_id": event_type.npc_id,
                "faction_id": event_type.faction_id,
                **dict(event_type.payload or {}),
            }
        if isinstance(event_type, dict):
            raw = dict(event_type)
            et = str(raw.pop("event_type", raw.pop("type", "")))
            return et, raw
        return str(event_type or ""), dict(payload or {})

    def handle_event(self, event_type: str | CityEvent | dict[str, Any], payload: Optional[dict[str, Any]] = None) -> Dict[str, Any]:
        et_raw, data = self._normalize_event(event_type, payload)
        et = str(et_raw or "").strip().upper()
        player_id = str(data.get("player_id", "")).strip()
        npc_id = str(data.get("npc_id", "")).strip().lower()
        faction_id = str(data.get("faction_id", "")).strip().lower()

        if player_id:
            player_ctx = self._player_context.setdefault(player_id, {})
            player_ctx["last_event"] = {"event_type": et, **dict(data)}

        if et in {"PLAYER_ARRIVAL_ARTIFACT", "ARRIVAL_ARTIFACT_CREATED", "PLAYER_ARRIVAL"}:
            if player_id:
                self._player_context.setdefault(player_id, {})["arrival_artifact"] = dict(data.get("micro_territory") or data)
            if npc_id and player_id:
                fid = faction_id or self._faction_for_npc(npc_id)
                self._remember_player_in_faction(fid, player_id)
                self._ensure_starter_rumor(
                    npc_id=npc_id,
                    faction_id=fid,
                    player_id=player_id,
                    seed=(data.get("seed") if "seed" in data else None),
                )
            return {"ok": True, "event": et}

        if et == "TRUST_CHANGED":
            if not npc_id or not player_id:
                return {"ok": True, "event": et}
            mod = self.registry.resolve_module(npc_id)
            fid = faction_id or self._faction_for_npc(npc_id)
            self._remember_player_in_faction(fid, player_id)
            rel_key = relationship_key(npc_id, player_id)
            p = mod.runtime.mind.players.get(rel_key)
            old_trust = float(data.get("old_trust", getattr(p, "trust", 0.0) if p is not None else 0.0))
            new_trust = float(data.get("new_trust", old_trust + float(data.get("delta", 0.0))))
            self.registry.apply_trust_delta(npc_id=npc_id, player_id=player_id, delta=(new_trust - old_trust))

            state = load_rumor_state_from_mind(mod.runtime.mind)
            rumor = maybe_update_rumor(
                fid,
                player_id,
                old_trust,
                new_trust,
                known_players=self._known_players(fid),
                rng=random.Random(int(data.get("seed", 0))),
                state=state,
            )
            save_rumor_state_to_mind(mod.runtime.mind, state)
            if rumor is not None:
                self._sync_rumor_across_faction(faction_id=fid, rumor=rumor)
            return {"ok": True, "event": et, "trust": new_trust}

        if et == "FACTION_REPUTATION_DELTA":
            if faction_id and player_id:
                self._remember_player_in_faction(faction_id, player_id)
            return {"ok": True, "event": et}

        if et == "RUMOR_SHARED":
            if not faction_id or not player_id:
                return {"ok": True, "event": et}
            from_npc_id = npc_id or str(data.get("from_npc_id", "")).strip().lower()
            to_npc_id = str(data.get("to_npc_id", "")).strip().lower()
            self.share_faction_rumor(
                faction_id=faction_id,
                player_id=player_id,
                from_npc_id=from_npc_id,
                to_npc_id=to_npc_id,
                seed=int(data.get("seed", 1)),
                known_players=list(data.get("known_players", []) or []),
            )
            return {"ok": True, "event": et}

        return {"ok": True, "event": et}

    def talk_to_npc(
        self,
        *,
        player_id: str,
        npc_id: str,
        text: str,
        session_id: Optional[str] = None,
        seed: Optional[int] = None,
        role_id: Optional[str] = None,
        city_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        fid = self._faction_for_npc(npc_id)
        self._remember_player_in_faction(fid, player_id)
        self._ensure_starter_rumor(npc_id=npc_id, faction_id=fid, player_id=player_id, seed=seed)

        res = self.registry.talk(
            player_id=player_id,
            npc_id=npc_id,
            text=text,
            session_id=session_id,
            seed=seed,
            role_id=role_id,
        )
        debug = dict(res.debug or {})
        debug["city"] = {
            "npc_id": str(npc_id).strip().lower(),
            "player_id": player_id,
            "context": dict(city_context or {}),
            "arrival_artifact": dict(self._player_context.get(player_id, {}).get("arrival_artifact", {})),
        }
        return {
            "lines": list(res.lines or []),
            "session_id": str(res.session_id),
            "debug": debug,
        }

    def share_faction_rumor(
        self,
        *,
        faction_id: str,
        player_id: str,
        from_npc_id: str,
        to_npc_id: str,
        seed: int = 1,
        known_players: Optional[Iterable[str]] = None,
    ) -> Dict[str, Any]:
        fid = str(faction_id or "neutral").strip().lower() or "neutral"
        if player_id:
            self._remember_player_in_faction(fid, player_id)
        for pid in known_players or []:
            self._remember_player_in_faction(fid, str(pid))

        source_npc = str(from_npc_id or to_npc_id or "").strip().lower()
        if not source_npc:
            return {"ok": True, "faction_id": fid, "player_id": player_id}

        source_mod = self.registry.resolve_module(source_npc)
        state = load_rumor_state_from_mind(source_mod.runtime.mind)
        rumor = get_active_rumor(fid, player_id, state=state)
        rr = random.Random(int(seed))
        if rumor is None:
            rumor = ensure_rumor_for_player(
                fid,
                player_id,
                known_players=self._known_players(fid),
                state=state,
                rng=rr,
            )
        else:
            rumor = twist_rumor_on_share(
                fid,
                player_id,
                known_players=self._known_players(fid),
                rng=rr,
                state=state,
            )
        save_rumor_state_to_mind(source_mod.runtime.mind, state)
        if rumor is not None:
            self._sync_rumor_across_faction(faction_id=fid, rumor=rumor)
        return {"ok": True, "faction_id": fid, "player_id": player_id}

    def get_player_context(self, player_id: str) -> Dict[str, Any]:
        return dict(self._player_context.get(player_id, {}))

    def get_rumor_snapshot(self, *, npc_id: str, faction_id: str, player_id: str) -> Dict[str, Any]:
        module = self.registry.resolve_module(npc_id)
        state = load_rumor_state_from_mind(module.runtime.mind)
        rumor = get_active_rumor(faction_id, player_id, state=state)
        if rumor is None:
            return {}
        return {
            "faction_id": rumor.faction_id,
            "about_player_id": rumor.about_player_id,
            "text": rumor.text,
            "revision": rumor.revision,
            "includes_other_player": rumor.includes_other_player,
            "other_player_id": rumor.other_player_id,
        }
