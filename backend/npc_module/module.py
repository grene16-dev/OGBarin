from __future__ import annotations

from dataclasses import asdict
from typing import Any

from backend.barin.engine import EngineRuntime, create_runtime, orchestrate_turn
from backend.barin.roles import BarkeepRole, ROLE_MAP
from backend.barin.role_contract import RolePlugin
from backend.barin.state_store import _from_dict_barin, _serialize_mind

from .contracts import NpcConfig, TurnReq, TurnRes


class NpcModule:
    """Host-agnostic wrapper over existing engine orchestration."""

    def __init__(self, config: NpcConfig):
        self.config = NpcConfig(**asdict(config))
        self._role_plugins: dict[str, RolePlugin] = {}
        self.runtime: EngineRuntime = create_runtime(
            role_plugin=self._get_role_plugin(self.config.default_role_id),
            persist_enabled=bool(self.config.persist_enabled),
            state_path=self.config.state_path,
        )

    def _get_role_plugin(self, role_id: str) -> RolePlugin:
        rid = str(role_id or "").strip().lower() or "barkeep"
        cached = self._role_plugins.get(rid)
        if cached is not None:
            return cached
        role_cls = ROLE_MAP.get(rid, BarkeepRole)
        plugin = role_cls()
        self._role_plugins[rid] = plugin
        return plugin

    def turn(self, req: TurnReq) -> TurnRes:
        requested_role = str(req.role_id or "").strip().lower()
        effective_role = requested_role or str(self.config.default_role_id or "").strip().lower() or "barkeep"
        plugin = self._get_role_plugin(effective_role)
        speaker_label = self.config.speaker_label_override
        if not speaker_label:
            tone_profile = getattr(plugin, "tone_profile", {}) or {}
            speaker_label = str(tone_profile.get("speaker_label", "")).strip() or None
        result = orchestrate_turn(
            self.runtime,
            npc_id=str(self.config.npc_id),
            player_id=req.player_id,
            text=req.text,
            session_id=req.session_id,
            seed=req.seed,
            include_greeting=bool(req.include_greeting),
            role_plugin=plugin,
            profile_faction_id=self.config.faction_id,
            profile_speaker_label=speaker_label,
        )
        debug = dict(result.debug or {})
        debug.setdefault("role_id", effective_role)
        return TurnRes(
            lines=list(result.lines or []),
            session_id=str(result.session_id),
            debug=debug,
            exit_requested=bool(result.exit_requested),
            hint_used=bool(result.hint_used),
            rumor_fired=bool(result.rumor_fired),
            irreversible_fired=bool(result.irreversible_fired),
            need_prompt_next=bool(result.need_prompt_next),
            brief_reply=bool(result.brief_reply),
            meta=dict(result.meta or {}),
        )

    def set_role(self, role_id: str) -> None:
        rid = str(role_id or "").strip().lower() or "barkeep"
        self.config.default_role_id = rid
        self.runtime.role_plugin = self._get_role_plugin(rid)

    def set_profile(self, update: dict[str, Any]) -> None:
        if not isinstance(update, dict):
            return
        if "default_role_id" in update and update["default_role_id"] is not None:
            self.set_role(str(update["default_role_id"]))
        if "speaker_label_override" in update:
            label = update.get("speaker_label_override")
            self.config.speaker_label_override = str(label).strip() if label else None
        if "npc_id" in update and update["npc_id"]:
            self.config.npc_id = str(update["npc_id"]).strip().lower()
        if "faction_id" in update:
            faction_id = update.get("faction_id")
            self.config.faction_id = str(faction_id).strip().lower() if faction_id else None
        if "persist_enabled" in update and update["persist_enabled"] is not None:
            self.config.persist_enabled = bool(update["persist_enabled"])
        if "state_path" in update:
            self.config.state_path = str(update["state_path"]).strip() or None

    def export_state(self) -> dict[str, Any]:
        return _serialize_mind(self.runtime.mind)

    def import_state(self, state: dict[str, Any]) -> None:
        if not isinstance(state, dict):
            return
        self.runtime.mind = _from_dict_barin(state)
