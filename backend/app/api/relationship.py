from fastapi import APIRouter
from backend.app.db.database import get_connection

router = APIRouter()

@router.get("/debug/relationship/{entity_id}")
def get_relationship(entity_id: str):
    conn = get_connection()
    try:
        # We only have one main NPC for now: tavern_keeper
        npc = conn.execute(
            "SELECT npc_id, name, role FROM npcs WHERE role=?",
            ("tavern_keeper",),
        ).fetchone()

        if not npc:
            return {"ok": False, "error": "Tavern Keeper not found. Seed first."}

        rel = conn.execute(
            """SELECT npc_id, entity_id, trust, familiarity, affinity, flags_json,
                      last_interaction, created_at, updated_at
               FROM relationships
               WHERE npc_id=? AND entity_id=?""",
            (npc["npc_id"], entity_id),
        ).fetchone()

        if not rel:
            return {
                "ok": False,
                "npc_id": npc["npc_id"],
                "npc_name": npc["name"],
                "entity_id": entity_id,
                "error": "No relationship row yet. Call /chat once for this entity_id.",
            }

        return {
            "ok": True,
            "npc_id": rel["npc_id"],
            "npc_name": npc["name"],
            "entity_id": rel["entity_id"],
            "trust": rel["trust"],
            "familiarity": rel["familiarity"],
            "affinity": rel["affinity"],
            "flags_json": rel["flags_json"],
            "last_interaction": rel["last_interaction"],
            "created_at": rel["created_at"],
            "updated_at": rel["updated_at"],
        }
    finally:
        conn.close()
