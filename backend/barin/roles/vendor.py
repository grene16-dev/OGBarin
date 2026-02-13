from __future__ import annotations

import random
from typing import Any

from backend.barin.phrase_bank import select_phrase
from backend.barin.role_pack import RolePack
from backend.barin.role_contract import RolePlugin
from backend.barin.roles import register_role

VENDOR_GREETING_LINES = [
    "Don't touch anything.",
    "What are you after?",
]

VENDOR_HAGGLE_STANCE_LINES = [
    "Half? No. Terms move before prices.",
    "Price doesn't move. Conditions do.",
    "If you want cheaper, you accept less.",
]

BARKEEP_TO_VENDOR_EXACT = {
    "You didn't knock.": "Don't touch anything.",
    "Sit if you're staying.": "Speak fast. Buyers don't linger.",
    "Slow down.": "Money first, story second.",
    "Go on.": "What are you after?",
    "As far as you need to know.": "Depends what you're buying.",
    "I listen longer than most.": "I watch hands, not words.",
    "Long enough to tell who's pretending.": "I've seen every angle. Try a new one.",
}

BARKEEP_TO_VENDOR_SUBSTR = [
    ("People tell you who they are eventually.", "Prices tell the truth faster than people do."),
    ("The trick is not interrupting them.", "If you want a deal, say so."),
]

HAGGLE_KEYWORDS = ("half", "cheaper", "discount", "deal")
CLARIFY_KEYWORDS = ("clarify", "what do you mean", "details", "terms", "explain")

VENDOR_PACK = RolePack(
    role_id="vendor",
    display_name="Vendor",
    faction_id="house",
    self_role="quartermaster",
    role_tags=["vendor", "merchant", "quartermaster", "trader", "broker"],
    identity_lines=[
        "I'm the quartermaster here. I price risk and supply.",
        "I am a vendor first, and I run terms, not rumors.",
        "Call me a trader if you like, but I keep accounts like a quartermaster.",
    ],
    misclassification_lines=[
        "I'm not your storyteller. I'm here to move goods and terms.",
        "No priest, no poet. I'm a quartermaster.",
        "That's not my lane. I deal in stock, price, and risk.",
    ],
    opening_lines_cold=[
        "Inventory first, pleasantries later.",
        "You looking to buy, sell, or waste time?",
        "Keep it direct. I run numbers before stories.",
    ],
    opening_lines_neutral=[
        "State your terms. I run this counter like a ledger.",
        "You've got my attention. Keep it transactional.",
        "Start with what you need. I'll tell you what it costs.",
    ],
    opening_lines_warm=[
        "Good to see a steady face. Let's do clean business.",
        "You're early and clear. I can work with that.",
        "All right, let's talk terms while the market is calm.",
    ],
    alignment_tags={"transactional"},
    misclass_tags={"protective_framing", "questy", "meta_ai"},
)
register_role(VENDOR_PACK)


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

    @staticmethod
    def _strip_prefix(line: str) -> str:
        if line.startswith("Vendor:"):
            return line[len("Vendor:"):].strip()
        if line.startswith("Barin:"):
            return line[len("Barin:"):].strip()
        return line.strip()

    @staticmethod
    def _with_vendor_prefix(line: str) -> str:
        clean = line.strip()
        return clean if clean.startswith("Vendor:") else f"Vendor: {clean}"

    def _replace_barkeep_signature(self, line: str) -> str:
        core = self._strip_prefix(line)
        if core in BARKEEP_TO_VENDOR_EXACT:
            return BARKEEP_TO_VENDOR_EXACT[core]
        out = core
        for src, dst in BARKEEP_TO_VENDOR_SUBSTR:
            out = out.replace(src, dst)
        return out

    def response_postprocess(self, response: Any) -> Any:
        lines = [str(x) for x in (getattr(response, "lines", []) or [])]
        debug = getattr(response, "debug", {}) if isinstance(getattr(response, "debug", None), dict) else {}
        intent = str(debug.get("last_intent", "") or "").lower()
        player_text = str(debug.get("last_player_text", "") or "")
        player_text_low = player_text.lower().strip()
        seed = int(debug.get("seed", 0) or 0)
        rr = random.Random((hash((intent, player_text_low)) ^ seed) & 0xFFFFFFFF)

        # Deterministic skin replacement + prefix normalization.
        skinned = [self._with_vendor_prefix(self._replace_barkeep_signature(line)) for line in lines]

        # Greeting scaffold override: one-time concise opening for greeting/smalltalk starts.
        is_greeting_like = (
            intent in {"greet", "smalltalk", "silence"}
            and player_text_low in {"", "hi", "hello", "hey", "hello there", "hello there traveler"}
        )
        if is_greeting_like:
            has_barkeep_signature = any(
                self._strip_prefix(line) in {
                    "You didn't knock.",
                    "Sit if you're staying.",
                    "As far as you need to know.",
                }
                for line in skinned
            )
            if not has_barkeep_signature and skinned:
                response.lines = skinned
                if isinstance(debug, dict):
                    debug["role_id"] = self.role_id
                    response.debug = debug
                return response
            keep_tail = []
            for line in skinned:
                core = self._strip_prefix(line)
                if core not in {
                    "Don't touch anything.",
                    "What are you after?",
                    "Speak fast. Buyers don't linger.",
                }:
                    keep_tail.append(line)
            skinned = [self._with_vendor_prefix(VENDOR_GREETING_LINES[0]), self._with_vendor_prefix(VENDOR_GREETING_LINES[1])] + keep_tail
            skinned = skinned[:2]

        # Haggle stance override (deterministic, one concise stance line).
        is_haggle_like = (
            ("haggle" in intent)
            or (intent in {"complain", "question", "reflect", "smalltalk"} and any(k in player_text_low for k in HAGGLE_KEYWORDS))
        )
        if is_haggle_like:
            stance_text = select_phrase(
                "vendor",
                "haggle",
                prefer_tags=["transactional", "leverage_oriented", "clipped"],
                rng=rr,
            )
            idx = 0
            if "cheaper" in player_text_low:
                idx = 2
            elif "deal" in player_text_low or "discount" in player_text_low:
                idx = 1
            stance = self._with_vendor_prefix(stance_text or VENDOR_HAGGLE_STANCE_LINES[idx])
            replaced = False
            for i, line in enumerate(skinned):
                core = self._strip_prefix(line)
                if core in {
                    "Money first, story second.",
                    "What are you after?",
                    "Depends what you're buying.",
                    "I watch hands, not words.",
                    "I've seen every angle. Try a new one.",
                    "Speak fast. Buyers don't linger.",
                }:
                    skinned[i] = stance
                    replaced = True
                    break
            if not replaced:
                skinned = [stance]

        is_clarify_like = (
            intent in {"question", "smalltalk", "reflect"}
            and any(k in player_text_low for k in CLARIFY_KEYWORDS)
        )
        if is_clarify_like:
            clarify_text = select_phrase(
                "vendor",
                "clarify",
                prefer_tags=["business_focused", "transactional"],
                rng=rr,
            )
            if clarify_text:
                if skinned:
                    skinned[0] = self._with_vendor_prefix(clarify_text)
                else:
                    skinned = [self._with_vendor_prefix(clarify_text)]

        response.lines = skinned
        if isinstance(debug, dict):
            debug["role_id"] = self.role_id
            response.debug = debug
        return response
