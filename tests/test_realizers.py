from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from backend.barin.engine import create_runtime, orchestrate_turn
from backend.barin.roles import BarkeepRole, VendorRole


class TestRealizers(unittest.TestCase):
    def test_deterministic_realizer_baseline_signature(self) -> None:
        runtime = create_runtime(role_plugin=BarkeepRole(), realizer_mode="deterministic", persist_enabled=False)
        result = orchestrate_turn(
            runtime,
            npc_id="ogbarin",
            player_id="realizer_det_user",
            text="why does this matter?",
            session_id="realizer-det-s1",
            seed=123,
            include_greeting=True,
            role_plugin=BarkeepRole(),
        )
        out = "\n".join(result.lines)
        self.assertTrue(any(line.startswith("Barkeep:") for line in result.lines))
        self.assertTrue(len(out.strip()) > 0)

    def test_paraphrase_mode_adds_variety_and_respects_cooldown(self) -> None:
        det_runtime = create_runtime(role_plugin=BarkeepRole(), realizer_mode="deterministic", persist_enabled=False)
        para_runtime = create_runtime(role_plugin=BarkeepRole(), realizer_mode="paraphrase", persist_enabled=False)

        det = orchestrate_turn(
            det_runtime,
            npc_id="ogbarin",
            player_id="realizer_var_user",
            text="why does this matter?",
            session_id="realizer-var-s1",
            seed=77,
            include_greeting=True,
            role_plugin=BarkeepRole(),
        )
        para = orchestrate_turn(
            para_runtime,
            npc_id="ogbarin",
            player_id="realizer_var_user",
            text="why does this matter?",
            session_id="realizer-var-s1",
            seed=77,
            include_greeting=True,
            role_plugin=BarkeepRole(),
        )
        self.assertNotEqual("\n".join(det.lines), "\n".join(para.lines))

        p1 = orchestrate_turn(
            para_runtime,
            npc_id="ogbarin",
            player_id="realizer_var_user",
            text="why does this matter?",
            session_id="realizer-var-s2",
            seed=77,
            include_greeting=False,
            role_plugin=BarkeepRole(),
        )
        p2 = orchestrate_turn(
            para_runtime,
            npc_id="ogbarin",
            player_id="realizer_var_user",
            text="why does this matter?",
            session_id="realizer-var-s2",
            seed=77,
            include_greeting=False,
            role_plugin=BarkeepRole(),
        )
        self.assertNotEqual("\n".join(p1.lines), "\n".join(p2.lines))

    def test_vendor_under_paraphrase_no_barkeep_bleed(self) -> None:
        runtime = create_runtime(role_plugin=VendorRole(), realizer_mode="paraphrase", persist_enabled=False)
        result = orchestrate_turn(
            runtime,
            npc_id="ogvendor",
            player_id="realizer_vendor_user",
            text="hello",
            session_id="realizer-vendor-s1",
            seed=99,
            include_greeting=True,
            role_plugin=VendorRole(),
        )
        out = "\n".join(result.lines)
        self.assertNotIn("You didn't knock.", out)
        self.assertNotIn("I listen longer than most", out)
        self.assertTrue(any(line.startswith("Vendor:") for line in result.lines))

    def test_paraphrase_cooldown_prevents_back_to_back_repeats(self) -> None:
        runtime = create_runtime(role_plugin=BarkeepRole(), realizer_mode="paraphrase", persist_enabled=False)
        r1 = orchestrate_turn(
            runtime,
            npc_id="ogbarin",
            player_id="realizer_cd_user",
            text="why does this matter?",
            session_id="realizer-cd-s1",
            seed=321,
            include_greeting=False,
            role_plugin=BarkeepRole(),
        )
        r2 = orchestrate_turn(
            runtime,
            npc_id="ogbarin",
            player_id="realizer_cd_user",
            text="why does this matter?",
            session_id="realizer-cd-s1",
            seed=321,
            include_greeting=False,
            role_plugin=BarkeepRole(),
        )
        self.assertNotEqual("\n".join(r1.lines), "\n".join(r2.lines))


if __name__ == "__main__":
    unittest.main(verbosity=2)
