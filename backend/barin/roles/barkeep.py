from __future__ import annotations

from typing import Any

from backend.barin.role_contract import RolePlugin


class BarkeepRole(RolePlugin):
    role_id = "barkeep"
    allowed_intents = [
        "silence",
        "demand",
        "apology",
        "confession",
        "trade",
        "threat",
        "question",
        "reflect",
        "smalltalk",
    ]
    tone_profile: dict[str, Any] = {
        "speaker_label": "Barkeep",
        "demeanor": "guarded_warm",
        "pace": "measured",
        "bluntness": 0.7,
    }
    domain_rules: dict[str, Any] = {
        "location": "tavern",
        "serves_drinks": True,
        "tolerates_threats": False,
    }

    def response_postprocess(self, response: Any) -> Any:
        label = str(self.tone_profile.get("speaker_label", "Barkeep"))
        lines = list(getattr(response, "lines", []) or [])
        rewritten: list[str] = []
        for line in lines:
            if isinstance(line, str) and line.startswith("Barin:"):
                rewritten.append(line.replace("Barin:", f"{label}:", 1))
            else:
                rewritten.append(line)
        response.lines = rewritten
        if isinstance(getattr(response, "debug", None), dict):
            response.debug["role_id"] = self.role_id
        return response

