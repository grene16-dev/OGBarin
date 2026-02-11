from __future__ import annotations

from backend.barin.realizer_contract import RealizedText, TextRealizer, TurnPlan


def _canon(s: str) -> str:
    return " ".join((s or "").lower().split())


class DeterministicRealizer(TextRealizer):
    realizer_id = "deterministic"

    def realize(self, plan: TurnPlan) -> RealizedText:
        candidates = [str(x).strip() for x in plan.key_facts if str(x).strip()]
        if not candidates:
            return RealizedText(lines=[], meta={"realizer_id": self.realizer_id})
        if not plan.banned_phrases:
            return RealizedText(
                lines=candidates[: max(1, int(plan.max_lines or 1))],
                meta={"realizer_id": self.realizer_id},
            )

        banned = {str(x).strip() for x in plan.banned_phrases if str(x).strip()}
        banned_canon = {_canon(x) for x in banned}

        kept: list[str] = []
        for line in candidates:
            canon = _canon(line)
            if line in banned or canon in banned_canon:
                continue
            kept.append(line)
            if len(kept) >= max(1, int(plan.max_lines or 1)):
                break

        if not kept:
            kept = [candidates[0]]
        return RealizedText(lines=kept, meta={"realizer_id": self.realizer_id})
