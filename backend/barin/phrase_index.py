from __future__ import annotations

import json
import sqlite3
from array import array
from contextlib import closing
from pathlib import Path
from typing import Any


def _connect(db_path: str) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    return conn


def ensure_db(db_path: str) -> None:
    with closing(_connect(db_path)) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS meta(
                key TEXT PRIMARY KEY,
                value TEXT
            );
            CREATE TABLE IF NOT EXISTS phrases(
                id INTEGER PRIMARY KEY,
                role_id TEXT NOT NULL,
                intent TEXT NOT NULL,
                text TEXT NOT NULL,
                tags TEXT NOT NULL,
                weight REAL NOT NULL DEFAULT 1.0
            );
            CREATE TABLE IF NOT EXISTS embeddings(
                phrase_id INTEGER PRIMARY KEY,
                dim INTEGER NOT NULL,
                vec BLOB NOT NULL,
                FOREIGN KEY (phrase_id) REFERENCES phrases(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_phrases_role_intent ON phrases(role_id, intent);
            CREATE INDEX IF NOT EXISTS idx_phrases_role ON phrases(role_id);
            """
        )
        conn.commit()


def upsert_meta(db_path: str, key: str, value: str) -> None:
    ensure_db(db_path)
    with closing(_connect(db_path)) as conn:
        conn.execute(
            "INSERT INTO meta(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
        conn.commit()


def get_meta(db_path: str, key: str) -> str | None:
    ensure_db(db_path)
    with closing(_connect(db_path)) as conn:
        row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return str(row["value"]) if row else None


def load_corpus_into_db(corpus_jsonl_path: str, db_path: str) -> int:
    ensure_db(db_path)
    inserted = 0
    with closing(_connect(db_path)) as conn:
        with Path(corpus_jsonl_path).open("r", encoding="utf-8") as handle:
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
                inserted += 1 if cur.rowcount else 0
        conn.commit()
    return inserted


def save_embedding(
    db_path: str,
    phrase_id: int,
    vec: list[float],
    dim: int,
    conn: sqlite3.Connection | None = None,
) -> None:
    ensure_db(db_path)
    payload = array("f", [float(x) for x in vec]).tobytes()
    if conn is not None:
        conn.execute(
            "INSERT INTO embeddings(phrase_id, dim, vec) VALUES(?, ?, ?) "
            "ON CONFLICT(phrase_id) DO UPDATE SET dim=excluded.dim, vec=excluded.vec",
            (int(phrase_id), int(dim), payload),
        )
        return
    with closing(_connect(db_path)) as local_conn:
        local_conn.execute(
            "INSERT INTO embeddings(phrase_id, dim, vec) VALUES(?, ?, ?) "
            "ON CONFLICT(phrase_id) DO UPDATE SET dim=excluded.dim, vec=excluded.vec",
            (int(phrase_id), int(dim), payload),
        )
        local_conn.commit()


def _vec_from_blob(blob: bytes) -> list[float]:
    values = array("f")
    values.frombytes(blob)
    return [float(x) for x in values]


def _rows_to_candidates(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for row in rows:
        out.append(
            {
                "phrase_id": int(row["id"]),
                "role_id": str(row["role_id"]),
                "intent": str(row["intent"]),
                "text": str(row["text"]),
                "tags": json.loads(row["tags"] or "[]"),
                "weight": float(row["weight"]),
                "vec": _vec_from_blob(row["vec"]),
            }
        )
    return out


def iter_candidates(db_path: str, role_id: str, intent: str, limit: int) -> list[dict[str, Any]]:
    ensure_db(db_path)
    with closing(_connect(db_path)) as conn:
        rows = conn.execute(
            """
            SELECT p.id, p.role_id, p.intent, p.text, p.tags, p.weight, e.vec
            FROM phrases p
            JOIN embeddings e ON e.phrase_id = p.id
            WHERE p.role_id = ? AND p.intent = ?
            LIMIT ?
            """,
            (role_id, intent, int(limit)),
        ).fetchall()
    return _rows_to_candidates(rows)


def iter_candidates_role_only(db_path: str, role_id: str, limit: int) -> list[dict[str, Any]]:
    ensure_db(db_path)
    with closing(_connect(db_path)) as conn:
        rows = conn.execute(
            """
            SELECT p.id, p.role_id, p.intent, p.text, p.tags, p.weight, e.vec
            FROM phrases p
            JOIN embeddings e ON e.phrase_id = p.id
            WHERE p.role_id = ?
            LIMIT ?
            """,
            (role_id, int(limit)),
        ).fetchall()
    return _rows_to_candidates(rows)


def iter_candidates_global(db_path: str, limit: int) -> list[dict[str, Any]]:
    ensure_db(db_path)
    with closing(_connect(db_path)) as conn:
        rows = conn.execute(
            """
            SELECT p.id, p.role_id, p.intent, p.text, p.tags, p.weight, e.vec
            FROM phrases p
            JOIN embeddings e ON e.phrase_id = p.id
            LIMIT ?
            """,
            (int(limit),),
        ).fetchall()
    return _rows_to_candidates(rows)


def fetch_candidates_by_ids(db_path: str, phrase_ids: list[int], limit: int) -> list[dict[str, Any]]:
    if not phrase_ids:
        return []
    ensure_db(db_path)
    ordered_ids = [int(x) for x in phrase_ids[: max(1, int(limit))]]
    placeholders = ",".join("?" for _ in ordered_ids)
    with closing(_connect(db_path)) as conn:
        rows = conn.execute(
            f"""
            SELECT p.id, p.role_id, p.intent, p.text, p.tags, p.weight, e.vec
            FROM phrases p
            JOIN embeddings e ON e.phrase_id = p.id
            WHERE p.id IN ({placeholders})
            """,
            tuple(ordered_ids),
        ).fetchall()
    lookup = {int(row["id"]): row for row in rows}
    in_order = [lookup[i] for i in ordered_ids if i in lookup]
    return _rows_to_candidates(in_order)


def iter_all_embeddings(db_path: str) -> list[tuple[int, list[float]]]:
    ensure_db(db_path)
    with closing(_connect(db_path)) as conn:
        rows = conn.execute("SELECT phrase_id, vec FROM embeddings ORDER BY phrase_id ASC").fetchall()
    out: list[tuple[int, list[float]]] = []
    for row in rows:
        out.append((int(row["phrase_id"]), _vec_from_blob(row["vec"])))
    return out
