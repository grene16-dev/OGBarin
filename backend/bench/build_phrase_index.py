from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from contextlib import closing

from backend.barin.corpus_hash import compute_file_hash
from backend.barin.embeddings import embed_text
from backend.barin.phrase_index import ensure_db, save_embedding, upsert_meta


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def main() -> None:
    parser = argparse.ArgumentParser(description="Build sqlite phrase index from jsonl corpus.")
    parser.add_argument("--db", type=str, required=True, help="Path to sqlite phrase index db.")
    parser.add_argument("--corpus", type=str, required=True, help="Path to phrase_corpus.jsonl.")
    parser.add_argument("--dim", type=int, default=256, help="Embedding dimension.")
    args = parser.parse_args()

    db_path = str(Path(args.db))
    corpus_path = str(Path(args.corpus))
    dim = max(8, int(args.dim))

    ensure_db(db_path)
    with closing(sqlite3.connect(db_path)) as conn:
        conn.execute("DELETE FROM embeddings")
        conn.execute("DELETE FROM phrases")
        conn.commit()

    inserted = 0
    with closing(sqlite3.connect(db_path)) as conn:
        with Path(corpus_path).open("r", encoding="utf-8") as handle:
            for raw in handle:
                line = raw.strip()
                if not line:
                    continue
                item = json.loads(line)
                cur = conn.execute(
                    "INSERT INTO phrases(role_id, intent, text, tags, weight) VALUES(?, ?, ?, ?, ?)",
                    (
                        str(item.get("role_id", "")),
                        str(item.get("intent", "")),
                        str(item.get("text", "")),
                        json.dumps(item.get("tags", []), ensure_ascii=True),
                        float(item.get("weight", 1.0)),
                    ),
                )
                phrase_id = int(cur.lastrowid)
                save_embedding(
                    db_path,
                    phrase_id,
                    embed_text(str(item.get("text", "")), dim=dim),
                    dim,
                    conn=conn,
                )
                inserted += 1
        conn.commit()

    upsert_meta(db_path, "corpus_hash", compute_file_hash(corpus_path))
    upsert_meta(db_path, "dim", str(dim))
    upsert_meta(db_path, "built_at", _utc_now_iso())
    upsert_meta(db_path, "corpus_path", str(Path(corpus_path).resolve()))
    print({"ok": True, "db": db_path, "corpus": corpus_path, "dim": dim, "inserted": inserted})


if __name__ == "__main__":
    main()
