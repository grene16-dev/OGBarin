from fastapi import APIRouter, Query
from backend.app.db.database import get_connection

router = APIRouter()

@router.get("/debug/memories/{entity_id}")
def get_memories(
    entity_id: str,
    limit: int = Query(default=20, ge=1, le=200),
    memory_type: str | None = Query(default=None, description="Filter: short|working|long"),
):
    conn = get_connection()
    try:
        params = [entity_id]
        sql = """
            SELECT memory_id, npc_id, entity_id, memory_type, content, importance, created_at
            FROM memories
            WHERE entity_id = ?
        """

        if memory_type:
            sql += " AND memory_type = ?"
            params.append(memory_type)

        sql += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)

        rows = conn.execute(sql, params).fetchall()
        memories = [dict(r) for r in rows]
        return {"entity_id": entity_id, "count": len(memories), "memories": memories}
    finally:
        conn.close()
