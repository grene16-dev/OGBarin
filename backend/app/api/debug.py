from fastapi import APIRouter
from backend.app.db.database import get_connection

router = APIRouter()

@router.get("/debug/db")
def debug_db():
    conn = get_connection()
    try:
        cur = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;"
        )
        tables = [row["name"] for row in cur.fetchall()]
        return {"ok": True, "tables": tables}
    finally:
        conn.close()
