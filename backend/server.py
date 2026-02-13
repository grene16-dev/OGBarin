# Alpha NPC
# Copyright (c) 2026 John Monroe
# All rights reserved.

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
import subprocess
import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from backend.barin.engine import (
    EngineRuntime,
    relationship_key,
)
from backend.barin import roles as _roles  # Ensure role pack registration side effects.
from backend.npc_profiles import NPCProfile, get_or_create_profile, get_profile, list_npc_summaries, upsert_profile
from backend.barin.roles import BarkeepRole, ROLE_MAP
from backend.barin.role_contract import RolePlugin
from backend.npc_module import NpcRegistry, TurnReq
from backend.runtime_paths import runtime_path

# Optional persistence
_PERSIST_ENABLED = os.getenv("BARIN_PERSIST", "0") == "1"
DEFAULT_NPC_BY_ROLE = {"barkeep": "barin", "vendor": "barin", "librarian": "sable"}
logger = logging.getLogger(__name__)
REPO_ROOT = Path(__file__).resolve().parents[1]
SERVER_PORT = int(os.getenv("OGBARIN_PORT", "8010"))


app = FastAPI(title="OGBarin Server", version="0.1.0")
WEB_INDEX = runtime_path("backend", "web", "index.html")

RUNTIME: EngineRuntime
REGISTRY: NpcRegistry
CHAT_SESSIONS: Dict[tuple[str, str, str], str] = {}
_SHUTDOWN_HANDLER: Optional[Callable[[], None]] = None


def _git_out(*args: str) -> str:
    try:
        return subprocess.check_output(
            ["git", *args],
            cwd=REPO_ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except Exception:
        return ""


def _server_version() -> Dict[str, Any]:
    commit = _git_out("rev-parse", "--short", "HEAD") or "unknown"
    tags_raw = _git_out("tag", "--points-at", "HEAD")
    tags = [x for x in tags_raw.splitlines() if x.strip()]
    return {"commit": commit, "tags": tags}


def _role_ids_snapshot() -> list[str]:
    fallback = ["barkeep", "vendor"]
    try:
        role_ids: set[str] = {str(k).strip().lower() for k in dict(ROLE_MAP).keys() if str(k).strip()}
        try:
            from backend.barin.roles import ROLE_PACKS

            role_ids.update(str(k).strip().lower() for k in dict(ROLE_PACKS).keys() if str(k).strip())
        except Exception:
            pass
        if not role_ids:
            role_ids = set(fallback)
    except Exception:
        role_ids = set(fallback)

    ordered = sorted(role_ids)
    if "barkeep" in ordered:
        ordered.remove("barkeep")
        ordered.insert(0, "barkeep")
    return ordered or fallback


def _resolve_effective_role_id(requested_role_id: str, profile_default_role_id: str) -> tuple[str, str]:
    requested = str(requested_role_id or "").strip().lower()
    profile_default = str(profile_default_role_id or "").strip().lower()
    if requested:
        return requested, "request_override"
    if profile_default:
        return profile_default, "profile_default"
    return "barkeep", "fallback"


def _resolve_role_plugin_for_request(requested_role_id: str, profile_default_role_id: str, profile_display_name: str) -> tuple[str, str, RolePlugin, Optional[str]]:
    role_key, role_source = _resolve_effective_role_id(requested_role_id, profile_default_role_id)
    role_cls = ROLE_MAP.get(role_key, BarkeepRole)
    if role_key not in ROLE_MAP:
        role_key = "barkeep"
        role_source = "fallback"
        role_cls = BarkeepRole
    role_plugin = role_cls()
    speaker_label_override: Optional[str] = str(profile_display_name or "").strip() or None
    if str(requested_role_id or "").strip():
        tone_profile = getattr(role_plugin, "tone_profile", {}) or {}
        speaker_label_override = str(tone_profile.get("speaker_label", "")).strip() or None
    return role_key, role_source, role_plugin, speaker_label_override


# -------------------------
# Models
# -------------------------
class TurnRequest(BaseModel):
    npc_id: Optional[str] = None
    player_id: str = Field(..., min_length=1)
    text: str = Field(..., min_length=0)
    role_id: Optional[str] = None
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


class ChatRequest(BaseModel):
    player_id: str = Field(..., min_length=1)
    npc_id: Optional[str] = None
    role_id: Optional[str] = None
    text: str = Field(..., min_length=0)
    session_id: Optional[str] = None
    seed: Optional[int] = None


class ChatResponse(BaseModel):
    lines: list[str]
    debug: Dict[str, Any]


class ShutdownRequest(BaseModel):
    token: str = Field(..., min_length=1)


class NpcProfileUpdateRequest(BaseModel):
    npc_id: str = Field(..., min_length=1)
    role_id: Optional[str] = None
    default_role_id: Optional[str] = None
    faction_id: Optional[str] = None
    display_name: Optional[str] = None
    inventory: Optional[list[str]] = None


def register_shutdown_handler(handler: Optional[Callable[[], None]]) -> None:
    global _SHUTDOWN_HANDLER
    _SHUTDOWN_HANDLER = handler


# -------------------------
# Routes
# -------------------------
@app.on_event("startup")
def _startup() -> None:
    global RUNTIME, REGISTRY
    REGISTRY = NpcRegistry(persist_enabled=_PERSIST_ENABLED)
    RUNTIME = REGISTRY.get_module("barin", default_role_id="barkeep").runtime
    ver = _server_version()
    logger.info(
        "server_start utc=%s port=%s persist=%s commit=%s tags=%s",
        datetime.now(timezone.utc).isoformat(),
        SERVER_PORT,
        _PERSIST_ENABLED,
        ver["commit"],
        ",".join(ver["tags"]) if ver["tags"] else "-",
    )


@app.get("/")
def index() -> FileResponse:
    return FileResponse(WEB_INDEX)


@app.get("/health")
def health() -> Dict[str, Any]:
    ver = _server_version()
    sessions = 0
    players = 0
    for mod in REGISTRY.modules().values():
        sessions += len(mod.runtime.sessions)
        players += len(getattr(mod.runtime.mind, "players", {}) or {})
    return {
        "ok": True,
        "persist_enabled": _PERSIST_ENABLED,
        "sessions": sessions,
        "players": players,
        "commit": ver["commit"],
    }


@app.get("/api/version")
def version() -> Dict[str, Any]:
    return _server_version()


@app.get("/api/roles")
def roles() -> Dict[str, Any]:
    return {"roles": _role_ids_snapshot()}


@app.get("/api/npcs")
def npcs() -> Dict[str, Any]:
    return {"npcs": list_npc_summaries()}


@app.get("/api/npcs/{npc_id}")
def npc_profile_by_path(npc_id: str) -> Dict[str, Any]:
    npc_key = str(npc_id or "").strip().lower()
    if not npc_key:
        raise HTTPException(status_code=400, detail="npc_id required")
    profile = get_profile(npc_key)
    if profile is None:
        raise HTTPException(status_code=404, detail="npc not found")
    return {
        "npc_id": profile.npc_id,
        "display_name": profile.display_name,
        "default_role_id": profile.default_role_id,
        "faction_id": profile.faction_id,
        "inventory": list(profile.inventory or []),
    }


@app.get("/api/npc_profile")
def npc_profile(npc_id: str) -> Dict[str, Any]:
    profile = get_or_create_profile(npc_id)
    return {
        "npc_id": profile.npc_id,
        "display_name": profile.display_name,
        "role_id": profile.default_role_id,
        "default_role_id": profile.default_role_id,
        "faction_id": profile.faction_id,
        "inventory": list(profile.inventory or []),
        "job_title": profile.job_title,
        "traits": dict(profile.traits or {}),
        "created_at_iso": profile.created_at_iso,
        "updated_at_iso": profile.updated_at_iso,
    }


@app.post("/api/npc_profile")
def npc_profile_update(req: NpcProfileUpdateRequest) -> Dict[str, Any]:
    default_role_id = req.default_role_id
    if default_role_id is None:
        # Backward compatibility with old clients sending role_id.
        role_id = getattr(req, "role_id", None)
        default_role_id = role_id if isinstance(role_id, str) else None
    existing = get_or_create_profile(req.npc_id)
    profile = upsert_profile(
        NPCProfile(
            npc_id=str(req.npc_id or existing.npc_id),
            display_name=str(req.display_name or existing.display_name),
            default_role_id=str(default_role_id or existing.default_role_id),
            faction_id=str(req.faction_id or existing.faction_id),
            inventory=list(req.inventory if req.inventory is not None else existing.inventory),
            job_title=existing.job_title,
            traits=existing.traits,
            created_at_iso=existing.created_at_iso,
            updated_at_iso=existing.updated_at_iso,
        )
    )
    return {
        "ok": True,
        "profile": {
            "npc_id": profile.npc_id,
            "display_name": profile.display_name,
            "role_id": profile.default_role_id,
            "default_role_id": profile.default_role_id,
            "faction_id": profile.faction_id,
            "inventory": list(profile.inventory or []),
            "job_title": profile.job_title,
            "traits": dict(profile.traits or {}),
            "created_at_iso": profile.created_at_iso,
            "updated_at_iso": profile.updated_at_iso,
        },
    }


@app.post("/api/npcs")
def npc_profile_upsert(req: NpcProfileUpdateRequest) -> Dict[str, Any]:
    npc_key = str(req.npc_id or "").strip().lower()
    if not npc_key:
        raise HTTPException(status_code=400, detail="npc_id required")
    existing = get_or_create_profile(npc_key)
    profile = upsert_profile(
        NPCProfile(
            npc_id=npc_key,
            display_name=str(req.display_name or existing.display_name),
            default_role_id=str(req.default_role_id or existing.default_role_id),
            faction_id=str(req.faction_id or existing.faction_id),
            inventory=list(req.inventory if req.inventory is not None else existing.inventory),
            job_title=existing.job_title,
            traits=existing.traits,
            created_at_iso=existing.created_at_iso,
            updated_at_iso=existing.updated_at_iso,
        )
    )
    return {
        "npc_id": profile.npc_id,
        "display_name": profile.display_name,
        "default_role_id": profile.default_role_id,
        "faction_id": profile.faction_id,
        "inventory": list(profile.inventory or []),
    }


@app.post("/turn", response_model=TurnResponse)
def turn(req: TurnRequest) -> TurnResponse:
    started = time.perf_counter()
    resolved_npc_id = (req.npc_id or "").strip()
    if not resolved_npc_id:
        resolved_npc_id = "barin"
    profile = get_or_create_profile(resolved_npc_id)
    requested_role = str(req.role_id or "").strip().lower()
    role_key, role_source, role_plugin, speaker_label_override = _resolve_role_plugin_for_request(
        requested_role_id=requested_role,
        profile_default_role_id=str(profile.default_role_id),
        profile_display_name=str(profile.display_name),
    )
    meta: Dict[str, Any] = {}
    if role_source == "fallback":
        logger.warning("Unknown role_id '%s'; falling back to barkeep", requested_role or profile.default_role_id)
        meta["role_fallback"] = {"requested": requested_role or profile.default_role_id, "used": "barkeep"}
    try:
        result = REGISTRY.turn(
            resolved_npc_id,
            TurnReq(
                player_id=req.player_id,
                text=req.text,
                role_id=role_key,
                session_id=req.session_id,
                seed=req.seed,
                include_greeting=True,
            ),
            default_role_id=str(profile.default_role_id),
            speaker_label_override=speaker_label_override,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    elapsed_ms = int((time.perf_counter() - started) * 1000)
    debug = result.debug if req.include_debug else None
    merged_meta: Dict[str, Any] = dict(result.meta or {})
    merged_meta.update(meta)
    merged_meta["role_resolution"] = {"role_id": role_key, "source": role_source}
    logger.info(
        "turn player_id=%s role_id=%s lines=%s latency_ms=%s",
        req.player_id,
        role_key,
        len(result.lines or []),
        elapsed_ms,
    )

    return TurnResponse(
        session_id=result.session_id,
        npc_id=resolved_npc_id,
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


@app.post("/api/chat", response_model=ChatResponse)
def chat(req: ChatRequest) -> ChatResponse:
    started = time.perf_counter()
    npc_id = (req.npc_id or "").strip()
    requested_role = str(req.role_id or "").strip().lower()
    resolved_npc_id = npc_id or "barin"
    profile = get_or_create_profile(resolved_npc_id or "barin")
    resolved_npc_id = resolved_npc_id or profile.npc_id or "barin"
    role_key, role_source, role_plugin, speaker_label_override = _resolve_role_plugin_for_request(
        requested_role_id=requested_role,
        profile_default_role_id=str(profile.default_role_id),
        profile_display_name=str(profile.display_name),
    )
    if role_source == "fallback":
        logger.warning("Unknown role_id '%s'; falling back to barkeep", requested_role or profile.default_role_id)
    session_key = (resolved_npc_id, req.player_id, role_key)
    session_id = str(req.session_id).strip() if req.session_id else CHAT_SESSIONS.get(session_key)
    result = REGISTRY.turn(
        resolved_npc_id,
        TurnReq(
            player_id=req.player_id,
            text=req.text,
            role_id=role_key,
            session_id=session_id,
            seed=req.seed,
            include_greeting=True,
        ),
        default_role_id=str(profile.default_role_id),
        speaker_label_override=speaker_label_override,
    )
    elapsed_ms = int((time.perf_counter() - started) * 1000)
    if not req.session_id:
        CHAT_SESSIONS[session_key] = result.session_id
    debug = dict(result.debug or {})
    branch = "unknown"
    realizer_meta = debug.get("realizer_meta")
    if isinstance(realizer_meta, dict):
        branch = str(realizer_meta.get("branch_type") or realizer_meta.get("branch") or "unknown")
    intent = str(debug.get("last_intent") or "")
    logger.info(
        "chat player_id=%s role_id=%s intent=%s branch=%s session_id=%s latency_ms=%s lines=%s",
        req.player_id,
        role_key,
        intent or "-",
        branch,
        result.session_id,
        elapsed_ms,
        len(result.lines or []),
    )
    return ChatResponse(
        lines=list(result.lines or []),
        debug={
            "intent": intent,
            "branch": branch,
            "port": SERVER_PORT,
            "session_id": result.session_id,
            "role_id": role_key,
            "role_source": role_source,
        },
    )


@app.post("/api/shutdown")
def shutdown(req: ShutdownRequest, request: Request) -> Dict[str, Any]:
    client_host = request.client.host if request.client is not None else ""
    if client_host not in {"127.0.0.1", "::1", "localhost"}:
        raise HTTPException(status_code=403, detail="local requests only")
    expected = os.getenv("OGBARIN_SHUTDOWN_TOKEN", "").strip()
    if not expected:
        raise HTTPException(status_code=403, detail="shutdown disabled")
    if req.token != expected:
        raise HTTPException(status_code=403, detail="invalid token")
    if _SHUTDOWN_HANDLER is None:
        raise HTTPException(status_code=503, detail="shutdown handler unavailable")
    _SHUTDOWN_HANDLER()
    return {"ok": True, "status": "shutting_down", "client_host": client_host}


@app.post("/reset")
def reset(req: ResetRequest) -> Dict[str, Any]:
    """
    Relationship-only reset scoped to (npc_id, player_id).
    """
    profile = get_or_create_profile(req.npc_id)
    module = REGISTRY.get_module(req.npc_id, default_role_id=profile.default_role_id, speaker_label_override=profile.display_name)
    runtime = module.runtime
    rel_key = relationship_key(req.npc_id, req.player_id)
    removed_player = runtime.mind.players.pop(rel_key, None) is not None

    removed_sessions = 0
    for sid, meta in list(runtime.session_meta.items()):
        if meta.get("npc_id") == req.npc_id and meta.get("player_id") == req.player_id:
            runtime.sessions.pop(sid, None)
            runtime.session_meta.pop(sid, None)
            runtime.session_started_visit.pop(sid, None)
            removed_sessions += 1
    for key in list(CHAT_SESSIONS.keys()):
        if key[0] == req.npc_id and key[1] == req.player_id:
            CHAT_SESSIONS.pop(key, None)

    if removed_player:
        runtime.dirty = True
        runtime.dirty_turns = max(1, int(runtime.dirty_turns))
    if runtime.persist_enabled and runtime.dirty:
        # Let engine runtime persistence cadence own save timing during turns.
        runtime.dirty = False
        runtime.dirty_turns = 0

    return {
        "ok": True,
        "scope": "relationship",
        "npc_id": req.npc_id,
        "player_id": req.player_id,
        "removed_relationship": removed_player,
        "removed_sessions": removed_sessions,
    }
