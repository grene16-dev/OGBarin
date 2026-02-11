from __future__ import annotations

import hashlib
import math


def embed_text(text: str, dim: int = 256) -> list[float]:
    if dim <= 0:
        raise ValueError("dim must be > 0")
    vec = [0.0] * dim
    tokens = (text or "").lower().split()
    for tok in tokens:
        token_hash = hashlib.sha256(tok.encode("utf-8")).digest()
        bucket = int.from_bytes(token_hash[:8], "big", signed=False) % dim
        sign = 1.0 if (token_hash[8] & 1) == 0 else -1.0
        vec[bucket] += sign

    norm = math.sqrt(sum(v * v for v in vec))
    if norm == 0.0:
        return vec
    return [v / norm for v in vec]


def cosine_sim(a: list[float], b: list[float]) -> float:
    if not a or not b:
        return 0.0
    n = min(len(a), len(b))
    return sum(a[i] * b[i] for i in range(n))

