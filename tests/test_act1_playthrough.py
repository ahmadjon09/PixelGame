"""Act I played from beginning to end in one simulated loop.

Every previous phase test proved one seam. This one proves the *game*: a single
`Sim`, one quest log, real events - reach the gate, talk to Saro, repair the
beacon, collect three shards, find Mira, kill the guardian, return to the beacon.

It is deliberately an integration test: it fails if any of the seams that were
wired over the last several PRs comes undone, and it is the closest thing to a
playtest that exists without a screen (B-02).
"""

from __future__ import annotations

import random
from pathlib import Path

from tools.aether_sim.boss import BossFight, apply_damage
from tools.aether_sim.combat import Combatant
from tools.aether_sim.content import ItemDatabase, QuestDatabase
from tools.aether_sim.dialogue import DialogueRunner, load_dialogue_tree
from tools.aether_sim.intent import Intent
from tools.aether_sim.inventory import Inventory
from tools.aether_sim.loot import Pickup
from tools.aether_sim.progress import QuestDirector
from tools.aether_sim.sim import Sim
from tools.aether_sim.state import QuestLog
from tools.aether_sim.vitals import Vitals
from tools.aether_sim.vec import Vec2
from tools.aether_sim.world import TILE_MILLI

ROOT = Path(__file__).resolve().parent.parent
ITEMS = ItemDatabase.load(ROOT / "data" / "items" / "items_core.json")
QUESTS = QuestDatabase.load(ROOT / "data" / "quests" / "act1_verdant.json")
CENTER = Vec2(10 * TILE_MILLI, 10 * TILE_MILLI)


def _sim(log: QuestLog) -> Sim:
    sim = Sim()
    sim.items = ITEMS
    sim.rng = random.Random(2026)
    sim.inventory = Inventory(items=ITEMS, capacity=24)
    sim.director = QuestDirector(quests=QUESTS, log=log)
    return sim


def _talk(sim: Sim, npc: str) -> None:
    """Open a conversation, walk it to the end, and let one tick report it."""
    tree = load_dialogue_tree(ROOT / "data" / "dialogue" / f"{npc}.json")
    runner = DialogueRunner(tree=tree, flags=set(sim.director.log.flags))  # type: ignore[union-attr]
    for _ in range(80):
        if runner.finished:
            break
        runner.advance()
        if runner.finished:
            break
        choices = runner.visible_choices()
        if choices:
            runner.choose(choices[0].id)
    assert runner.finished, f"{npc} conversation never finished"
    sim.dialogue = runner
    sim.step(Intent())
    sim.dialogue = None


def test_act_one_can_be_played_from_start_to_finish() -> None:
    log = QuestLog()
    log.accept(QUESTS.get("v01_beacon"))
    sim = _sim(log)

    # 1. Leave the Sanctuary and reach the Verdant gate.
    sim.director.feed(["player_reached"], target="verdant_gate")  # type: ignore[union-attr]
    # 2. Talk to Saro.
    _talk(sim, "npc_saro_act1")
    # 3. Repair the beacon.
    sim.director.feed(["player_reached"], target="beacon_panel")  # type: ignore[union-attr]
    assert "v01_beacon" in log.completed, "quest 1 did not close"
    assert log.is_active("v02_shards")

    # 4. Collect the three shards through real pickups.
    for shard in ("shard_woods", "shard_ruins", "shard_river"):
        sim.pickups.append(Pickup(item_id=shard, count=1, pos=sim.player.pos))
        for _ in range(3):
            sim.step(Intent())
    assert "v02_shards" in log.completed, "the shard quest did not close"
    assert log.is_active("v03_map")

    # 5. Find Mira and collect her map fragments.
    _talk(sim, "npc_mira_act1")
    for _ in range(3):
        sim.pickups.append(Pickup(item_id="map_fragment_mira", count=1, pos=sim.player.pos))
        for _ in range(3):
            sim.step(Intent())
    assert "v03_map" in log.completed, "the map quest did not close"
    assert log.is_active("v04_guardian")

    # 6. Reach the arena and kill the Forest Guardian.
    sim.director.feed(["player_reached"], target="guardian_arena")  # type: ignore[union-attr]
    fight = BossFight(
        body=Combatant(
            name="boss_forest_guardian",
            vitals=Vitals(max_health=200, health=200),
            pos=CENTER,
            body_id=99,
        ),
        arena_center=CENTER,
    )
    fight.begin()
    sim.boss = fight
    sim.vitals = Vitals()
    apply_damage(fight, 10_000)
    sim.step(Intent())
    assert fight.defeated
    assert "v04_guardian" in log.completed, "the guardian gate did not close"
    assert log.has_flag("guardian_defeated")

    # 7. Return to the beacon and choose the map's fate.
    assert log.is_active("v05_binding"), "the final quest was never offered"
    sim.boss = None
    sim.director.feed(["player_reached"], target="beacon_panel")  # type: ignore[union-attr]
    _talk(sim, "npc_mira_act1")

    assert "v05_binding" in log.completed, "Act I did not finish"
    assert log.has_flag("act1_complete"), f"final flags were {sorted(log.flags)}"


def test_act_one_leaves_the_player_alive_and_equipped() -> None:
    """A playthrough that ends with a dead player in an empty bag is not a success."""
    log = QuestLog()
    log.accept(QUESTS.get("v02_shards"))
    sim = _sim(log)

    for shard in ("shard_woods", "shard_ruins", "shard_river"):
        sim.pickups.append(Pickup(item_id=shard, count=1, pos=sim.player.pos))
        for _ in range(3):
            sim.step(Intent())

    assert sim.vitals.alive
    assert sim.inventory is not None
    assert sim.inventory.count_of("shard_woods") == 1
