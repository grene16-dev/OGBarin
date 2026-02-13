from __future__ import annotations

import unittest

from backend.barin.engine import _has_speaker_prefix, _strip_speaker_prefix


class TestOutputPrefixSafety(unittest.TestCase):
    def test_strip_speaker_prefix_generic_roles(self) -> None:
        self.assertEqual(_strip_speaker_prefix("Vendor: Terms are terms."), "Terms are terms.")
        self.assertEqual(_strip_speaker_prefix("Librarian: Quiet, please."), "Quiet, please.")

    def test_has_speaker_prefix_guard(self) -> None:
        self.assertTrue(_has_speaker_prefix("Barin: I am listening."))
        self.assertFalse(_has_speaker_prefix("10:30 was when it started."))


if __name__ == "__main__":
    unittest.main(verbosity=2)
