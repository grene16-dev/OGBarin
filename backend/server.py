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
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from backend.barin.engine import (
    EngineRuntime,
    create_runtime,
    orchestrate_turn,
    reset_runtime,
)
from backend.barin.roles import BarkeepRole, ROLE_MAP

# Optional persistence
_PERSIST_ENABLED = os.getenv("BARIN_PERSIST", "0") == "1"
DEFAULT_NPC_BY_ROLE = {"barkeep": "ogbarin", "vendor": "ogvendor"}
logger = logging.getLogger(__name__)


app = FastAPI(title="OGBarin Server", version="0.1.0")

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


# -------------------------
# Routes
# -------------------------
@app.on_event("startup")
def _startup() -> None:
    global RUNTIME
    RUNTIME = create_runtime(role_plugin=BarkeepRole(), persist_enabled=_PERSIST_ENABLED)


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    html = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>OGBarin</title>
  <style>
    :root {
      --bg: #101218;
      --panel: #171a22;
      --muted: #8f97ab;
      --text: #e9edf7;
      --accent: #77b0ff;
      --line: #2a3142;
      --user: #1e2431;
      --barin: #1d2736;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: "Segoe UI", Tahoma, sans-serif;
      background: radial-gradient(1200px 700px at 10% 0%, #1a2130 0%, var(--bg) 60%);
      color: var(--text);
    }
    .wrap {
      max-width: 920px;
      margin: 24px auto;
      padding: 0 16px;
    }
    h1 {
      margin: 0 0 12px;
      font-size: 24px;
      letter-spacing: 0.4px;
    }
    .controls, .composer {
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 10px;
      padding: 12px;
      display: grid;
      gap: 10px;
    }
    .controls {
      grid-template-columns: 1fr 1fr auto auto;
      align-items: end;
      margin-bottom: 12px;
    }
    .field label {
      display: block;
      font-size: 12px;
      color: var(--muted);
      margin-bottom: 4px;
    }
    input, textarea, button {
      width: 100%;
      border-radius: 8px;
      border: 1px solid var(--line);
      background: #111521;
      color: var(--text);
      padding: 10px;
      font-size: 14px;
    }
    button {
      width: auto;
      cursor: pointer;
      background: #1b2332;
    }
    button.primary {
      background: #233a5e;
      border-color: #32568d;
    }
    .transcript {
      height: 56vh;
      overflow: auto;
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 10px;
      padding: 12px;
      margin-bottom: 12px;
    }
    .msg {
      padding: 8px 10px;
      border-radius: 8px;
      margin: 6px 0;
      white-space: pre-wrap;
      line-height: 1.35;
      border: 1px solid var(--line);
    }
    .msg.user { background: var(--user); }
    .msg.barin { background: var(--barin); }
    .hint {
      color: var(--muted);
      font-size: 12px;
      margin-top: 6px;
    }
    .composer textarea {
      min-height: 76px;
      resize: vertical;
    }
  </style>
</head>
<body>
  <div class="wrap">
    <h1>OGBarin Chat</h1>

    <div class="controls">
      <div class="field">
        <label for="playerId">player_id</label>
        <input id="playerId" value="john" />
      </div>
      <div class="field">
        <label for="seed">seed (optional)</label>
        <input id="seed" placeholder="blank = random session RNG" />
      </div>
      <button id="resetBtn" type="button">Reset</button>
      <button id="clearBtn" type="button">Clear Transcript</button>
    </div>

    <div id="transcript" class="transcript"></div>

    <div class="composer">
      <textarea id="text" placeholder="Type a message for Barin..."></textarea>
      <div>
        <button id="sendBtn" type="button" class="primary">Send</button>
      </div>
      <div class="hint">Enter to send. Shift+Enter for newline.</div>
    </div>
  </div>

  <script>
    const transcript = document.getElementById("transcript");
    const textEl = document.getElementById("text");
    const playerEl = document.getElementById("playerId");
    const seedEl = document.getElementById("seed");
    const sendBtn = document.getElementById("sendBtn");
    const resetBtn = document.getElementById("resetBtn");
    const clearBtn = document.getElementById("clearBtn");

    let sessionId = null;

    function append(role, text) {
      const el = document.createElement("div");
      el.className = "msg " + role;
      el.textContent = text;
      transcript.appendChild(el);
      transcript.scrollTop = transcript.scrollHeight;
    }

    function parseSeed() {
      const raw = (seedEl.value || "").trim();
      if (!raw) return null;
      const n = Number.parseInt(raw, 10);
      return Number.isFinite(n) ? n : null;
    }

    async function sendTurn() {
      const text = (textEl.value || "").trim();
      const playerId = (playerEl.value || "").trim() || "john";
      const seed = parseSeed();
      if (!text) return;

      append("user", "You: " + text);
      textEl.value = "";

      const payload = {
        player_id: playerId,
        text: text,
        seed: seed,
      };
      if (sessionId) payload.session_id = sessionId;

      try {
        const res = await fetch("/turn", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const data = await res.json();
        if (!res.ok) {
          append("barin", "Error: " + (data.detail || JSON.stringify(data)));
          return;
        }

        sessionId = data.session_id || sessionId;
        const lines = Array.isArray(data.lines)
          ? data.lines
          : (Array.isArray(data.result?.lines) ? data.result.lines : []);
        if (lines.length === 0) {
          append("barin", "Barin: (no lines)");
        } else {
          for (const line of lines) {
            append("barin", line);
          }
        }
      } catch (err) {
        append("barin", "Network error: " + String(err));
      }
    }

    async function resetSession() {
      const playerId = (playerEl.value || "").trim() || "john";
      try {
        const res = await fetch("/reset", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ player_id: playerId }),
        });
        const data = await res.json();
        if (!res.ok) {
          append("barin", "Reset error: " + (data.detail || JSON.stringify(data)));
          return;
        }
        sessionId = null;
        append("barin", "System: reset complete.");
      } catch (err) {
        append("barin", "Reset network error: " + String(err));
      }
    }

    sendBtn.addEventListener("click", sendTurn);
    resetBtn.addEventListener("click", resetSession);
    clearBtn.addEventListener("click", () => { transcript.innerHTML = ""; });
    textEl.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        sendTurn();
      }
    });
  </script>
</body>
</html>"""
    return HTMLResponse(html)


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
        meta=meta or None,
        debug=debug,
    )


@app.post("/reset")
def reset() -> Dict[str, Any]:
    """
    DEV ONLY: resets in-memory state (and sessions).
    If BARIN_PERSIST=1, this will reload from disk (does not delete file).
    """
    reset_runtime(RUNTIME)
    return {"ok": True, "persist_enabled": _PERSIST_ENABLED}
