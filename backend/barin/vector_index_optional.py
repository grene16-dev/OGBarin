from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from backend.barin.phrase_index import iter_all_embeddings

try:
    import hnswlib  # type: ignore
except Exception:  # pragma: no cover - optional dependency
    hnswlib = None


def is_available() -> bool:
    return hnswlib is not None


def _meta_path(index_path: str) -> Path:
    return Path(f"{index_path}.meta.json")


def load_or_build_hnsw(
    db_path: str,
    index_path: str,
    dim: int,
    corpus_hash: str,
) -> tuple[dict[str, Any] | None, str | None]:
    if not is_available():
        return None, "hnsw_unavailable"

    path = Path(index_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    meta_path = _meta_path(index_path)

    expected_meta = {"dim": int(dim), "corpus_hash": corpus_hash}
    if path.exists() and meta_path.exists():
        try:
            actual_meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if actual_meta.get("dim") == expected_meta["dim"] and actual_meta.get("corpus_hash") == expected_meta["corpus_hash"]:
                index = hnswlib.Index(space="cosine", dim=dim)
                index.load_index(str(path))
                return {"index": index}, None
        except Exception:
            return None, "hnsw_load_failed"

    entries = iter_all_embeddings(db_path)
    if not entries:
        return None, "hnsw_empty_db"
    ids = [pid for pid, _ in entries]
    vecs = [vec for _, vec in entries]
    index = hnswlib.Index(space="cosine", dim=dim)
    index.init_index(max_elements=len(entries), ef_construction=100, M=16)
    index.add_items(vecs, ids)
    index.set_ef(50)
    index.save_index(str(path))
    meta_path.write_text(json.dumps(expected_meta, ensure_ascii=True), encoding="utf-8")
    return {"index": index}, None


def knn_phrase_ids(index_state: dict[str, Any], query_vec: list[float], k: int) -> list[int]:
    index = index_state.get("index")
    if index is None:
        return []
    labels, _ = index.knn_query([query_vec], k=max(1, int(k)))
    if len(labels) == 0:
        return []
    return [int(x) for x in labels[0]]

