from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .datamodel import RumorState, rumor_state_from_store, rumor_state_to_store


def load_rumor_state_from_mind(mind: Any) -> RumorState:
    raw = getattr(mind, "faction_rumors", {}) or {}
    if not isinstance(raw, dict):
        return RumorState()
    return rumor_state_from_store(raw)


def save_rumor_state_to_mind(mind: Any, state: RumorState) -> None:
    setattr(mind, "faction_rumors", rumor_state_to_store(state))


def load_rumor_state(path: Path) -> RumorState:
    try:
        if not path.exists():
            return RumorState()
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return RumorState()
        return rumor_state_from_store(raw.get("rumors_by_faction", raw))
    except Exception:
        # Rumor persistence should never block startup.
        return RumorState()


def save_rumor_state(path: Path, state: RumorState) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"rumors_by_faction": rumor_state_to_store(state)}
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
    except Exception:
        # Best-effort persistence: failures are non-fatal for gameplay loop.
        return
