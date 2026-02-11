from __future__ import annotations

import json
import random
import re
from pathlib import Path

from backend.barin.realizer_contract import RealizedText, TextRealizer, TurnPlan

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
PHRASE_BANK_PATH = DATA_DIR / "phrase_bank.json"
SYNONYMS_PATH = DATA_DIR / "synonyms.json"


def _canon(s: str) -> str:
    return " ".join((s or "").lower().split())


def _load_json(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _seed_for_plan(plan: TurnPlan) -> int:
    base = f"{plan.npc_id}|{plan.player_id}|{plan.role_id}|{plan.intent}|{plan.session_id or ''}"
    return (hash(base) ^ int(plan.seed or 0)) & 0xFFFFFFFF


class ParaphraseRealizer(TextRealizer):
    realizer_id = "paraphrase"

    def __init__(self) -> None:
        self.phrase_bank = _load_json(PHRASE_BANK_PATH)
        self.synonyms = _load_json(SYNONYMS_PATH)

    def _pick_base_line(self, plan: TurnPlan, rr: random.Random) -> str:
        role_bank = self.phrase_bank.get(plan.role_id, {})
        intent_pool = role_bank.get(plan.intent, [])
        candidates = [str(x).strip() for x in intent_pool if str(x).strip()]
        if candidates:
            return rr.choice(candidates)
        fallbacks = [str(x).strip() for x in plan.key_facts if str(x).strip()]
        return rr.choice(fallbacks) if fallbacks else ""

    def _apply_synonyms(self, line: str, rr: random.Random) -> str:
        if not line:
            return line
        out = line
        for src, alts in self.synonyms.items():
            src_word = str(src).strip()
            alt_list = [str(x).strip() for x in (alts or []) if str(x).strip()]
            if not src_word or not alt_list:
                continue
            pat = re.compile(rf"\b{re.escape(src_word)}\b", flags=re.IGNORECASE)
            if pat.search(out):
                out = pat.sub(rr.choice(alt_list), out, count=1)
        return out

    def _role_template(self, role_id: str, line: str) -> str:
        if role_id == "vendor":
            return line.replace("  ", " ").strip()
        return line

    def realize(self, plan: TurnPlan) -> RealizedText:
        rr = random.Random(_seed_for_plan(plan))
        banned = {_canon(x) for x in plan.banned_phrases}
        attempts = 0
        chosen = ""
        while attempts < 8:
            base = self._pick_base_line(plan, rr)
            cand = self._role_template(plan.role_id, self._apply_synonyms(base, rr))
            if cand and _canon(cand) not in banned:
                chosen = cand
                break
            attempts += 1

        if not chosen:
            fallbacks = [str(x).strip() for x in plan.key_facts if str(x).strip()]
            chosen = fallbacks[0] if fallbacks else ""
        lines = [chosen] if chosen else []
        return RealizedText(lines=lines[: max(1, int(plan.max_lines or 1))], meta={"realizer_id": self.realizer_id})

