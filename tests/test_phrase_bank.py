from __future__ import annotations

import pathlib
import random
import sys
import tempfile
import unittest
from collections import deque

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from backend.barin.phrase_bank import load_phrase_corpus, select_phrase


class TestPhraseBank(unittest.TestCase):
    def test_load_and_basic_select(self) -> None:
        bank = load_phrase_corpus()
        self.assertTrue(bank.phrases_by_role_intent.get(("barkeep", "greet")))
        self.assertTrue(bank.phrases_by_role_intent.get(("vendor", "greet")))

        rr = random.Random(7)
        barkeep = select_phrase("barkeep", "greet", rng=rr)
        vendor = select_phrase("vendor", "greet", rng=rr)
        self.assertIsInstance(barkeep, str)
        self.assertTrue(bool(barkeep))
        self.assertIsInstance(vendor, str)
        self.assertTrue(bool(vendor))

    def test_cooldown_avoidance_with_seeded_rng(self) -> None:
        rr = random.Random(1234)
        recent: deque[str] = deque(maxlen=3)
        out: list[str] = []
        for _ in range(10):
            chosen = select_phrase(
                "vendor",
                "greet",
                avoid_texts=set(recent),
                rng=rr,
            )
            self.assertIsNotNone(chosen)
            if chosen is None:
                continue
            self.assertNotIn(chosen, set(recent))
            out.append(chosen)
            recent.append(chosen)
        self.assertGreaterEqual(len(set(out)), 4)

    def test_prefer_tags_soft_bias_not_hard_filter(self) -> None:
        rr = random.Random(99)
        chosen = select_phrase(
            "barkeep",
            "question",
            prefer_tags=["tag_that_does_not_exist"],
            avoid_texts=set(),
            rng=rr,
        )
        self.assertIsInstance(chosen, str)
        self.assertTrue(bool(chosen))

    def test_avoid_tags_filters_terms_when_non_terms_exist(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            corpus = pathlib.Path(td) / "phrases.jsonl"
            corpus.write_text(
                "\n".join(
                    [
                        '{"role_id":"vendor","intent":"greet","text":"Hold period ends at closing.","tags":["terms"],"weight":1.0}',
                        '{"role_id":"vendor","intent":"greet","text":"State your business.","tags":["opening","clipped"],"weight":1.0}',
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            rr = random.Random(7)
            chosen = select_phrase(
                "vendor",
                "greet",
                avoid_tags=["terms"],
                rng=rr,
                path=str(corpus),
            )
            self.assertEqual(chosen, "State your business.")


if __name__ == "__main__":
    unittest.main(verbosity=2)
