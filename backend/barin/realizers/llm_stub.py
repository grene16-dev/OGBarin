from __future__ import annotations

import os

from backend.barin.realizer_contract import RealizedText, TextRealizer, TurnPlan


class LLMRealizer(TextRealizer):
    realizer_id = "llm"

    def realize(self, plan: TurnPlan) -> RealizedText:
        enabled = os.getenv("OG_LLM_ENABLE", "0") == "1"
        provider_key = os.getenv("OG_LLM_API_KEY", "")
        if not enabled or not provider_key:
            raise RuntimeError(
                "LLMRealizer disabled. Set OG_LLM_ENABLE=1 and OG_LLM_API_KEY to enable. "
                "Contract: use TurnPlan only; do not invent facts; include required beats; "
                "return 1..max_lines lines."
            )
        raise RuntimeError("LLMRealizer scaffold only. Provider integration not implemented.")

