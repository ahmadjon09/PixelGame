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
from tools.aether_sim.triggers import TriggerMap
from tools.aether_sim.worldgen import Anchor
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
    # The act's locations, placed on the harness room's walkable floor. The ids
    # match the quest targets, which is what the director keys on.
    sim.triggers = TriggerMap.from_anchors(
        [
            Anchor("verdant_gate", 4, 2, radius=1),
            Anchor("beacon_panel", 15, 2, radius=1),
            Anchor("guardian_arena", 10, 8, radius=2),
        ]
    )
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


def _walk_to(sim: Sim, tile_x: int, tile_y: int, limit: int = 600) -> list[str]:
    """Walk the player to a tile with real movement, returning the events seen.

    Greedy walking, one axis at a time, with a wall check: `harness_room` has two
    small blocks, and a naive diagonal walker stalls on their corners (it did, at
    (13, 8)). If an axis is blocked, the other one is tried; if both are blocked the
    walk fails loudly rather than looping until the limit.
    """
    events: list[str] = []
    for _ in range(limit):
        cx, cy = sim.world.tile_at(sim.player.pos)
        if (cx, cy) == (tile_x, tile_y):
            return events
        step_x = (tile_x > cx) - (tile_x < cx)
        step_y = (tile_y > cy) - (tile_y < cy)
        # Prefer the axis that still has ground to cover and is walkable.
        attempts = [(step_x, 0), (0, step_y)] if abs(tile_x - cx) >= abs(tile_y - cy) else [(0, step_y), (step_x, 0)]
        moved = False
        for mx, my in attempts:
            if not mx and not my:
                continue
            nx, ny = cx + mx, cy + my
            if 0 <= nx < sim.world.width and 0 <= ny < sim.world.height and not sim.world.is_solid_tile(nx, ny):
                events.extend(sim.step(Intent(move_x=mx, move_y=my)))
                moved = True
                break
        if not moved:
            raise AssertionError(
                f"the walk to {(tile_x, tile_y)} is blocked at {(cx, cy)}"
            )
    raise AssertionError(f"the walk to {(tile_x, tile_y)} never arrived from {sim.world.tile_at(sim.player.pos)}")


def test_act_one_can_be_played_from_start_to_finish() -> None:
    log = QuestLog()
    log.accept(QUESTS.get("v01_beacon"))
    sim = _sim(log)

    # 1. Leave the Sanctuary and reach the Verdant gate - by walking there.
    events = _walk_to(sim, 4, 2)
    assert "reached_verdant_gate" in events, "walking to the gate produced no event"
    # 2. Talk to Saro.
    _talk(sim, "npc_saro_act1")
    # 3. Repair the beacon - again by walking, not by teleport.
    events = _walk_to(sim, 15, 2)
    assert "reached_beacon_panel" in events, "walking to the beacon produced no event"
    assert "v01_beacon" in log.completed, "quest 1 did not close"
    assert log.is_active("v02_shards")

    # 4. Collect the three shards through real pickups.
    for shard in ("shard_woods", "shard_ruins", "shard_river"):
        sim.pickups.append(Pickup(item_id=shard, count=1, pos=sim.player.pos))
        for _ in range(3):
            sim.step(Intent())
    assert "v02_shards" in log.completed, "the shard quest did not close"
    assert log.is_active("v03_map")

    # 5. Find Mira, then collect her map fragments.
    # The talk has to come first: `find_mira` is a `talk_to` objective, and the
    # fragments she asks for are the *other* objective. Collecting first and talking
    # afterwards happens to work too, but the story order is ask-then-fetch.
    _talk(sim, "npc_mira_act1")
    for _ in range(3):
        sim.pickups.append(Pickup(item_id="map_fragment_mira", count=1, pos=sim.player.pos))
        for _ in range(3):
            sim.step(Intent())
    assert "v03_map" in log.completed, "the map quest did not close"
    assert log.is_active("v04_guardian")

    # 6. Walk to the arena and kill the Forest Guardian.
    events = _walk_to(sim, 10, 8)
    assert "reached_guardian_arena" in events, "walking to the arena produced no event"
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

    # 7. Return to the beacon and choose the map's fate - on foot.
    assert log.is_active("v05_binding"), "the final quest was never offered"
    sim.boss = None
    _walk_to(sim, 15, 2)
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
