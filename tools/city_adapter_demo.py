from __future__ import annotations

from pathlib import Path

from backend.city_integration.city_adapter import CityAdapter
from backend.city_integration.npc_registry import NPCDefinition, NPCRegistry


def build_city_npc_system(base_data_dir: str) -> CityAdapter:
    registry = NPCRegistry(base_data_dir=base_data_dir)

    registry.register(
        NPCDefinition(
            npc_id="barin_slum_barkeep",
            display_name="Barin",
            role_id="barkeep",
            faction_id="slumwardens",
            inventory_seed="empty_bar",
            personality_tags=["guarded", "prestige_snark", "designer_language"],
        )
    )
    registry.register(
        NPCDefinition(
            npc_id="archive_librarian_01",
            display_name="Kestrel",
            role_id="librarian",
            faction_id="slumwardens",
            inventory_seed="paper_keys",
            personality_tags=["precise", "quiet_power", "archivist"],
        )
    )
    registry.register(
        NPCDefinition(
            npc_id="market_vendor_01",
            display_name="Della",
            role_id="vendor",
            faction_id="marketguild",
            inventory_seed="scrap_goods",
            personality_tags=["transactional", "slick", "numbers_first"],
        )
    )
    return CityAdapter(registry=registry)


def demo_run() -> None:
    adapter = build_city_npc_system(str(Path("backend/data/npcs")))

    adapter.handle_event(
        "PLAYER_ARRIVAL_ARTIFACT",
        {
            "player_id": "city_demo_player",
            "npc_id": "barin_slum_barkeep",
            "faction_id": "slumwardens",
            "micro_territory": {"type": "crate", "location": "slum_7", "visibility": "public"},
            "seed": 9,
        },
    )
    adapter.handle_event(
        "TRUST_CHANGED",
        {
            "player_id": "city_demo_player",
            "npc_id": "barin_slum_barkeep",
            "old_trust": -0.20,
            "new_trust": 0.15,
            "seed": 5,
        },
    )
    adapter.share_faction_rumor(
        faction_id="slumwardens",
        player_id="city_demo_player",
        from_npc_id="barin_slum_barkeep",
        to_npc_id="archive_librarian_01",
        seed=2,
        known_players=["city_demo_player", "other_real_player"],
    )

    talk1 = adapter.talk_to_npc(
        player_id="city_demo_player",
        npc_id="barin_slum_barkeep",
        text="who are you",
        session_id="city-demo-s1",
        seed=17,
    )
    talk2 = adapter.talk_to_npc(
        player_id="city_demo_player",
        npc_id="archive_librarian_01",
        text="what do you know about me",
        session_id="city-demo-s2",
        seed=17,
    )

    print("talk1", talk1["lines"])
    print("talk2", talk2["lines"])


if __name__ == "__main__":
    demo_run()
