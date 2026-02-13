from __future__ import annotations

from typing import Dict

from .schema import NPCProfile


def default_profiles() -> Dict[str, NPCProfile]:
    return {
        "ogbarin": NPCProfile(
            npc_id="ogbarin",
            display_name="Barkeep",
            default_role_id="barkeep",
            faction_id="house",
            inventory=["ledger", "bar towel"],
            job_title="Barkeep",
            traits={"base_mind_id": "barin", "inventory_id": "bar"},
        ).normalized(),
        "ogvendor": NPCProfile(
            npc_id="ogvendor",
            display_name="Vendor",
            default_role_id="vendor",
            faction_id="market",
            inventory=["scales", "sealed crate"],
            job_title="Quartermaster",
            traits={"base_mind_id": "vendor", "inventory_id": "stall"},
        ).normalized(),
        "oglibrarian": NPCProfile(
            npc_id="oglibrarian",
            display_name="Librarian",
            default_role_id="librarian",
            faction_id="archive",
            inventory=["catalog", "ink pen"],
            job_title="Archivist",
            traits={"base_mind_id": "librarian", "inventory_id": "shelves"},
        ).normalized(),
    }


def default_profile_for(npc_id: str) -> NPCProfile:
    key = str(npc_id or "ogbarin").strip().lower() or "ogbarin"
    defaults = default_profiles()
    if key in defaults:
        return defaults[key]
    return NPCProfile(
        npc_id=key,
        display_name=key,
        default_role_id="barkeep",
        faction_id="neutral",
        inventory=[],
        job_title="",
        traits={"base_mind_id": key, "inventory_id": "none"},
    ).normalized()
