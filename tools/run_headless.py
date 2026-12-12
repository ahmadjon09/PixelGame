#!/usr/bin/env python3
"""Headless scenario runner (contract C5).

Runs the simulation with no display, no audio and no window, prints a
machine-readable summary and exits non-zero when a scenario fails.

Usage:
    python tools/run_headless.py            # run the default suite
    python tools/run_headless.py --json     # machine-readable output only
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.aether_sim.content import ItemDatabase, QuestDatabase, validate_quest_item_references  # noqa: E402
from tools.aether_sim.intent import Intent  # noqa: E402
from tools.aether_sim.combat import (  # noqa: E402
    MELEE_WINDUP_TICKS,
    Combatant,
    MeleeAttack,
    Telegraph,
    resolve_melee,
)
from tools.aether_sim.scenarios.reflect import reflect  # noqa: E402
from tools.aether_sim.sim import Sim  # noqa: E402
from tools.aether_sim.state import GameState, run_chain  # noqa: E402
from tools.aether_sim.vitals import Vitals  # noqa: E402
from tools.aether_sim.vec import MILLI, Vec2  # noqa: E402

CHAIN = ["v01_beacon", "v02_shards", "v03_map", "v04_guardian", "v05_binding"]


def _scenario_movement() -> dict[str, Any]:
    sim = Sim()
    for _ in range(120):  # two seconds of walking right
        sim.step(Intent(move_x=1))
    return {"ticks": sim.tick, "pos": sim.player.to_dict()["pos"], "hash": sim.trace_hash()[:16]}


def _scenario_collision() -> dict[str, Any]:
    # Spawn next to the right wall of the harness room and walk into it.
    # (Starting from the default centre would take >800 ticks to reach it,
    #  which is exactly the kind of wrong assumption a smoke run should catch.)
    sim = Sim()
    sim.place_player_at_tile(18, 5)  # one tile left of the right wall
    events: list[str] = []
    for _ in range(120):
        events.extend(sim.step(Intent(move_x=1, move_y=0)))
    return {
        "ticks": sim.tick,
        "blocked": "blocked_x" in events,
        "pos": sim.player.to_dict()["pos"],
        "hash": sim.trace_hash()[:16],
    }


def _scenario_quests() -> dict[str, Any]:
    quests = QuestDatabase.load(ROOT / "data" / "quests" / "act1_verdant.json")
    items = ItemDatabase.load(ROOT / "data" / "items" / "items_core.json")
    validate_quest_item_references(quests, items)
    log = run_chain(quests, CHAIN)
    payload = GameState(quest_log=log).to_save()
    restored = GameState.from_save(json.loads(json.dumps(payload)))
    return {
        "completed": len(restored.quest_log.completed),
        "act1_complete": restored.quest_log.has_flag("act1_complete"),
        "round_trip_ok": restored.to_save() == payload,
    }


def _scenario_reflect() -> dict[str, Any]:
    clean = reflect(Vec2(-1000, 0), Vec2(1000, 0), 1)
    missed = reflect(Vec2(-1000, 0), Vec2(-1000, 0), 0)
    late = reflect(Vec2(-1000, 0), Vec2(1000, 0), 20)
    return {
        "clean": clean.quality,
        "wrong_facing": missed.quality,
        "too_late": late.quality,
    }


def _scenario_melee() -> dict[str, Any]:
    """One full swing against a training dummy, following the real timeline."""
    dummy = Combatant(name="dummy", vitals=Vitals(), pos=Vec2(10 * MILLI, 0), body_id=1)
    attack = MeleeAttack(facing=Vec2(1, 0))
    origin = Vec2(0, 0)
    total_hits = 0
    for _ in range(MELEE_WINDUP_TICKS + 12):
        attack.tick()
        total_hits += len(resolve_melee(attack, origin, [dummy]))
    return {
        "hits": total_hits,
        "dummy_health": dummy.vitals.health,
        "finished": attack.is_finished,
    }


def _scenario_telegraph() -> dict[str, Any]:
    """An enemy warning must fire exactly once, after a visible delay."""
    telegraph = Telegraph(ticks_until_active=12, damage=15)
    fired = [i for i in range(20) if telegraph.tick()]
    return {"fired_at_tick": fired, "count": len(fired)}


def _scenario_encounter() -> dict[str, Any]:
    """A slime must be able to take health off a standing player (P7-05).

    This is the end-to-end version of the unit tests: real profile table, real
    world, real vitals - no mocks. Before the encounter loop existed this
    scenario was impossible to write because the attack event killed nothing.
    """
    from tools.aether_sim.encounter import Encounter
    from tools.aether_sim.enemy import spawn
    from tools.aether_sim.world import TILE_MILLI, World

    rows = ["...................."] * 5
    world = World.from_ascii(rows)
    player = Combatant(
        name="player",
        vitals=Vitals(health=100, max_health=100),
        pos=Vec2(5 * TILE_MILLI, 2 * TILE_MILLI),
        body_id=0,
    )
    slime = spawn("slime", Vec2(6 * TILE_MILLI, 2 * TILE_MILLI), body_id=1)
    encounter = Encounter(player=player, enemies=[slime])
    encounter.run(600, world)
    return {
        "player_health": player.vitals.health,
        "hits_landed": sum(1 for h in encounter.hits if h.health_lost > 0),
        "total_damage": encounter.total_damage(),
        "telegraph_respected": all(
            h.health_lost <= slime.profile.damage for h in encounter.hits
        ),
    }


def _scenario_loot() -> dict[str, Any]:
    """Kill an enemy, collect its loot (P7-06).

    The chain that did not exist before: dead body -> loot table -> pickup ->
    inventory. Uses the 100% treant table so the scenario tests wiring, not dice.
    """
    import random

    from tools.aether_sim.enemy import Enemy, spawn
    from tools.aether_sim.encounter import Encounter
    from tools.aether_sim.inventory import Inventory
    from tools.aether_sim.world import TILE_MILLI, World

    items = ItemDatabase.load(ROOT / "data" / "items" / "items_core.json")
    world = World.from_ascii(["...................."] * 5)
    player = Combatant(
        name="player",
        vitals=Vitals(),
        pos=Vec2(2 * TILE_MILLI, 2 * TILE_MILLI),
        body_id=0,
    )
    victim = spawn("treant", Vec2(2 * TILE_MILLI, 2 * TILE_MILLI), body_id=3)
    victim.body.vitals.take_damage(10_000)
    bag = Inventory(items=items, capacity=8)
    encounter = Encounter(
        player=player,
        enemies=[victim],
        items=items,
        rng=random.Random(2026),
        inventory=bag,
    )
    events = encounter.step(world)
    picked = [e for e in events if e.startswith("picked_up_")]
    return {
        "death_seen": "enemy_died" in events,
        "pickups": picked,
        "bag_total": sum(bag.count_of(i) for i in items.items),
        "left_on_ground": len(encounter.pickups),
    }


def _scenario_boss_damage() -> dict[str, Any]:
    """The Forest Guardian must be able to kill a player who stands still (P7-07).

    Before this, boss attacks ended at an event string: a player could stand in
    the arena forever and keep 100 HP.
    """
    from tools.aether_sim.boss import BossFight
    from tools.aether_sim.combat import Combatant
    from tools.aether_sim.encounter import Encounter
    from tools.aether_sim.vitals import Vitals
    from tools.aether_sim.world import TILE_MILLI

    centre = Vec2(10 * TILE_MILLI, 10 * TILE_MILLI)
    body = Combatant(
        name="forest_guardian",
        vitals=Vitals(max_health=200, health=200),
        pos=centre,
        body_id=99,
    )
    fight = BossFight(body=body, arena_center=centre)
    fight.begin()
    player = Combatant(
        name="player",
        vitals=Vitals(health=100, max_health=100),
        pos=centre,
        body_id=0,
    )
    encounter = Encounter(player=player, enemies=[], boss=fight, award_loot=False)
    encounter.run(1200)
    return {
        "player_health": player.vitals.health,
        "boss_hits": len(encounter.hits),
        "total_damage": encounter.total_damage(),
        "boss_phase": fight.phase.value,
        "single_hit_max": max((h.health_lost for h in encounter.hits), default=0),
    }


def _scenario_sim_combat() -> dict[str, Any]:
    """Fight inside the real simulation, not a test rig (P4-02).

    The player swings at a slime while a treant hits back. Everything here runs
    through Sim.step - the same loop the movement scenarios use.
    """
    from tools.aether_sim.enemy import spawn
    from tools.aether_sim.intent import Intent
    from tools.aether_sim.sim import Sim
    from tools.aether_sim.vec import Vec2
    from tools.aether_sim.world import TILE_MILLI

    import random

    from tools.aether_sim.inventory import Inventory

    sim = Sim()
    start = sim.player.pos
    sim.player.facing = Vec2(1, 0)
    # The loop now pays loot on death, so the sim needs a table and a bag.
    sim.items = ItemDatabase.load(ROOT / "data" / "items" / "items_core.json")
    sim.rng = random.Random(1)
    sim.inventory = Inventory(items=sim.items, capacity=12)
    slime = spawn("slime", Vec2(start.x + TILE_MILLI, start.y), body_id=21)
    slime.body.vitals.health = 12
    slime.body.vitals.max_health = 12
    treant = spawn("treant", Vec2(start.x - 2 * MILLI, start.y), body_id=22)
    sim.enemies = [slime, treant]

    attack = Intent(actions=frozenset({"attack"}))
    ticks_to_kill = None
    for tick in range(600):
        sim.step(attack)
        if not slime.body.vitals.alive:
            ticks_to_kill = tick
            break

    return {
        "slime_alive": slime.body.vitals.alive,
        "ticks_to_kill": ticks_to_kill,
        "melee_winnable": not slime.body.vitals.alive,
        "player_health": sim.vitals.health,
        "player_alive": sim.vitals.alive,
        "swing_created": sim.swing is not None,
        "enemies_alive": sim.snapshot()["enemies_alive"],
        "loot_on_ground": sim.snapshot()["pickups_on_ground"],
    }


def _scenario_dash() -> dict[str, Any]:
    """Dash distance, stamina cost and cooldown in the real simulation (P4-04)."""
    from tools.aether_sim.intent import Intent
    from tools.aether_sim.player import DASH_COOLDOWN_TICKS, DASH_TICKS, Player
    from tools.aether_sim.sim import Sim
    from tools.aether_sim.vitals import DASH_COST
    from tools.aether_sim.world import TILE_MILLI

    sim = Sim()
    sim.place_player_at_tile(2, 9)
    start_x = sim.player.pos.x

    sim.step(Intent(move_x=1, actions=frozenset({"dash"})))
    for _ in range(DASH_TICKS):
        sim.step(Intent())
    dash_milli = sim.player.pos.x - start_x

    refused = sim.step(Intent(move_x=1, actions=frozenset({"dash"})))
    for _ in range(DASH_COOLDOWN_TICKS + 1):
        sim.step(Intent())
        sim.vitals.stamina = sim.vitals.max_stamina
    recovered = sim.step(Intent(move_x=1, actions=frozenset({"dash"})))

    walk = Sim()
    walk.place_player_at_tile(2, 9)
    walk_start = walk.player.pos.x
    for _ in range(DASH_TICKS + 1):
        walk.step(Intent(move_x=1))
    walk_milli = walk.player.pos.x - walk_start

    return {
        "dash_tiles": round(dash_milli / TILE_MILLI, 2),
        "walk_tiles_same_ticks": round(walk_milli / TILE_MILLI, 2),
        "stamina_spent": sim.vitals.max_stamina - sim.vitals.stamina,
        "cooldown_refused": "dash_refused_cooldown" in refused,
        "available_again": "dashed" in recovered,
        "iframes_after_dash": sim.vitals.invulnerable_ticks,
        "expected_cost": DASH_COST,
    }


def _scenario_sprint() -> dict[str, Any]:
    """Sprint mode: faster than walking, drains stamina, refusals reported (P4-05)."""
    from tools.aether_sim.intent import Intent
    from tools.aether_sim.sim import Sim

    def run(sprint: bool, ticks: int) -> tuple[int, int, int]:
        sim = Sim()
        sim.place_player_at_tile(2, 9)
        start = sim.player.pos.x
        stamina_before = sim.vitals.stamina
        intent = (
            Intent(move_x=1, actions=frozenset({"sprint"}))
            if sprint
            else Intent(move_x=1)
        )
        for _ in range(ticks):
            sim.step(intent)
        return (
            sim.player.pos.x - start,
            stamina_before - sim.vitals.stamina,
            sim.tick,
        )

    sprint_dist, sprint_spent, _ = run(True, 30)
    walk_dist, walk_spent, _ = run(False, 30)

    empty = Sim()
    empty.place_player_at_tile(2, 9)
    empty.vitals.stamina = 0
    refused = empty.step(Intent(move_x=1, actions=frozenset({"sprint"})))

    return {
        "sprint_distance": sprint_dist,
        "walk_distance": walk_dist,
        "ratio": round(sprint_dist / walk_dist, 2) if walk_dist else 0.0,
        "sprint_stamina_spent": sprint_spent,
        "walk_stamina_spent": walk_spent,
        "refused_without_stamina": "sprint_refused_stamina" in refused,
    }


SCENARIOS: dict[str, Callable[[], dict[str, Any]]] = {
    "movement": _scenario_movement,
    "collision": _scenario_collision,
    "quests": _scenario_quests,
    "reflect": _scenario_reflect,
    "melee": _scenario_melee,
    "telegraph": _scenario_telegraph,
    "encounter": _scenario_encounter,
    "loot": _scenario_loot,
    "boss_damage": _scenario_boss_damage,
    "sim_combat": _scenario_sim_combat,
    "dash": _scenario_dash,
    "sprint": _scenario_sprint,
}

#: Scenario expectations. A mismatch is a real failure, not a warning.
EXPECTATIONS: dict[str, Callable[[dict[str, Any]], bool]] = {
    "movement": lambda r: r["ticks"] == 120,
    "collision": lambda r: r["blocked"] is True and r["ticks"] == 120,
    "quests": lambda r: r["completed"] == 5 and r["act1_complete"] and r["round_trip_ok"],
    "reflect": lambda r: (r["clean"], r["wrong_facing"], r["too_late"]) == ("clean", "none", "none"),
    "melee": lambda r: r["hits"] == 1 and r["dummy_health"] == 92,
    "telegraph": lambda r: r["count"] == 1 and r["fired_at_tick"] == [11],
    "sprint": lambda r: (
        r["ratio"] > 1.3
        and r["sprint_stamina_spent"] > 0
        and r["walk_stamina_spent"] == 0
        and r["refused_without_stamina"] is True
    ),
    "dash": lambda r: (
        r["dash_tiles"] > r["walk_tiles_same_ticks"] * 2
        and r["cooldown_refused"] is True
        and r["available_again"] is True
    ),
    "sim_combat": lambda r: (
        r["slime_alive"] is False
        and r["melee_winnable"] is True
        and r["swing_created"] is True
        # The treant stands on the player, so a real fight must cost health.
        and r["player_health"] < 100
    ),
    "loot": lambda r: r["death_seen"] and len(r["pickups"]) >= 1 and r["bag_total"] >= 1,
    "boss_damage": lambda r: (
        r["player_health"] < 100
        and r["boss_hits"] >= 3
        and r["total_damage"] > 0
        # i-frames cap a single landed pattern at the largest possible damage.
        and r["single_hit_max"] <= 14
    ),
    "encounter": lambda r: (
        r["player_health"] < 100
        and r["hits_landed"] >= 1
        and r["total_damage"] > 0
        and r["telegraph_respected"]
    ),
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AETHERFALL headless scenario runner")
    parser.add_argument("--json", action="store_true", help="print JSON only")
    args = parser.parse_args(argv)

    results: list[dict[str, Any]] = []
    failures: int = 0
    for name, run in SCENARIOS.items():
        try:
            payload = run()
            ok = bool(EXPECTATIONS[name](payload))
        except Exception as exc:  # noqa: BLE001 - a scenario crash is a failure, not a skip
            payload = {"error": f"{type(exc).__name__}: {exc}"}
            ok = False
        failures += 0 if ok else 1
        results.append({"scenario": name, "pass": ok, "result": payload})

    summary = {
        "engine": "aether_sim (python reference)",
        "scenarios": results,
        "passed": len(results) - failures,
        "failed": failures,
    }

    if args.json:
        print(json.dumps(summary, indent=2, sort_keys=True))
    else:
        for row in results:
            mark = "PASS" if row["pass"] else "FAIL"
            print(f"[{mark}] {row['scenario']:<10} {json.dumps(row['result'], sort_keys=True)}")
        print(f"\n{summary['passed']} passed, {summary['failed']} failed")

    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
