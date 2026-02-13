from __future__ import annotations

from pathlib import Path
from typing import Optional

from backend.barin.engine import relationship_key, sanitize_identifier
from backend.barin.schema import PlayerModel
from backend.npc_module import NpcConfig, NpcModule, TurnReq, TurnRes

from .models import NPCDefinition


class NPCRegistry:
    """Registry facade for City to manage modular NPC instances."""

    def __init__(self, *, base_data_dir: Optional[Path | str] = None, persist_enabled: bool = True):
        self.persist_enabled = bool(persist_enabled)
        self.base_data_dir = Path(base_data_dir) if base_data_dir else Path(__file__).resolve().parents[1] / "data" / "npcs"
        self._defs: dict[str, NPCDefinition] = {}
        self._modules: dict[str, NpcModule] = {}

    def register(self, definition: NPCDefinition) -> NPCDefinition:
        npc_id = str(definition.npc_id or "").strip().lower()
        if not npc_id:
            raise ValueError("npc_id is required")
        normalized = NPCDefinition(
            npc_id=npc_id,
            display_name=str(definition.display_name or npc_id.title()).strip() or npc_id.title(),
            role_id=str(definition.role_id or "barkeep").strip().lower() or "barkeep",
            faction_id=str(definition.faction_id or "neutral").strip().lower() or "neutral",
            inventory_seed=str(definition.inventory_seed or "").strip().lower(),
            personality_tags=[str(x).strip() for x in list(definition.personality_tags or []) if str(x).strip()],
            inventory=[str(x).strip() for x in list(definition.inventory or []) if str(x).strip()],
            personality=dict(definition.personality or {}),
        )
        self._defs[npc_id] = normalized
        module = self._modules.get(npc_id)
        if module is not None:
            module.set_profile(
                {
                    "default_role_id": normalized.role_id,
                    "faction_id": normalized.faction_id,
                    "speaker_label_override": normalized.display_name,
                }
            )
        return normalized

    def definitions(self) -> dict[str, NPCDefinition]:
        return dict(self._defs)

    def get_definition(self, npc_id: str) -> Optional[NPCDefinition]:
        return self._defs.get(str(npc_id or "").strip().lower())

    def npc_ids_for_faction(self, faction_id: str) -> list[str]:
        fid = str(faction_id or "").strip().lower()
        if not fid:
            return []
        return [npc_id for npc_id, definition in self._defs.items() if definition.faction_id == fid]

    def state_path_for(self, npc_id: str) -> Path:
        key = sanitize_identifier(str(npc_id or "").strip().lower() or "barin")
        return self.base_data_dir / key / "barin_state.json"

    def resolve_module(self, npc_id: str) -> NpcModule:
        key = str(npc_id or "").strip().lower()
        if not key:
            raise ValueError("npc_id is required")
        mod = self._modules.get(key)
        if mod is not None:
            return mod
        definition = self._defs.get(key) or self.register(
            NPCDefinition(
                npc_id=key,
                display_name=key.title(),
                role_id="barkeep",
                faction_id="neutral",
                inventory_seed="",
                personality_tags=[],
                inventory=[],
                personality={},
            )
        )
        config = NpcConfig(
            npc_id=definition.npc_id,
            default_role_id=definition.role_id,
            faction_id=definition.faction_id,
            persist_enabled=self.persist_enabled,
            state_path=str(self.state_path_for(definition.npc_id)),
            speaker_label_override=definition.display_name,
        )
        mod = NpcModule(config)
        self._modules[key] = mod
        return mod

    def talk(
        self,
        *,
        player_id: str,
        npc_id: str,
        text: str,
        session_id: str | None = None,
        seed: int | None = None,
        role_id: str | None = None,
    ) -> TurnRes:
        mod = self.resolve_module(npc_id)
        return mod.turn(
            TurnReq(
                player_id=player_id,
                text=text,
                role_id=role_id,
                session_id=session_id,
                seed=seed,
                include_greeting=True,
            )
        )

    def apply_trust_delta(self, *, npc_id: str, player_id: str, delta: float) -> float:
        mod = self.resolve_module(npc_id)
        rel_key = relationship_key(npc_id, player_id)
        p = mod.runtime.mind.players.get(rel_key)
        if p is None:
            p = PlayerModel(player_id=player_id)
            p.flags["npc_id"] = npc_id
            mod.runtime.mind.players[rel_key] = p
        p.trust = max(-1.0, min(1.0, float(p.trust) + float(delta)))
        mod.runtime.dirty = True
        mod.runtime.dirty_turns = max(1, int(mod.runtime.dirty_turns))
        return float(p.trust)

    def export_all_state(self) -> dict[str, dict]:
        return {npc_id: mod.export_state() for npc_id, mod in self._modules.items()}


# Backward compatibility alias.
CityNpcRegistry = NPCRegistry
