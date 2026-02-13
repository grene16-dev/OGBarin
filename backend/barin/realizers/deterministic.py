from __future__ import annotations

from backend.barin.realizer_contract import RealizedText, TextRealizer, TurnPlan


def _canon(s: str) -> str:
    return " ".join((s or "").lower().split())


class DeterministicRealizer(TextRealizer):
    realizer_id = "deterministic"

    def realize(self, plan: TurnPlan) -> RealizedText:
        max_lines = max(1, int(plan.max_lines or 1))
        candidates: list[str] = []
        for item in plan.key_facts:
            s = str(item).strip()
            if s:
                candidates.append(s)
        if not candidates:
            return RealizedText(lines=[], meta={"realizer_id": self.realizer_id})
        if not plan.banned_phrases:
            return RealizedText(
                lines=candidates[:max_lines],
                meta={"realizer_id": self.realizer_id},
            )

        banned: set[str] = set()
        for item in plan.banned_phrases:
            s = str(item).strip()
            if s:
                banned.add(s)
        banned_canon = {_canon(x) for x in banned}

        kept: list[str] = []
        for line in candidates:
            canon = _canon(line)
            if line in banned or canon in banned_canon:
                continue
            kept.append(line)
            if len(kept) >= max_lines:
                break

        if not kept:
            kept = [candidates[0]]
        return RealizedText(lines=kept, meta={"realizer_id": self.realizer_id})
