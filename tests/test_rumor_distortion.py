import random
import unittest

from backend.barin.rumor_distortion import (
    choose_distortion_tier,
    distort_rumor_text,
)


class TestRumorDistortion(unittest.TestCase):
    def test_deterministic_with_seeded_rng(self) -> None:
        text = "A name like yours traveled faster than you did."
        a = distort_rumor_text(text, tier="mythic", confidence=0.25, rng=random.Random(7))
        b = distort_rumor_text(text, tier="mythic", confidence=0.25, rng=random.Random(7))
        self.assertEqual(a, b)

    def test_tier_behavior_clean_vs_mythic(self) -> None:
        text = "A name like yours traveled faster than you did."
        clean = distort_rumor_text(text, tier="clean", confidence=0.9, rng=random.Random(2))
        mythic = distort_rumor_text(text, tier="mythic", confidence=0.25, rng=random.Random(2))
        self.assertEqual(clean, text)
        self.assertTrue(
            any(mythic.startswith(prefix) for prefix in ("People say", "I've heard", "Word is", "By the sound of it,")),
            f"Expected hedge marker in mythic output, got: {mythic}",
        )

    def test_safety_non_empty_and_reasonable_cap(self) -> None:
        text = "This happened at the northern gate, just after dusk, with two witnesses standing close by."
        out = distort_rumor_text(text, tier="mythic", confidence=0.2, rng=random.Random(3))
        self.assertTrue(out.strip())
        self.assertLessEqual(len(out), min(220, max(40, len(text) * 2)))

    def test_vendor_default_tier_avoids_mythic_without_myth_layer(self) -> None:
        tier = choose_distortion_tier(confidence=0.2, memory_layer="long", role_id="vendor")
        self.assertEqual(tier, "slanted")


if __name__ == "__main__":
    unittest.main()
