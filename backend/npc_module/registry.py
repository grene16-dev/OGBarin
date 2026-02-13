from __future__ import annotations

from dataclasses import asdict

from .contracts import NpcConfig, TurnReq, TurnRes
from .module import NpcModule


class NpcRegistry:
    def __init__(self, *, persist_enabled: bool = True):
        self.persist_enabled = bool(persist_enabled)
        self._modules: dict[str, NpcModule] = {}

    def get_module(
        self,
        npc_id: str,
        *,
        default_role_id: str = "barkeep",
        faction_id: str | None = None,
        speaker_label_override: str | None = None,
        state_path: str | None = None,
    ) -> NpcModule:
        key = str(npc_id or "").strip().lower() or "barin"
        mod = self._modules.get(key)
        if mod is not None:
            if default_role_id:
                mod.set_role(default_role_id)
            if speaker_label_override is not None:
                mod.set_profile({"speaker_label_override": speaker_label_override})
            if faction_id is not None:
                mod.set_profile({"faction_id": faction_id})
            return mod
        config = NpcConfig(
            npc_id=key,
            default_role_id=str(default_role_id or "barkeep").strip().lower() or "barkeep",
            faction_id=(str(faction_id).strip().lower() if faction_id else None),
            persist_enabled=self.persist_enabled,
            state_path=state_path,
            speaker_label_override=speaker_label_override,
        )
        mod = NpcModule(config)
        self._modules[key] = mod
        return mod

    def turn(
        self,
        npc_id: str,
        req: TurnReq,
        *,
        default_role_id: str = "barkeep",
        faction_id: str | None = None,
        speaker_label_override: str | None = None,
    ) -> TurnRes:
        mod = self.get_module(
            npc_id,
            default_role_id=default_role_id,
            faction_id=faction_id,
            speaker_label_override=speaker_label_override,
        )
        return mod.turn(req)

    def set_profile(self, npc_id: str, update: dict) -> NpcModule:
        mod = self.get_module(npc_id)
        mod.set_profile(update)
        return mod

    def export_state(self) -> dict[str, dict]:
        return {npc_id: mod.export_state() for npc_id, mod in self._modules.items()}

    def import_state(self, state: dict[str, dict]) -> None:
        if not isinstance(state, dict):
            return
        for npc_id, payload in state.items():
            mod = self.get_module(str(npc_id))
            mod.import_state(payload if isinstance(payload, dict) else {})

    def modules(self) -> dict[str, NpcModule]:
        return dict(self._modules)
