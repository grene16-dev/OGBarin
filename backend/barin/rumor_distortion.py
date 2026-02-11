from __future__ import annotations

import random


DISTORTION_TIERS = {"clean", "slanted", "mythic"}
MYTHIC_HEDGES = (
    "People say",
    "I've heard",
    "Word is",
    "By the sound of it,",
)
SLANTED_CLAUSES = (
    "and people repeated the sharpest version",
    "but that is the part people like to remember",
    "and the room kept the angle that stuck",
)


def choose_distortion_tier(
    *,
    tier: str | None = None,
    confidence: float | None = None,
    memory_layer: str | None = None,
    role_id: str = "barkeep",
) -> str:
    resolved = (tier or "").strip().lower()
    if resolved not in DISTORTION_TIERS:
        if memory_layer == "myth":
            resolved = "mythic"
        elif confidence is None:
            resolved = "clean"
        elif confidence < 0.35:
            resolved = "mythic"
        elif confidence < 0.75:
            resolved = "slanted"
        else:
            resolved = "clean"
    # Vendor should only go mythic when the caller explicitly flags myth memory.
    if role_id == "vendor" and resolved == "mythic" and memory_layer != "myth":
        return "slanted"
    return resolved


def _trim_period(text: str) -> str:
    t = (text or "").strip()
    if t.endswith("."):
        return t[:-1]
    return t


def _soften_detail(text: str, rng: random.Random) -> str:
    t = (text or "").strip()
    if not t:
        return t
    # Soft compression: drop trailing clause after punctuation sometimes.
    if "," in t and rng.random() < 0.6:
        head = t.split(",", 1)[0].strip()
        if head:
            return head
    if ";" in t and rng.random() < 0.6:
        head = t.split(";", 1)[0].strip()
        if head:
            return head
    words = t.split()
    if len(words) > 12 and rng.random() < 0.4:
        return " ".join(words[:-2]).strip()
    return t


def distort_rumor_text(
    text: str,
    *,
    tier: str,
    confidence: float | None,
    rng: random.Random,
) -> str:
    source = (text or "").strip()
    if not source:
        return ""

    resolved_tier = tier if tier in DISTORTION_TIERS else choose_distortion_tier(confidence=confidence)
    out = source
    if resolved_tier == "slanted":
        base = _trim_period(source)
        clause = rng.choice(SLANTED_CLAUSES)
        out = f"{base}, {clause}."
    elif resolved_tier == "mythic":
        softened = _soften_detail(source, rng)
        hedge = rng.choice(MYTHIC_HEDGES)
        core = _trim_period(softened)
        out = f"{hedge} {core}."

    out = (out or "").strip()
    if not out:
        out = source

    hard_cap = min(220, max(40, len(source) * 2))
    if len(out) > hard_cap:
        out = out[:hard_cap].rstrip(" ,.;") + "."
    return out
