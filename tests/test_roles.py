from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from backend.barin.engine import create_runtime, orchestrate_turn
from backend.barin.role_contract import RolePlugin
from backend.barin.roles import BarkeepRole, VendorRole


class TestRolePlugins(unittest.TestCase):
    def setUp(self) -> None:
        self.roles_fixture: dict[str, RolePlugin] = {
            "barkeep": BarkeepRole(),
            "vendor": VendorRole(),
        }

    def test_orchestrate_turn_distinct_role_behavior(self) -> None:
        barkeep_runtime = create_runtime(role_plugin=self.roles_fixture["barkeep"], persist_enabled=False)
        vendor_runtime = create_runtime(role_plugin=self.roles_fixture["vendor"], persist_enabled=False)
        session_id = "shared-role-session"

        barkeep_result = orchestrate_turn(
            barkeep_runtime,
            npc_id="ogbarin",
            player_id="role_fixture_user",
            text="why does this matter?",
            session_id=session_id,
            seed=123,
            include_greeting=True,
            role_plugin=self.roles_fixture["barkeep"],
        )
        vendor_result = orchestrate_turn(
            vendor_runtime,
            npc_id="ogvendor",
            player_id="role_fixture_user",
            text="why does this matter?",
            session_id=session_id,
            seed=123,
            include_greeting=True,
            role_plugin=self.roles_fixture["vendor"],
        )

        self.assertTrue(any(line.startswith("Barkeep:") for line in barkeep_result.lines))
        self.assertTrue(any(line.startswith("Vendor:") for line in vendor_result.lines))
        self.assertEqual(barkeep_result.debug.get("last_intent"), "question")
        self.assertEqual(vendor_result.debug.get("last_intent"), "smalltalk")
        self.assertNotEqual(barkeep_result.lines, vendor_result.lines)

    def test_npc_relationship_state_is_isolated(self) -> None:
        runtime = create_runtime(role_plugin=self.roles_fixture["barkeep"], persist_enabled=False)
        player_id = "shared_player"

        a = orchestrate_turn(
            runtime,
            npc_id="ogbarin",
            player_id=player_id,
            text="please, thank you. i understand.",
            session_id="npc-a-s1",
            seed=7,
            include_greeting=True,
            role_plugin=self.roles_fixture["barkeep"],
        )
        b = orchestrate_turn(
            runtime,
            npc_id="ogvendor",
            player_id=player_id,
            text="hello there traveler",
            session_id="npc-b-s1",
            seed=7,
            include_greeting=True,
            role_plugin=self.roles_fixture["barkeep"],
        )

        self.assertNotEqual(a.debug.get("trust"), b.debug.get("trust"))
        self.assertIn("ogbarin:shared_player", runtime.mind.players)
        self.assertIn("ogvendor:shared_player", runtime.mind.players)

    def test_vendor_voice_diverges_from_barkeep_scaffolding(self) -> None:
        vendor_runtime = create_runtime(role_plugin=self.roles_fixture["vendor"], persist_enabled=False)
        result = orchestrate_turn(
            vendor_runtime,
            npc_id="ogvendor",
            player_id="vendor_voice_user",
            text="hello",
            session_id="vendor-voice-s1",
            seed=123,
            include_greeting=True,
            role_plugin=self.roles_fixture["vendor"],
        )
        out = "\n".join(result.lines)
        self.assertNotIn("You didn't knock.", out)
        self.assertNotIn("I listen longer than most", out)
        self.assertTrue(any(line.startswith("Vendor:") for line in result.lines))

    def test_vendor_haggle_stance_is_explicit(self) -> None:
        vendor_runtime = create_runtime(role_plugin=self.roles_fixture["vendor"], persist_enabled=False)
        warm = orchestrate_turn(
            vendor_runtime,
            npc_id="ogvendor",
            player_id="vendor_haggle_user",
            text="hello",
            session_id="vendor-haggle-s1",
            seed=123,
            include_greeting=True,
            role_plugin=self.roles_fixture["vendor"],
        )
        result = orchestrate_turn(
            vendor_runtime,
            npc_id="ogvendor",
            player_id="vendor_haggle_user",
            text="I'll pay half.",
            session_id=warm.session_id,
            seed=123,
            include_greeting=True,
            role_plugin=self.roles_fixture["vendor"],
        )
        out = "\n".join(result.lines)
        self.assertTrue(
            any(
                s in out.lower()
                for s in [
                    "terms",
                    "price",
                    "discount",
                    "cheaper",
                    "margin",
                    "scope",
                    "volume",
                    "tradeoffs",
                    "half",
                    "cost",
                    "risk",
                    "math",
                    "cut",
                    "payment",
                    "cash",
                    "bundle",
                    "delivery",
                    "quantity",
                    "counteroffer",
                    "desperation",
                    "warranty",
                    "guarantees",
                    "leverage",
                    "commitment",
                    "concession",
                ]
            ),
            "Expected a deterministic vendor haggle stance line.",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
