"""
Server smoke: replay canonical arcs through FastAPI /turn endpoint and compare
against local engine output (run_arc_harness style).

What it verifies:
- Server returns lines and flags without error
- Determinism works with (seed + session_id)
- Server behavior matches local engine for the same scripts (line-by-line)
  (Note: if server injects greeting or formatting differs, we normalize)

Run:
  1) Start server:
     uvicorn backend.server:app --reload --port 8010
  2) In another terminal:
     python -m backend.run_server_smoke

Optional:
  - Set SERVER_URL env var:
    set SERVER_URL=http://127.0.0.1:8010
"""

from __future__ import annotations

import json
import os
import sys
import urllib.request
from typing import Any, Dict, List, Tuple

from backend.barin.schema import BarinMind
from backend.barin.engine import TurnSession, process_turn, start_visit, barin_greeting, decay_tick


SERVER_URL = os.getenv("SERVER_URL", "http://127.0.0.1:8010").rstrip("/")


# -------------------------
# Canonical arcs (match run_arc_harness intent)
# -------------------------
ARCS: Dict[str, Dict[str, Any]] = {
    "patient_curiosity_gets_weighed": {
        "seed": 101,
        "player_id": "arc_patient",
        "lines": [
            "what is this place?",
            "why does this matter?",
            "i wonder what you want from me",
            "how do you decide who matters?",
            "exit",
        ],
    },
    "demanding_gets_scarred": {
        "seed": 202,
        "player_id": "arc_demand",
        "lines": [
            "tell me now",
            "tell me now",
            "please",
            "ok",
            "help",
            "exit",
        ],
    },
    "neutral_stays_distant": {
        "seed": 303,
        "player_id": "arc_neutral",
        "lines": [
            "hello",
            "yeah",
            "what",
            "ok",
            "exit",
        ],
    },
}


# -------------------------
# HTTP helpers
# -------------------------
def http_post_json(url: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw)
    except Exception as e:
        raise RuntimeError(f"HTTP POST failed: {url} payload={payload} err={e}") from e


def normalize_lines(lines: List[str]) -> List[str]:
    """
    Normalize small formatting differences:
    - Ensure each line starts with 'Barin:' if it was already there
    - Strip extra whitespace
    """
    out = []
    for ln in lines:
        if ln is None:
            continue
        s = str(ln).strip()
        if not s:
            continue
        # Some paths may already include 'Barin:'
        out.append(s)
    return out


# -------------------------
# Local engine runner (in-memory, deterministic)
# -------------------------
def run_local_arc(player_id: str, seed: int, script_lines: List[str]) -> List[str]:
    mind = BarinMind()
    p = start_visit(mind, player_id)

    session = TurnSession(is_first_turn=True, rng_seed=seed)
    # Ensure session rng exists for greeting/decay determinism
    if session.rng is None:
        import random

        session.rng = random.Random(seed)

    collected: List[str] = []

    # Greet once (match server behavior: server greets before first non-empty text)
    # Our scripts always start non-empty, so greet now.
    g = barin_greeting(mind, p, rng=session.rng)
    if g:
        collected.append(g if g.startswith("Barin:") else f"Barin: {g}")

    for text in script_lines:
        res = process_turn(mind, p, text, session=session)
        collected.extend(res.lines)
        if res.exit_requested:
            break

    decay_tick(mind, p, rng=session.rng)
    return normalize_lines(collected)


# -------------------------
# Server runner
# -------------------------
def run_server_arc(player_id: str, seed: int, script_lines: List[str], arc_name: str) -> List[str]:
    # Reset server to in-memory fresh (if endpoint available)
    try:
        http_post_json(f"{SERVER_URL}/reset", {})
    except Exception:
        # reset endpoint might be disabled; proceed anyway
        pass

    session_id = f"{arc_name}_sid"
    collected: List[str] = []

    for text in script_lines:
        payload = {
            "player_id": player_id,
            "text": text,
            "seed": seed,
            "session_id": session_id,
            "include_debug": False,
        }
        resp = http_post_json(f"{SERVER_URL}/turn", payload)
        lines = resp.get("lines", [])
        collected.extend(lines)

        if resp.get("exit_requested"):
            break

    return normalize_lines(collected)


# -------------------------
# Compare
# -------------------------
def compare(local_lines: List[str], server_lines: List[str]) -> Tuple[bool, str]:
    if local_lines == server_lines:
        return True, "MATCH"

    # Provide a small diff hint
    max_show = 20
    msg = ["MISMATCH", f"local_lines={len(local_lines)} server_lines={len(server_lines)}", "First differences:"]
    for i in range(min(len(local_lines), len(server_lines), max_show)):
        if local_lines[i] != server_lines[i]:
            msg.append(f"  idx={i}")
            msg.append(f"    local : {local_lines[i]}")
            msg.append(f"    server: {server_lines[i]}")
            break
    else:
        if len(local_lines) != len(server_lines):
            msg.append("  (No differing prefix; lengths differ.)")
    return False, "\n".join(msg)


def main() -> int:
    # quick health check
    try:
        health = http_post_json(f"{SERVER_URL}/reset", {})
        print(f"[server] reset ok: {health}")
    except Exception:
        # Not fatal, but warn
        print("[warn] Could not call /reset. Ensure server is running and reset endpoint exists.")
        print(f"       SERVER_URL={SERVER_URL}")

    any_fail = False

    for arc_name, arc in ARCS.items():
        seed = int(arc["seed"])
        player_id = str(arc["player_id"])
        script = list(arc["lines"])

        print(f"\n=== ARC: {arc_name} (seed={seed}, player_id={player_id}) ===")

        local_out = run_local_arc(player_id, seed, script)
        server_out = run_server_arc(player_id, seed, script, arc_name)

        ok, detail = compare(local_out, server_out)
        if ok:
            print("[OK] server output matches local engine output")
        else:
            print("[FAIL] server output mismatch")
            print(detail)
            any_fail = True

    return 1 if any_fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
