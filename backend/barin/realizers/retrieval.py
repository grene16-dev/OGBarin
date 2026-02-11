from __future__ import annotations

import os
from pathlib import Path

from backend.barin.corpus_hash import compute_file_hash
from backend.barin.phrase_index import get_meta
from backend.barin.realizer_contract import RealizedText, TextRealizer, TurnPlan
from backend.barin.realizers.deterministic import DeterministicRealizer
from backend.barin.retrieval_pipeline import retrieve_phrase_lines
from backend.barin.vector_index_optional import knn_phrase_ids, load_or_build_hnsw


class RetrievalRealizer(TextRealizer):
    realizer_id = "retrieval"

    def __init__(
        self,
        *,
        mode: str = "baseline",
        db_path: str | None = None,
        corpus_path: str | None = None,
        dim: int = 256,
        top_k: int = 32,
    ) -> None:
        data_dir = Path(__file__).resolve().parents[2] / "data"
        app_db_dir = Path(__file__).resolve().parents[2] / "app" / "db"
        self.mode = "fast" if mode == "fast" else "baseline"
        self.db_path = str(Path(db_path) if db_path else app_db_dir / "phrase_index.sqlite")
        self.corpus_path = str(Path(corpus_path) if corpus_path else data_dir / "phrase_corpus.jsonl")
        self.dim = int(dim)
        self.top_k = int(top_k)
        self._det = DeterministicRealizer()

    def _build_query_text(self, plan: TurnPlan) -> str:
        beats = ",".join(sorted(k for k, v in (plan.required_beats or {}).items() if bool(v)))
        bits = [
            f"role:{plan.role_id}",
            f"intent:{plan.intent}",
            f"beats:{beats}",
            " ".join(plan.selected_memory_snippets or []),
            " ".join(plan.key_facts or []),
        ]
        return " ".join(x for x in bits if x)

    def _fallback_det(self, plan: TurnPlan, meta: dict) -> RealizedText:
        det = self._det.realize(plan)
        merged_meta = dict(det.meta or {})
        merged_meta.update(meta)
        merged_meta["realizer_mode_used"] = "deterministic"
        return RealizedText(lines=det.lines, meta=merged_meta)

    def realize(self, plan: TurnPlan) -> RealizedText:
        requested_mode = os.getenv("OG_REALIZER_MODE", "").strip().lower()
        if requested_mode not in {"retrieval", "retrieval_fast"}:
            requested_mode = "retrieval_fast" if self.mode == "fast" else "retrieval"

        meta = {
            "realizer_id": self.realizer_id,
            "realizer_mode_requested": requested_mode,
            "realizer_mode_used": "retrieval_fast" if self.mode == "fast" else "retrieval",
            "fallback_reason": None,
        }

        db_file = Path(self.db_path)
        corpus_file = Path(self.corpus_path)
        if not db_file.exists():
            meta["fallback_reason"] = "db_missing"
            return self._fallback_det(plan, meta)
        if not corpus_file.exists():
            meta["fallback_reason"] = "corpus_missing"
            return self._fallback_det(plan, meta)

        db_corpus_hash = get_meta(self.db_path, "corpus_hash")
        file_corpus_hash = compute_file_hash(corpus_file)
        if not db_corpus_hash or db_corpus_hash != file_corpus_hash:
            meta["fallback_reason"] = "corpus_hash_mismatch"
            return self._fallback_det(plan, meta)

        candidate_provider = None
        if self.mode == "fast":
            index_path = str(Path(self.db_path).with_suffix(".hnsw"))
            index_state, reason = load_or_build_hnsw(self.db_path, index_path, self.dim, db_corpus_hash)
            if reason is None and index_state is not None:
                candidate_provider = lambda qv, k: knn_phrase_ids(index_state, qv, k)
            else:
                meta["fallback_reason"] = reason or "fast_unavailable"
                meta["realizer_mode_used"] = "retrieval"

        picked = retrieve_phrase_lines(
            db_path=self.db_path,
            role_id=plan.role_id,
            intent=plan.intent,
            query_text=self._build_query_text(plan),
            banned_phrases=list(plan.banned_phrases or []),
            recent_lines=list(plan.banned_phrases or []),
            seed=plan.seed,
            dim=self.dim,
            top_k=self.top_k,
            candidate_provider=candidate_provider,
        )
        lines = [str(x) for x in (picked.get("lines") or []) if str(x).strip()]
        meta.update(dict(picked.get("meta") or {}))
        if not lines:
            meta["fallback_reason"] = meta.get("fallback_reason") or "retrieval_empty"
            return self._fallback_det(plan, meta)
        max_lines = max(1, int(plan.max_lines or 1))
        return RealizedText(lines=lines[:max_lines], meta=meta)

