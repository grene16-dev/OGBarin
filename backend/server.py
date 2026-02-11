"""
OGBarin FastAPI server wrapper (thin integration layer)

Default behavior:
- In-memory BarinMind (NO state file mutation)
- Session-scoped TurnSession via session_id (recommended for prompt cadence + determinism)
- Uses BarkeepRole via role plugin contract for response skinning.

Optional persistence:
- Set BARIN_PERSIST=1 to load/save JSON state through engine runtime orchestration.

Run:
  pip install fastapi uvicorn
  uvicorn backend.server:app --reload --port 8010

Example curl:
  curl -X POST http://127.0.0.1:8010/turn ^
    -H "Content-Type: application/json" ^
    -d "{\"player_id\":\"john\",\"text\":\"why does this matter?\",\"seed\":123,\"session_id\":\"s1\"}"
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from backend.barin.engine import (
    EngineRuntime,
    create_runtime,
    orchestrate_turn,
    relationship_key,
    save_engine,
)
from backend.barin.roles import BarkeepRole, ROLE_MAP

# Optional persistence
_PERSIST_ENABLED = os.getenv("BARIN_PERSIST", "0") == "1"
DEFAULT_NPC_BY_ROLE = {"barkeep": "ogbarin", "vendor": "ogvendor"}
logger = logging.getLogger(__name__)


app = FastAPI(title="OGBarin Server", version="0.1.0")
WEB_INDEX = Path(__file__).resolve().parent / "web" / "index.html"

RUNTIME: EngineRuntime


# -------------------------
# Models
# -------------------------
class TurnRequest(BaseModel):
    npc_id: Optional[str] = None
    player_id: str = Field(..., min_length=1)
    text: str = Field(..., min_length=0)
    role_id: str = Field(default="barkeep", min_length=1)
    session_id: Optional[str] = None
    seed: Optional[int] = None
    # Debug switches (keep off by default)
    include_debug: bool = False


class TurnResponse(BaseModel):
    session_id: str
    npc_id: str
    player_id: str
    lines: list[str]
    exit_requested: bool
    hint_used: bool
    rumor_fired: bool
    irreversible_fired: bool
    need_prompt_next: bool
    brief_reply: bool
    meta: Optional[Dict[str, Any]] = None
    debug: Optional[Dict[str, Any]] = None


class ResetRequest(BaseModel):
    npc_id: str = Field(..., min_length=1)
    player_id: str = Field(..., min_length=1)


# -------------------------
# Routes
# -------------------------
@app.on_event("startup")
def _startup() -> None:
    global RUNTIME
    RUNTIME = create_runtime(role_plugin=BarkeepRole(), persist_enabled=_PERSIST_ENABLED)


@app.get("/")
def index() -> FileResponse:
    return FileResponse(WEB_INDEX)


@app.get("/health")
def health() -> Dict[str, Any]:
    return {
        "ok": True,
        "persist_enabled": _PERSIST_ENABLED,
        "sessions": len(RUNTIME.sessions),
        "players": len(getattr(RUNTIME.mind, "players", {}) or {}),
    }


@app.post("/turn", response_model=TurnResponse)
def turn(req: TurnRequest) -> TurnResponse:
    role_key = req.role_id.lower()
    role_cls = ROLE_MAP.get(role_key, BarkeepRole)
    meta: Dict[str, Any] = {}
    if role_key not in ROLE_MAP:
        logger.warning("Unknown role_id '%s'; falling back to barkeep", req.role_id)
        meta["role_fallback"] = {"requested": req.role_id, "used": "barkeep"}
    role_plugin = role_cls()
    resolved_npc_id = (req.npc_id or DEFAULT_NPC_BY_ROLE.get(role_key) or "ogbarin").strip()
    try:
        result = orchestrate_turn(
            RUNTIME,
            npc_id=resolved_npc_id,
            player_id=req.player_id,
            text=req.text,
            session_id=req.session_id,
            seed=req.seed,
            include_greeting=True,
            role_plugin=role_plugin,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    debug = result.debug if req.include_debug else None
    merged_meta: Dict[str, Any] = dict(result.meta or {})
    merged_meta.update(meta)

    return TurnResponse(
        session_id=result.session_id,
        npc_id=result.npc_id,
        player_id=req.player_id,
        lines=result.lines,
        exit_requested=result.exit_requested,
        hint_used=result.hint_used,
        rumor_fired=result.rumor_fired,
        irreversible_fired=result.irreversible_fired,
        need_prompt_next=result.need_prompt_next,
        brief_reply=result.brief_reply,
        meta=merged_meta or None,
        debug=debug,
    )


@app.post("/reset")
def reset(req: ResetRequest) -> Dict[str, Any]:
    """
    Relationship-only reset scoped to (npc_id, player_id).
    """
    rel_key = relationship_key(req.npc_id, req.player_id)
    removed_player = RUNTIME.mind.players.pop(rel_key, None) is not None

    removed_sessions = 0
    for sid, meta in list(RUNTIME.session_meta.items()):
        if meta.get("npc_id") == req.npc_id and meta.get("player_id") == req.player_id:
            RUNTIME.sessions.pop(sid, None)
            RUNTIME.session_meta.pop(sid, None)
            RUNTIME.session_started_visit.pop(sid, None)
            removed_sessions += 1

    if removed_player:
        RUNTIME.dirty = True
        RUNTIME.dirty_turns = max(1, int(RUNTIME.dirty_turns))
    if RUNTIME.persist_enabled and RUNTIME.dirty:
        save_engine(RUNTIME.mind)
        RUNTIME.dirty = False
        RUNTIME.dirty_turns = 0

    return {
        "ok": True,
        "scope": "relationship",
        "npc_id": req.npc_id,
        "player_id": req.player_id,
        "removed_relationship": removed_player,
        "removed_sessions": removed_sessions,
    }
