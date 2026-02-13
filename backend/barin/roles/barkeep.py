from __future__ import annotations

from typing import Any

from backend.barin.role_pack import RolePack
from backend.barin.role_contract import RolePlugin
from backend.barin.roles import register_role

BARKEEP_PACK = RolePack(
    role_id="barkeep",
    display_name="Barkeep",
    faction_id="house",
    self_role="guardian of this room",
    role_tags=["guardian", "observer", "barkeep", "keeper", "host"],
    identity_lines=[
        "I keep watch here. Call me a guardian of this room.",
        "I am the keeper of this house, more observer than performer.",
        "I hold the bar and read the people in it. That's my role.",
    ],
    misclassification_lines=[
        "I am not a merchant. That's not why I'm here.",
        "You're reading me wrong. I keep the room, not a market stall.",
        "No, not a trader. I watch, remember, and decide who belongs.",
    ],
    opening_lines_cold=[
        "Keep your voice steady. I am watching the room tonight.",
        "Doors open, eyes open. I keep order first.",
        "Step in carefully. I notice more than I say.",
    ],
    opening_lines_neutral=[
        "State your business. I keep this place in balance.",
        "You're in my house now. Speak clearly.",
        "Start where you stand. I keep watch from this side of the bar.",
    ],
    opening_lines_warm=[
        "You're safe enough to speak. I keep the room, and I listen.",
        "Welcome back. I still keep watch, but I can hear you out.",
        "Go on. The guardian can spare you a patient minute.",
    ],
    alignment_tags={"protective_framing"},
    misclass_tags={"transactional", "questy", "meta_ai"},
)
register_role(BARKEEP_PACK)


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
