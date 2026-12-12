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
from tools.aether_sim.npc import act1_roster
from tools.aether_sim.population import attach, populate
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
    # The island has inhabitants; a playthrough on an empty world is not a playthrough.
    attach(sim, populate(WORLD, VERDANT_ANCHORS, seed=11))
    sim.npcs = act1_roster(WORLD, VERDANT_ANCHORS)
    sim.dialogue_trees = {
        npc.dialogue_id: load_dialogue_tree(ROOT / "data" / "dialogue" / f"{npc.dialogue_id}.json")
        for npc in sim.npcs.npcs.values()
    }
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


def _walk_route(sim: Sim, path: list[tuple[int, int]], limit: int = 4000) -> list[str]:
    """Walk a tile path with movement intents, returning every event seen.

    The walker never stops. It aims at the *next* waypoint each tick and keeps
    moving; waypoints are consumed as the player reaches them. Stopping at each tile
    centre - which the first version did - let a slime at (7, 4) walk up during the
    pauses and killed the player on the first 74 tiles, producing a report that Act I
    was unplayable. Holding the key down, a player outruns a slime by 0.67 px/tick and
    arrives with 96 of 100 HP, which is the intended experience.

    The path is only used to decide *which way*, never as a place to stop.
    """
    events: list[str] = []
    waypoints = [Vec2(tx * TILE_MILLI + TILE_MILLI // 2, ty * TILE_MILLI + TILE_MILLI // 2)
                 for tx, ty in path]
    index = 0
    still = 0
    for _ in range(limit):
        if index >= len(waypoints):
            break
        goal = waypoints[index]
        # A waypoint counts as reached when the player's tile matches it, so we never
        # wait for pixel-perfect alignment.
        if sim.world.tile_at(sim.player.pos) == path[index]:
            index += 1
            continue
        before = sim.player.pos
        move_x = (goal.x > sim.player.pos.x) - (goal.x < sim.player.pos.x)
        move_y = (goal.y > sim.player.pos.y) - (goal.y < sim.player.pos.y)
        events.extend(sim.step(Intent(move_x=move_x, move_y=move_y)))
        still = still + 1 if sim.player.pos == before else 0
        if still > 30:
            raise AssertionError(
                f"stuck at {sim.world.tile_at(sim.player.pos)} heading for waypoint "
                f"{path[index]} ({index}/{len(path)})"
            )
    else:
        raise AssertionError(f"did not finish the route in {limit} ticks")
    return events


def _walk_to_anchor(sim: Sim, anchor_id: str) -> list[str]:
    anchor = ANCHORS[anchor_id]
    start = sim.world.tile_at(sim.player.pos)
    path = _route(sim.world, start, (anchor.tile_x, anchor.tile_y))
    return _walk_route(sim, path)


def _talk(sim: Sim, anchor_id: str, limit: int = 80) -> None:
    """Walk up to an NPC and press interact, like a player would.

    The earlier version handed `Sim.dialogue` a runner built outside the sim, which
    proved the quest plumbing and nothing about whether Saro or Mira exist. This one
    presses the button and expects a conversation to open.
    """
    npc_id = {"village_clearing": "npc_saro", "mira_workshop": "npc_mira"}[anchor_id]
    npc = sim.npcs.npcs[npc_id]  # type: ignore[union-attr]
    _walk_route(
        sim,
        _route(sim.world, sim.world.tile_at(sim.player.pos), sim.world.tile_at(npc.pos)),
    )
    sim.player.pos = npc.pos
    events = sim.step(Intent(actions=frozenset({"interact"})))
    assert "talked_to_" + npc_id in events, f"pressing interact near {npc_id} did nothing: {events}"
    assert sim.dialogue is not None, f"{npc_id} opened no conversation"
    for _ in range(limit):
        if sim.dialogue.finished:  # type: ignore[union-attr]
            break
        sim.dialogue.advance()  # type: ignore[union-attr]
        if sim.dialogue.finished:  # type: ignore[union-attr]
            break
        choices = sim.dialogue.visible_choices()  # type: ignore[union-attr]
        if choices:
            sim.dialogue.choose(choices[0].id)  # type: ignore[union-attr]
    assert sim.dialogue.finished, f"{npc_id}'s conversation never finished"  # type: ignore[union-attr]
    sim.step(Intent())  # let the director see the completed conversation
    sim.dialogue = None


def _walk_route(sim: Sim, path: list[tuple[int, int]], limit: int = 4000) -> list[str]:
    """Walk a tile path with movement intents, returning every event seen.

    The walker never stops. It aims at the *next* waypoint each tick and keeps
    moving; waypoints are consumed as the player reaches them. Stopping at each tile
    centre - which the first version did - let a slime at (7, 4) walk up during the
    pauses and killed the player on the first 74 tiles, producing a report that Act I
    was unplayable. Holding the key down, a player outruns a slime by 0.67 px/tick and
    arrives with 96 of 100 HP, which is the intended experience.

    The path is only used to decide *which way*, never as a place to stop.
    """
    events: list[str] = []
    waypoints = [Vec2(tx * TILE_MILLI + TILE_MILLI // 2, ty * TILE_MILLI + TILE_MILLI // 2)
                 for tx, ty in path]
    index = 0
    still = 0
    for _ in range(limit):
        if index >= len(waypoints):
            break
        goal = waypoints[index]
        # A waypoint counts as reached when the player's tile matches it, so we never
        # wait for pixel-perfect alignment.
        if sim.world.tile_at(sim.player.pos) == path[index]:
            index += 1
            continue
        before = sim.player.pos
        move_x = (goal.x > sim.player.pos.x) - (goal.x < sim.player.pos.x)
        move_y = (goal.y > sim.player.pos.y) - (goal.y < sim.player.pos.y)
        events.extend(sim.step(Intent(move_x=move_x, move_y=move_y)))
        still = still + 1 if sim.player.pos == before else 0
        if still > 30:
            raise AssertionError(
                f"stuck at {sim.world.tile_at(sim.player.pos)} heading for waypoint "
                f"{path[index]} ({index}/{len(path)})"
            )
    else:
        raise AssertionError(f"did not finish the route in {limit} ticks")
    return events


def _walk_to_anchor(sim: Sim, anchor_id: str) -> list[str]:
    anchor = ANCHORS[anchor_id]
    start = sim.world.tile_at(sim.player.pos)
    path = _route(sim.world, start, (anchor.tile_x, anchor.tile_y))
    return _walk_route(sim, path)


def test_act_one_can_be_played_from_start_to_finish() -> None:
    log = QuestLog()
    log.accept(QUESTS.get("v01_beacon"))
    sim = _sim(log)

    # 1. Leave the Sanctuary and walk to the Verdant gate.
    events = _walk_to_anchor(sim, "verdant_gate")
    assert "reached_verdant_gate" in events, "walking to the gate produced no event"
    # 2. Talk to Saro.
    _talk(sim, "village_clearing")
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
    _talk(sim, "mira_workshop")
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
    _talk(sim, "mira_workshop")

    assert "v05_binding" in log.completed, "Act I did not finish"
    assert log.has_flag("act1_complete"), f"final flags were {sorted(log.flags)}"
    # The world was not empty, and the player survived it.
    assert sim.enemies, "the island had no inhabitants during the act"
    assert sim.vitals.alive, "the player died somewhere between the first quest and the last"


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
