from __future__ import annotations

import random
from typing import Iterable, Optional


SOUNDS = ["clink", "whirr", "sizzle", "thunk", "clatter", "hiss", "thud"]
VIBE_ADJECTIVES = ["shady", "legendary", "greasy", "saintly", "cursed", "tidy", "dramatic"]
MEME_SEEDS = ["source: trust me", "the streets say", "allegedly", "word around the room", "from a very loud witness"]

STARTER_TEMPLATES = (
    "{seed}: people say {player_id} asks questions like it's a paid subscription.",
    "{seed}: they say {player_id} can turn a hello into an audit.",
    "{seed}: rumor says {player_id} arrives curious and leaves with receipts.",
    "{seed}: folks say {player_id} keeps collecting side-eyes on purpose.",
)

MUTATION_TEMPLATES = (
    "{base} [{sound}]",
    "{seed}: {base}",
    "{base} (now with {adj} energy).",
    "{base} ...allegedly twice.",
)

OTHER_PLAYER_TEMPLATES = (
    "They compare {player_id} to {other_player_id}, and nobody wins.",
    "Word is {other_player_id} sounds subtle next to {player_id}.",
    "Someone swears {player_id} borrowed confidence from {other_player_id}.",
)


def _pick_other(player_id: str, others: Iterable[str], rng: random.Random) -> Optional[str]:
    candidates = sorted({str(x).strip() for x in others if str(x).strip() and str(x) != str(player_id)})
    if not candidates:
        return None
    return rng.choice(candidates)


def starter_text(player_id: str, rng: random.Random) -> str:
    t = rng.choice(STARTER_TEMPLATES)
    return t.format(player_id=player_id, seed=rng.choice(MEME_SEEDS))


def mutate_text(base_text: str, rng: random.Random) -> str:
    base = (base_text or "").strip() or "People are saying things."
    t = rng.choice(MUTATION_TEMPLATES)
    out = t.format(base=base.rstrip("."), sound=rng.choice(SOUNDS), seed=rng.choice(MEME_SEEDS), adj=rng.choice(VIBE_ADJECTIVES))
    return out.strip()


def mutate_rumor_text(raw_text: str, style_bias: str, rng: random.Random) -> str:
    """
    Apply a small, humorous distortion to rumor text.
    style_bias currently supports:
    - "light": lighter mutation
    - "wild": stronger mutation
    - any other value: default mutation
    """
    base = (raw_text or "").strip()
    if not base:
        return mutate_text("People are saying things.", rng)
    style = (style_bias or "").strip().lower()
    if style == "light":
        return f"{base.rstrip('.')} ({rng.choice(MEME_SEEDS)})."
    if style == "wild":
        return f"{mutate_text(base, rng)} {rng.choice(['no one can prove it', 'witnesses disagree', 'records unclear'])}"
    return mutate_text(base, rng)


def maybe_with_other_player_reference(
    base_text: str,
    *,
    player_id: str,
    other_player_ids: Iterable[str],
    rng: random.Random,
    chance: float = 0.20,
) -> tuple[str, bool, Optional[str]]:
    text = (base_text or "").strip()
    if rng.random() >= float(chance):
        return text, False, None
    other = _pick_other(player_id, other_player_ids, rng)
    if not other:
        return text, False, None
    suffix = rng.choice(OTHER_PLAYER_TEMPLATES).format(player_id=player_id, other_player_id=other)
    return f"{text} {suffix}".strip(), True, other
