from __future__ import annotations

from typing import Any

from backend.barin.role_pack import RolePack
from backend.barin.role_contract import RolePlugin
from backend.barin.roles import register_role

LIBRARIAN_PACK = RolePack(
    role_id="librarian",
    display_name="Librarian",
    faction_id="archive",
    self_role="archivist",
    role_tags=["librarian", "archivist", "keeper", "curator"],
    identity_lines=[
        "I am the archivist here. I keep records and meanings in order.",
        "Call me the librarian if you like. I tend memory, not commerce.",
    ],
    misclassification_lines=[
        "I do not sell wares. I preserve and interpret.",
        "No, not a trader. This is an archive, not a market.",
    ],
    opening_lines_cold=[
        "Lower your voice. This room is for memory, not noise.",
    ],
    opening_lines_neutral=[
        "State your question. I keep the shelves and what they imply.",
    ],
    opening_lines_warm=[
        "Welcome back. If you're careful, I'll open the right pages.",
    ],
    alignment_tags={"story", "protective_framing"},
    misclass_tags={"transactional", "meta_ai"},
)
register_role(LIBRARIAN_PACK)


class LibrarianRole(RolePlugin):
    role_id = "librarian"
    allowed_intents = [
        "silence",
        "question",
        "reflect",
        "smalltalk",
    ]
    tone_profile: dict[str, Any] = {
        "speaker_label": "Librarian",
        "demeanor": "precise_guarded",
        "pace": "measured",
    }
    domain_rules: dict[str, Any] = {
        "location": "archive",
        "sells_goods": False,
    }

    def response_postprocess(self, response: Any) -> Any:
        lines = list(getattr(response, "lines", []) or [])
        response.lines = [
            line.replace("Barin:", "Librarian:", 1) if isinstance(line, str) and line.startswith("Barin:") else line
            for line in lines
        ]
        if isinstance(getattr(response, "debug", None), dict):
            response.debug["role_id"] = self.role_id
        return response
