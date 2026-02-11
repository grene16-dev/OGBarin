import json
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter
from pydantic import BaseModel, Field

from backend.app.db.database import get_connection

router = APIRouter()


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class ChatRequest(BaseModel):
    entity_id: str = Field(default="player_1")
    message: str


class ChatResponse(BaseModel):
    npc_id: str
    entity_id: str
    trust: int
    reply: str


def get_tavern_keeper(conn):
    row = conn.execute("SELECT npc_id, name, role, personality_json FROM npcs WHERE role=?",
                       ("tavern_keeper",)).fetchone()
    if not row:
        raise RuntimeError("Tavern Keeper not seeded.")
    return row


def ensure_entity(conn, entity_id: str):
    row = conn.execute("SELECT entity_id FROM entities WHERE entity_id=?", (entity_id,)).fetchone()
    if row:
        return
    conn.execute(
        "INSERT INTO entities (entity_id, display_name, entity_type, created_at) VALUES (?, ?, ?, ?)",
        (entity_id, entity_id, "player", utc_now_iso()),
    )


def ensure_relationship(conn, npc_id: str, entity_id: str):
    row = conn.execute(
        "SELECT trust FROM relationships WHERE npc_id=? AND entity_id=?",
        (npc_id, entity_id),
    ).fetchone()
    if row:
        return row["trust"]

    conn.execute(
        """INSERT INTO relationships
           (npc_id, entity_id, trust, familiarity, affinity, flags_json, last_interaction, created_at, updated_at)
           VALUES (?, ?, 0, 0.0, 0.0, '[]', NULL, ?, ?)""",
        (npc_id, entity_id, utc_now_iso(), utc_now_iso()),
    )
    return 0


def update_trust_v0(message: str, current_trust: int) -> int:
    # v0 rules: simple keyword heuristics (we'll replace later)
    msg = message.lower()
    delta = 0
    if any(w in msg for w in ["please", "thanks", "thank you", "appreciate"]):
        delta += 2
    if any(w in msg for w in ["stupid", "idiot", "shut up", "hate you"]):
        delta -= 5
    if any(w in msg for w in ["give me", "now", "or else"]):
        delta -= 2

    new_trust = max(-100, min(100, current_trust + delta))
    return new_trust


def store_memory(conn, npc_id: str, entity_id: str, content: str, memory_type: str = "working", importance: float = 0.5):
    conn.execute(
        """INSERT INTO memories
           (memory_id, npc_id, entity_id, memory_type, content, importance, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (str(uuid.uuid4()), npc_id, entity_id, memory_type, content, importance, utc_now_iso()),
    )


def generate_reply_stub(personality: dict, trust: int, user_message: str) -> str:
    # Temporary reply generator (no LLM yet)
    # Tone shifts with trust + aloofness/suspicion
    aloof = personality.get("aloofness", 0.5)
    suspicious = personality.get("suspicion", 0.5)

    if trust < -20:
        return "...I don't serve trouble. Say what you need, or move along."
    if trust > 20:
        return "Hah. You're alright. What'll it be-ale, rumors, or both?"

    if aloof > 0.6 and suspicious > 0.5:
        return "Depends who's asking. Keep your voice down-what do you want?"
    return "Evenin'. What can I do for you?"


@router.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    conn = get_connection()
    try:
        npc = get_tavern_keeper(conn)
        npc_id = npc["npc_id"]
        personality = json.loads(npc["personality_json"])

        ensure_entity(conn, req.entity_id)
        trust = ensure_relationship(conn, npc_id, req.entity_id)

        # Store user message as working memory
        store_memory(conn, npc_id, req.entity_id, f"USER: {req.message}", memory_type="working", importance=0.5)

        # Update trust
        new_trust = update_trust_v0(req.message, trust)
        conn.execute(
            """UPDATE relationships
               SET trust=?, last_interaction=?, updated_at=?
               WHERE npc_id=? AND entity_id=?""",
            (new_trust, utc_now_iso(), utc_now_iso(), npc_id, req.entity_id),
        )

        # Generate NPC reply (stub for now)
        reply = generate_reply_stub(personality, new_trust, req.message)

        # Store NPC reply as memory too
        store_memory(conn, npc_id, req.entity_id, f"NPC: {reply}", memory_type="working", importance=0.5)

        conn.commit()
        return ChatResponse(npc_id=npc_id, entity_id=req.entity_id, trust=new_trust, reply=reply)
    finally:
        conn.close()

