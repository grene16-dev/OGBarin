# City Integration Facade

`backend.city_integration` provides a host-facing wrapper for plugging Alpha NPC into City without editing engine internals.

- `CityNpcRegistry`: registers NPC definitions and resolves isolated NPC modules with per-NPC state paths.
- `CityAdapter`: maps City events to NPC updates and exposes `talk_to_npc(...)`.

Default per-NPC state path:
- `backend/data/npcs/{npc_id}/barin_state.json`

This layer keeps NPC minds isolated by `npc_id`; rumor sharing across NPCs is explicit and faction-scoped via adapter logic.
