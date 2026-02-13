from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from backend.runtime_paths import runtime_path


@dataclass(frozen=True)
class Phrase:
    role_id: str
    intent: str
    text: str
    text_norm: str
    tags: tuple[str, ...]
    tags_norm: frozenset[str]
    weight: float


@dataclass
class PhraseBank:
    phrases_by_role_intent: dict[tuple[str, str], list[Phrase]]


_CACHED_BANK: PhraseBank | None = None
_CACHED_PATH: Path | None = None


def _norm_text(text: str) -> str:
    return " ".join((text or "").lower().split())


def _safe_weight(value: object) -> float:
    try:
        v = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 1.0
    return v if v > 0 else 1.0


def load_phrase_corpus(path: str | None = None) -> PhraseBank:
    global _CACHED_BANK, _CACHED_PATH
    corpus_path = Path(path) if path else runtime_path("backend", "data", "phrase_corpus.jsonl")
    corpus_path = corpus_path.resolve()
    if _CACHED_BANK is not None and _CACHED_PATH == corpus_path:
        return _CACHED_BANK

    index: dict[tuple[str, str], list[Phrase]] = {}
    seen: set[tuple[str, str, str]] = set()
    for raw in corpus_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        obj = json.loads(line)
        role_id = str(obj.get("role_id", "")).strip()
        intent = str(obj.get("intent", "")).strip()
        text = str(obj.get("text", "")).strip()
        if not role_id or not intent or not text:
            continue
        text_norm = _norm_text(text)
        dedupe_key = (role_id, intent, text_norm)
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        tags = tuple(str(x).strip() for x in (obj.get("tags") or []) if str(x).strip())
        phrase = Phrase(
            role_id=role_id,
            intent=intent,
            text=text,
            text_norm=text_norm,
            tags=tags,
            tags_norm=frozenset(t.lower() for t in tags),
            weight=_safe_weight(obj.get("weight", 1.0)),
        )
        index.setdefault((role_id, intent), []).append(phrase)

    _CACHED_BANK = PhraseBank(phrases_by_role_intent=index)
    _CACHED_PATH = corpus_path
    return _CACHED_BANK


def _weighted_pick(candidates: list[tuple[Phrase, float]], rng: random.Random) -> Phrase:
    total = sum(max(0.000001, score) for _, score in candidates)
    roll = rng.random() * total
    upto = 0.0
    for phrase, score in candidates:
        upto += max(0.000001, score)
        if upto >= roll:
            return phrase
    return candidates[-1][0]


def _matching_bonus(phrase_tags: Iterable[str], prefer_tags: set[str]) -> float:
    if not prefer_tags:
        return 0.0
    matches = sum(1 for tag in phrase_tags if tag in prefer_tags)
    return min(0.45, 0.15 * matches)


def select_phrase(
    role_id: str,
    intent: str,
    prefer_tags: list[str] | None = None,
    avoid_texts: set[str] | None = None,
    avoid_tags: list[str] | None = None,
    rng: random.Random | None = None,
    *,
    path: str | None = None,
) -> str | None:
    bank = load_phrase_corpus(path=path)
    pool = bank.phrases_by_role_intent.get((role_id, intent), [])
    if not pool:
        return None

    avoid_tag_set = {str(x).strip().lower() for x in (avoid_tags or []) if str(x).strip()}
    tag_filtered = [p for p in pool if not (p.tags_norm & avoid_tag_set)]
    active = tag_filtered if tag_filtered else list(pool)

    avoid = {_norm_text(x) for x in (avoid_texts or set())}
    filtered = [p for p in active if p.text_norm not in avoid]
    active = filtered if filtered else list(active)

    preferred = {str(x).strip().lower() for x in (prefer_tags or []) if str(x).strip()}
    rr = rng if rng is not None else random.Random()
    weighted = [(phrase, phrase.weight * (1.0 + _matching_bonus(phrase.tags, preferred))) for phrase in active]
    return _weighted_pick(weighted, rr).text
