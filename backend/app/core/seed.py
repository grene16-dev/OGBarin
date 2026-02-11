import json
import uuid
from datetime import datetime, timezone

from backend.app.db.database import get_connection


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def seed_tavern_keeper() -> dict:
    npc_id = str(uuid.uuid4())
    personality = {
        "aloofness": 0.75,
        "friendliness": 0.35,
        "suspicion": 0.55,
        "ambition": 0.70,
        "humor": 0.40,
    }

    conn = get_connection()
    try:
        # If an NPC with this role already exists, return it (idempotent seed)
        cur = conn.execute("SELECT npc_id, name, role FROM npcs WHERE role = ?", ("tavern_keeper",))
        row = cur.fetchone()
        if row:
            return {"seeded": False, "npc_id": row["npc_id"], "name": row["name"], "role": row["role"]}

        conn.execute(
            "INSERT INTO npcs (npc_id, name, role, personality_json, created_at) VALUES (?, ?, ?, ?, ?)",
            (npc_id, "Tavern Keeper", "tavern_keeper", json.dumps(personality), utc_now_iso()),
        )
        conn.commit()
        return {"seeded": True, "npc_id": npc_id, "name": "Tavern Keeper", "role": "tavern_keeper"}
    finally:
        conn.close()
