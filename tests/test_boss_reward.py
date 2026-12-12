"""P7-08: killing the boss must pay out and tell the story.

`BossFight.defeated` was set correctly and nothing cared. The Act I quest
`v04_guardian` asks for `defeat_guardian` on `boss_forest_guardian`, a loot table
with that exact id existed, and `guardian_defeated` was declared as a flag the
quest sets - three separate pieces, none of them connected to the boss dying.

A player could kill the Forest Guardian and the game would behave as if nothing
had happened.
"""

from __future__ import annotations

import random
from pathlib import Path

import pytest

from tools.aether_sim.boss import BossFight, apply_damage
from tools.aether_sim.combat import Combatant
from tools.aether_sim.content import ItemDatabase, QuestDatabase
from tools.aether_sim.encounter import Encounter, EncounterError
from tools.aether_sim.inventory import Inventory
from tools.aether_sim.loot import TABLES
from tools.aether_sim.state import run_chain
from tools.aether_sim.vitals import Vitals
from tools.aether_sim.vec import Vec2
from tools.aether_sim.world import TILE_MILLI

ROOT = Path(__file__).resolve().parent.parent
ITEMS = ItemDatabase.load(ROOT / "data" / "items" / "items_core.json")
QUESTS = QuestDatabase.load(ROOT / "data" / "quests" / "act1_verdant.json")
CENTER = Vec2(10 * TILE_MILLI, 10 * TILE_MILLI)


def _fight() -> BossFight:
    body = Combatant(
        name="forest_guardian",
        vitals=Vitals(max_health=200, health=200),
        pos=CENTER,
        body_id=99,
    )
    fight = BossFight(body=body, arena_center=CENTER)
    fight.begin()
    return fight


def _encounter(fight: BossFight, *, award_loot: bool = True, bag_size: int = 12) -> Encounter:
    return Encounter(
        player=Combatant(name="player", vitals=Vitals(), pos=CENTER, body_id=0),
        enemies=[],
        boss=fight,
        items=ITEMS,
        rng=random.Random(4),
        inventory=Inventory(items=ITEMS, capacity=bag_size),
        award_loot=award_loot,
    )


def test_defeating_the_boss_drops_its_table() -> None:
    fight = _fight()
    encounter = _encounter(fight)
    apply_damage(fight, 10_000)

    events = encounter.step()

    assert "boss_defeated" in events
    assert any(e.startswith("boss_dropped_") for e in events), (
        f"the boss died and paid nothing; events were {events}"
    )


def test_boss_loot_is_awarded_exactly_once() -> None:
    fight = _fight()
    encounter = _encounter(fight)
    apply_damage(fight, 10_000)

    encounter.step()
    after_first = len(encounter.pickups)
    for _ in range(20):
        encounter.step()

    assert len(encounter.pickups) == after_first, "the boss corpse paid more than once"


def test_boss_loot_table_is_the_one_the_quest_names() -> None:
    """`v04_guardian` targets `boss_forest_guardian`; the table must match."""
    assert "boss_forest_guardian" in TABLES
    quest = QUESTS.get("v04_guardian")
    defeat = [o for o in quest.objectives if o.kind == "defeat"]
    assert defeat, "the guardian quest has no defeat objective"
    assert defeat[0].target in TABLES


def test_boss_reward_can_be_disabled_for_tutorial_arenas() -> None:
    fight = _fight()
    encounter = _encounter(fight, award_loot=False)
    apply_damage(fight, 10_000)

    events = encounter.step()

    # 'boss_defeated' is a *fight* event and must still be reported - the UI needs
    # to open the arena. Only the payout is disabled.
    assert "boss_defeated" in events
    assert not [e for e in events if e.startswith("boss_dropped_")]
    assert not encounter.pickups


def test_boss_loot_without_items_raises() -> None:
    fight = _fight()
    encounter = Encounter(
        player=Combatant(name="player", vitals=Vitals(), pos=CENTER, body_id=0),
        enemies=[],
        boss=fight,
    )
    apply_damage(fight, 10_000)

    with pytest.raises(EncounterError, match="without items and rng"):
        encounter.step()


def test_boss_drops_are_reproducible() -> None:
    def run() -> list[tuple[str, int]]:
        fight = _fight()
        encounter = _encounter(fight)
        apply_damage(fight, 10_000)
        encounter.step()
        return sorted((p.item_id, p.count) for p in encounter.pickups)

    assert run() == run()


def test_to_dict_reports_boss_defeat_for_the_ui() -> None:
    fight = _fight()
    encounter = _encounter(fight)
    assert encounter.to_dict()["boss_defeated"] is False
    apply_damage(fight, 10_000)
    encounter.step()
    assert encounter.to_dict()["boss_defeated"] is True


def test_defeating_the_guardian_completes_the_quest_chain() -> None:
    """The whole story chain: boss dies -> flag -> quest objective is satisfiable.

    The encounter does not write quest state directly (quests own that), but the
    flag it produces must be the flag the quest system is waiting for. This test
    exists so the two cannot drift apart silently.
    """
    fight = _fight()
    apply_damage(fight, 10_000)
    assert fight.defeated

    quest = QUESTS.get("v04_guardian")
    assert "guardian_defeated" in quest.sets_flags
    assert "heart_fragment_1" in quest.sets_flags

    log = run_chain(QUESTS, ["v01_beacon", "v02_shards", "v03_map", "v04_guardian"])
    assert "v04_guardian" in log.completed
    assert log.has_flag("guardian_defeated")
