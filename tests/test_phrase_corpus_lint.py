from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from backend.tools.lint_phrase_corpus import lint_phrase_corpus


class TestPhraseCorpusLint(unittest.TestCase):
    def test_phrase_corpus_is_clean(self) -> None:
        corpus = pathlib.Path(__file__).resolve().parents[1] / "backend" / "data" / "phrase_corpus.jsonl"
        errors = lint_phrase_corpus(str(corpus))
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)

