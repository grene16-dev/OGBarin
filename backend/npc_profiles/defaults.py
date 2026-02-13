from __future__ import annotations

from typing import Dict

from .schema import NPCProfile


def default_profiles() -> Dict[str, NPCProfile]:
    return {
        "barin": NPCProfile(
            npc_id="barin",
            display_name="Barkeep",
            default_role_id="barkeep",
            faction_id="house",
            inventory=["mug", "ledger"],
        ).normalized(),
        "sable": NPCProfile(
            npc_id="sable",
            display_name="Librarian",
            default_role_id="librarian",
            faction_id="archive",
            inventory=["index cards", "sealed book"],
        ).normalized(),
    }

