from __future__ import annotations

import json
import pathlib
import sqlite3
import sys
import tempfile
import time
import unittest
from contextlib import contextmanager
from contextlib import closing
from pathlib import Path
import gc
import shutil

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from backend.barin.corpus_hash import compute_file_hash
from backend.barin.embeddings import embed_text
from backend.barin.engine import create_runtime, orchestrate_turn
from backend.barin.phrase_index import ensure_db, save_embedding, upsert_meta
from backend.barin.realizers.retrieval import RetrievalRealizer
from backend.barin.retrieval_pipeline import retrieve_phrase_lines
from backend.barin.roles import BarkeepRole, VendorRole


@contextmanager
def _temp_workspace() -> Path:
    root = Path(tempfile.mkdtemp(prefix="ogbarin_retr_"))
    try:
        yield root
    finally:
        gc.collect()
        for _ in range(3):
            try:
                shutil.rmtree(root, ignore_errors=False)
                break
            except PermissionError:
                time.sleep(0.05)
        else:
            shutil.rmtree(root, ignore_errors=True)


def _build_test_db(db_path: Path, corpus_path: Path, dim: int = 256) -> None:
    ensure_db(str(db_path))
    with closing(sqlite3.connect(str(db_path))) as conn:
        conn.execute("DELETE FROM embeddings")
        conn.execute("DELETE FROM phrases")
        with corpus_path.open("r", encoding="utf-8") as handle:
            for raw in handle:
                line = raw.strip()
                if not line:
                    continue
                item = json.loads(line)
                cur = conn.execute(
                    "INSERT INTO phrases(role_id, intent, text, tags, weight) VALUES(?, ?, ?, ?, ?)",
                    (
                        str(item["role_id"]),
                        str(item["intent"]),
                        str(item["text"]),
                        json.dumps(item.get("tags", []), ensure_ascii=True),
                        float(item.get("weight", 1.0)),
                    ),
                )
                phrase_id = int(cur.lastrowid)
                save_embedding(
                    str(db_path),
                    phrase_id,
                    embed_text(str(item["text"]), dim=dim),
                    dim,
                    conn=conn,
                )
        conn.commit()
    upsert_meta(str(db_path), "corpus_hash", compute_file_hash(corpus_path))
    upsert_meta(str(db_path), "dim", str(dim))
    upsert_meta(str(db_path), "corpus_path", str(corpus_path.resolve()))


class TestPhraseRetrieval(unittest.TestCase):
    def test_determinism_same_seed_same_output(self) -> None:
        with _temp_workspace() as base:
            corpus = Path("tests/data/test_phrase_corpus.jsonl").resolve()
            db_path = base / "phrases.sqlite"
            _build_test_db(db_path, corpus)

            realizer = RetrievalRealizer(mode="baseline", db_path=str(db_path), corpus_path=str(corpus))
            runtime = create_runtime(role_plugin=BarkeepRole(), text_realizer=realizer, realizer_mode="retrieval", persist_enabled=False)
            a = orchestrate_turn(
                runtime,
                npc_id="ogbarin",
                player_id="retrieval_seed_user_a",
                text="why does this matter?",
                session_id="retrieval-seed-s1a",
                seed=9,
                include_greeting=False,
                role_plugin=BarkeepRole(),
            )
            runtime2 = create_runtime(role_plugin=BarkeepRole(), text_realizer=realizer, realizer_mode="retrieval", persist_enabled=False)
            b = orchestrate_turn(
                runtime2,
                npc_id="ogbarin",
                player_id="retrieval_seed_user_b",
                text="why does this matter?",
                session_id="retrieval-seed-s1b",
                seed=9,
                include_greeting=False,
                role_plugin=BarkeepRole(),
            )
            self.assertEqual(a.lines, b.lines)

    def test_cooldown_prevents_immediate_repeat(self) -> None:
        with _temp_workspace() as base:
            corpus = Path("tests/data/test_phrase_corpus.jsonl").resolve()
            db_path = base / "phrases.sqlite"
            _build_test_db(db_path, corpus)

            first = retrieve_phrase_lines(
                db_path=str(db_path),
                role_id="vendor",
                intent="greet",
                query_text="hello",
                banned_phrases=[],
                recent_lines=[],
                seed=0,
                dim=256,
                top_k=16,
            )
            second = retrieve_phrase_lines(
                db_path=str(db_path),
                role_id="vendor",
                intent="greet",
                query_text="hello",
                banned_phrases=list(first["lines"]),
                recent_lines=list(first["lines"]),
                seed=0,
                dim=256,
                top_k=16,
            )
            self.assertTrue(first["lines"])
            self.assertTrue(second["lines"])
            self.assertNotEqual(first["lines"][0], second["lines"][0])

    def test_role_separation_vendor_does_not_pull_barkeep_lines(self) -> None:
        with _temp_workspace() as base:
            corpus = Path("tests/data/test_phrase_corpus.jsonl").resolve()
            db_path = base / "phrases.sqlite"
            _build_test_db(db_path, corpus)

            picked = retrieve_phrase_lines(
                db_path=str(db_path),
                role_id="vendor",
                intent="question",
                query_text="vendor question",
                banned_phrases=[],
                recent_lines=[],
                seed=1,
                dim=256,
                top_k=16,
            )
            out = "\n".join(picked["lines"])
            self.assertIn("Vendor:", out)
            self.assertNotIn("Barkeep:", out)

    def test_banned_phrase_filtering(self) -> None:
        with _temp_workspace() as base:
            corpus = Path("tests/data/test_phrase_corpus.jsonl").resolve()
            db_path = base / "phrases.sqlite"
            _build_test_db(db_path, corpus)

            picked = retrieve_phrase_lines(
                db_path=str(db_path),
                role_id="vendor",
                intent="greet",
                query_text="hello",
                banned_phrases=["Vendor: Do not touch anything."],
                recent_lines=[],
                seed=0,
                dim=256,
                top_k=16,
            )
            self.assertNotIn("Vendor: Do not touch anything.", "\n".join(picked["lines"]))

    def test_missing_db_falls_back_to_deterministic(self) -> None:
        realizer = RetrievalRealizer(
            mode="baseline",
            db_path=str(Path("tests/data/missing_phrases.sqlite")),
            corpus_path=str(Path("tests/data/test_phrase_corpus.jsonl").resolve()),
        )
        runtime = create_runtime(role_plugin=BarkeepRole(), text_realizer=realizer, realizer_mode="retrieval", persist_enabled=False)
        result = orchestrate_turn(
            runtime,
            npc_id="ogbarin",
            player_id="fallback_user",
            text="why does this matter?",
            session_id="fallback-s1",
            seed=3,
            include_greeting=False,
            role_plugin=BarkeepRole(),
        )
        self.assertEqual(result.meta.get("realizer_mode_used"), "deterministic")
        self.assertEqual(result.meta.get("fallback_reason"), "db_missing")

    def test_hash_mismatch_reports_and_falls_back(self) -> None:
        with _temp_workspace() as base:
            corpus = base / "test_phrase_corpus.jsonl"
            corpus.write_text(Path("tests/data/test_phrase_corpus.jsonl").read_text(encoding="utf-8"), encoding="utf-8")
            db_path = base / "phrases.sqlite"
            _build_test_db(db_path, corpus)
            # mutate corpus after DB build -> hash mismatch
            with corpus.open("a", encoding="utf-8") as handle:
                handle.write(
                    '\n{"role_id":"vendor","intent":"greet","text":"Vendor: New line.","tags":["vendor"],"weight":1.0}\n'
                )

            realizer = RetrievalRealizer(mode="fast", db_path=str(db_path), corpus_path=str(corpus))
            runtime = create_runtime(role_plugin=VendorRole(), text_realizer=realizer, realizer_mode="retrieval_fast", persist_enabled=False)
            result = orchestrate_turn(
                runtime,
                npc_id="ogvendor",
                player_id="hash_mismatch_user",
                text="what are your terms?",
                session_id="hash-mismatch-s1",
                seed=6,
                include_greeting=False,
                role_plugin=VendorRole(),
            )
            self.assertEqual(result.meta.get("fallback_reason"), "corpus_hash_mismatch")
            self.assertEqual(result.meta.get("realizer_mode_used"), "deterministic")


if __name__ == "__main__":
    unittest.main(verbosity=2)
