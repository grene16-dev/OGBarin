from __future__ import annotations

from typing import Any, Callable

from backend.barin.embeddings import cosine_sim, embed_text
from backend.barin.phrase_index import (
    fetch_candidates_by_ids,
    iter_candidates,
    iter_candidates_global,
    iter_candidates_role_only,
)


def _canon(text: str) -> str:
    return " ".join((text or "").lower().split())


def _rank_filter_select(
    *,
    rows: list[dict[str, Any]],
    query_vec: list[float],
    banned_phrases: list[str],
    recent_lines: list[str],
    seed: int | None,
) -> dict[str, Any]:
    banned = {_canon(x) for x in banned_phrases}
    recent = {_canon(x) for x in recent_lines}
    ranked: list[tuple[float, dict[str, Any]]] = []
    filtered_count = 0
    for row in rows:
        text = str(row.get("text", "")).strip()
        if not text:
            continue
        ctext = _canon(text)
        if ctext in banned or ctext in recent:
            filtered_count += 1
            continue
        score = cosine_sim(query_vec, list(row.get("vec", []))) * float(row.get("weight", 1.0))
        ranked.append((score, row))

    ranked.sort(key=lambda item: item[0], reverse=True)
    if not ranked:
        return {
            "lines": [],
            "meta": {
                "candidate_count": len(rows),
                "filtered_count": filtered_count,
                "top_score": None,
            },
        }

    n = min(5, len(ranked))
    idx = (int(seed) % n) if seed is not None else 0
    chosen_score, chosen = ranked[idx]
    return {
        "lines": [str(chosen["text"])],
        "meta": {
            "candidate_count": len(rows),
            "filtered_count": filtered_count,
            "top_score": float(chosen_score),
        },
    }


def retrieve_phrase_lines(
    db_path: str,
    role_id: str,
    intent: str,
    query_text: str,
    banned_phrases: list[str],
    recent_lines: list[str],
    seed: int | None,
    dim: int,
    top_k: int,
    candidate_provider: Callable[[list[float], int], list[int]] | None = None,
) -> dict[str, Any]:
    query_vec = embed_text(query_text, dim=dim)
    stages = ["role_intent", "role_only", "global"]
    fallback_reason = "none"

    if candidate_provider is not None:
        candidate_ids = candidate_provider(query_vec, top_k)
        rows = fetch_candidates_by_ids(db_path, candidate_ids, top_k)
        picked = _rank_filter_select(
            rows=rows,
            query_vec=query_vec,
            banned_phrases=banned_phrases,
            recent_lines=recent_lines,
            seed=seed,
        )
        if picked["lines"]:
            picked["meta"]["fallback_stage"] = "provider"
            picked["meta"]["fallback_reason"] = fallback_reason
            return picked
        fallback_reason = "provider_empty_or_filtered"

    for stage in stages:
        if stage == "role_intent":
            rows = iter_candidates(db_path, role_id, intent, top_k)
        elif stage == "role_only":
            rows = iter_candidates_role_only(db_path, role_id, top_k)
        else:
            rows = iter_candidates_global(db_path, top_k)
        picked = _rank_filter_select(
            rows=rows,
            query_vec=query_vec,
            banned_phrases=banned_phrases,
            recent_lines=recent_lines,
            seed=seed,
        )
        if picked["lines"]:
            picked["meta"]["fallback_stage"] = stage
            picked["meta"]["fallback_reason"] = fallback_reason
            return picked

    return {
        "lines": [],
        "meta": {
            "candidate_count": 0,
            "filtered_count": 0,
            "top_score": None,
            "fallback_stage": "none",
            "fallback_reason": "no_candidates",
        },
    }

