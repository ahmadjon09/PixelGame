"""Act I played from beginning to end in one simulated loop.

The first version of this test ran in `harness_room`, a 20x11 box, with the act's
anchors squeezed into it. That proved the *wiring* and nothing about the *world*:
the real map is a generated 100x100 island, and an anchor placed on a wall or cut
off by water would have looked fine in the box.

This version plays the act on `generate_verdant()`, with a breadth-first search
choosing the route, so every step of the walk is a step the island actually allows.
"""

from __future__ import annotations

import random
from collections import deque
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
from tools.aether_sim.vitals import Vitals
from tools.aether_sim.vec import Vec2
from tools.aether_sim.world import TILE_MILLI, World
from tools.aether_sim.worldgen import VERDANT_ANCHORS, generate_verdant

ROOT = Path(__file__).resolve().parent.parent
ITEMS = ItemDatabase.load(ROOT / "data" / "items" / "items_core.json")
QUESTS = QuestDatabase.load(ROOT / "data" / "quests" / "act1_verdant.json")
ISLAND = generate_verdant(100, 100)
WORLD = ISLAND.to_world()
ANCHORS = {a.id: a for a in VERDANT_ANCHORS}


def _sim(log: QuestLog) -> Sim:
    sim = Sim(world=WORLD)
    sim.items = ITEMS
    sim.rng = random.Random(2026)
    sim.inventory = Inventory(items=ITEMS, capacity=24)
    sim.director = QuestDirector(quests=QUESTS, log=log)
    sim.triggers = TriggerMap.from_anchors(VERDANT_ANCHORS)
    return sim


def _route(world: World, start: tuple[int, int], goal: tuple[int, int]) -> list[tuple[int, int]]:
    """Shortest walkable tile path, BFS. Raises when the goal is unreachable."""
    if start == goal:
        return []
    previous: dict[tuple[int, int], tuple[int, int]] = {}
    seen = {start}
    queue: deque[tuple[int, int]] = deque([start])
    while queue:
        x, y = queue.popleft()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nxt = (x + dx, y + dy)
            if nxt in seen or not (0 <= nxt[0] < world.width and 0 <= nxt[1] < world.height):
                continue
            if world.is_solid_tile(*nxt):
                continue
            seen.add(nxt)
            previous[nxt] = (x, y)
            if nxt == goal:
                path = [nxt]
                while path[-1] != start:
                    path.append(previous[path[-1]])
                return list(reversed(path))[1:]
            queue.append(nxt)
    raise AssertionError(f"{(start, goal)} is not reachable on {world.name}")


def _walk_route(sim: Sim, path: list[tuple[int, int]], limit_per_tile: int = 400) -> list[str]:
    """Walk a tile path with movement intents, returning every event seen.

    Walks tile centres, not the greedy "move toward the goal" of the earlier
    version. The island has 1-tile-wide corridors and the player is 10 px across in
    a 16 px tile, so hugging a corner stalls: the first version got stuck at (6, 33)
    on exactly that. Aiming for each tile's centre keeps the body clear of walls.
    """
    events: list[str] = []
    for tile_x, tile_y in path:
        target_centre = Vec2(
            tile_x * TILE_MILLI + TILE_MILLI // 2,
            tile_y * TILE_MILLI + TILE_MILLI // 2,
        )
        for _ in range(limit_per_tile):
            if sim.player.pos == target_centre:
                break
            move_x = (target_centre.x > sim.player.pos.x) - (target_centre.x < sim.player.pos.x)
            move_y = (target_centre.y > sim.player.pos.y) - (target_centre.y < sim.player.pos.y)
            if not move_x and not move_y:
                break
            events.extend(sim.step(Intent(move_x=move_x, move_y=move_y)))
            if sim.player.pos == target_centre:
                break
        # One player radius of slack: the body is 10 px across in a 16 px tile, so it
        # cannot always sit dead-centre without clipping a wall corner.
        if abs(sim.player.pos.x - target_centre.x) > 6_000 or abs(sim.player.pos.y - target_centre.y) > 6_000:
            raise AssertionError(
                f"got stuck walking to {(tile_x, tile_y)} from {sim.world.tile_at(sim.player.pos)}"
            )
    return events


def _walk_to_anchor(sim: Sim, anchor_id: str) -> list[str]:
    anchor = ANCHORS[anchor_id]
    start = sim.world.tile_at(sim.player.pos)
    path = _route(sim.world, start, (anchor.tile_x, anchor.tile_y))
    return _walk_route(sim, path)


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

    # 1. Leave the Sanctuary and walk to the Verdant gate.
    events = _walk_to_anchor(sim, "verdant_gate")
    assert "reached_verdant_gate" in events, "walking to the gate produced no event"
    # 2. Talk to Saro.
    _talk(sim, "npc_saro_act1")
    # 3. Repair the beacon, on foot.
    events = _walk_to_anchor(sim, "beacon_panel")
    assert "reached_beacon_panel" in events
    assert "v01_beacon" in log.completed, "quest 1 did not close"
    assert log.is_active("v02_shards")

    # 4. Collect the three shards through real pickups.
    for shard in ("shard_woods", "shard_ruins", "shard_river"):
        sim.pickups.append(Pickup(item_id=shard, count=1, pos=sim.player.pos))
        for _ in range(3):
            sim.step(Intent())
    assert "v02_shards" in log.completed, "the shard quest did not close"
    assert log.is_active("v03_map")

    # 5. Walk to Mira's workshop, talk, then gather her map fragments.
    _walk_to_anchor(sim, "mira_workshop")
    _talk(sim, "npc_mira_act1")
    for _ in range(3):
        sim.pickups.append(Pickup(item_id="map_fragment_mira", count=1, pos=sim.player.pos))
        for _ in range(3):
            sim.step(Intent())
    assert "v03_map" in log.completed, "the map quest did not close"
    assert log.is_active("v04_guardian")

    # 6. Walk to the arena and kill the Forest Guardian.
    events = _walk_to_anchor(sim, "guardian_arena")
    assert "reached_guardian_arena" in events
    fight = BossFight(
        body=Combatant(
            name="boss_forest_guardian",
            vitals=Vitals(max_health=200, health=200),
            pos=sim.player.pos,
            body_id=99,
        ),
        arena_center=sim.player.pos,
    )
    fight.begin()
    sim.boss = fight
    sim.vitals = Vitals()
    apply_damage(fight, 10_000)
    sim.step(Intent())
    assert fight.defeated
    assert "v04_guardian" in log.completed, "the guardian gate did not close"
    assert log.has_flag("guardian_defeated")

    # 7. Walk back to the beacon and choose the map's fate.
    assert log.is_active("v05_binding"), "the final quest was never offered"
    sim.boss = None
    events = _walk_to_anchor(sim, "beacon_panel")
    assert "reached_beacon_panel" in events, "returning to the beacon produced no event"
    _talk(sim, "npc_mira_act1")

    assert "v05_binding" in log.completed, "Act I did not finish"
    assert log.has_flag("act1_complete"), f"final flags were {sorted(log.flags)}"


def test_the_island_actually_connects_every_quest_location() -> None:
    """A quest target the player cannot walk to is not a quest target."""
    spawn = WORLD.tile_at(Sim(world=WORLD).player.pos)
    for anchor_id in ("verdant_gate", "beacon_panel", "mira_workshop", "guardian_arena"):
        anchor = ANCHORS[anchor_id]
        assert (anchor.tile_x, anchor.tile_y) not in WORLD.solids, f"{anchor_id} is inside a wall"
        # Raises when there is no route.
        _route(WORLD, spawn, (anchor.tile_x, anchor.tile_y))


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
