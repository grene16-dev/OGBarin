from __future__ import annotations

# Backward-compatible re-export for older imports.
from backend.npc_profiles import NPCProfile, get_or_create_profile as get_npc_profile, list_npc_ids

__all__ = ["NPCProfile", "get_npc_profile", "list_npc_ids"]
