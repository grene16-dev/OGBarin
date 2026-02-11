from __future__ import annotations

from typing import Any

from backend.barin.role_contract import RolePlugin


class VendorRole(RolePlugin):
    role_id = "vendor"
    allowed_intents = [
        "greet",
        "ask",
        "buy",
        "sell",
        "haggle",
        "inspect",
        "complain",
        "threaten",
        "leave",
        "smalltalk",
        "silence",
    ]
    tone_profile: dict[str, Any] = {
        "speaker_label": "Vendor",
        "demeanor": "pragmatic_guarded",
        "style": "transactional",
    }
    domain_rules: dict[str, Any] = {
        "pricing_mode": "trust-weighted",
        "refuse_if_threatened": True,
    }

    def response_postprocess(self, response: Any) -> Any:
        lines = list(getattr(response, "lines", []) or [])
        relabeled: list[str] = []
        for line in lines:
            if isinstance(line, str) and line.startswith("Barin:"):
                relabeled.append(line.replace("Barin:", "Vendor:", 1))
            else:
                relabeled.append(line)
        response.lines = relabeled
        if isinstance(getattr(response, "debug", None), dict):
            response.debug["role_id"] = self.role_id
        return response

