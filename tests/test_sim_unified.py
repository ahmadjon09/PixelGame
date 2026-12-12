"""P4-06: one loop for combat, loot, boss and movement.

The project had two simulation loops: `Sim` (movement, swing, enemies) and
`Encounter` (player vitals, enemy damage, loot, boss). Both ticked enemies. Both
applied damage. They even had different sources of truth for the player's health
(`Sim.vitals` vs `Encounter.player.vitals`), which is exactly the shape that
produces "the health bar says 40 but the HUD shows 100".

Rather than merge two classes, the duplicated rules were extracted into shared
functions (`award_loot_for`, `collect_nearby`) and `Sim` gained the loot and boss
steps. Now the movement scenarios and the fights run through the same loop.
"""

from __future__ import annotations

import random
from pathlib import Path

import pytest

from tools.aether_sim.boss import BossFight, apply_damage
from tools.aether_sim.combat import Combatant
from tools.aether_sim.content import ItemDatabase
from tools.aether_sim.enemy import spawn
from tools.aether_sim.intent import Intent
from tools.aether_sim.inventory import Inventory
from tools.aether_sim.sim import Sim
from tools.aether_sim.vitals import Vitals
from tools.aether_sim.vec import Vec2
from tools.aether_sim.world import TILE_MILLI

ROOT = Path(__file__).resolve().parent.parent
ITEMS = ItemDatabase.load(ROOT / "data" / "items" / "items_core.json")
CENTER = Vec2(10 * TILE_MILLI, 10 * TILE_MILLI)


def _sim() -> Sim:
    sim = Sim()
    sim.place_player_at_tile(9, 5)
    sim.player.facing = Vec2(1, 0)
    sim.items = ITEMS
    sim.rng = random.Random(5)
    sim.inventory = Inventory(items=ITEMS, capacity=12)
    return sim


def _boss_sim(health: int = 100) -> Sim:
    body = Combatant(
        name="forest_guardian",
        vitals=Vitals(max_health=200, health=200),
        pos=CENTER,
        body_id=99,
    )
    fight = BossFight(body=body, arena_center=CENTER)
    fight.begin()
    sim = Sim()
    sim.vitals = Vitals(health=health, max_health=100)
    sim.boss = fight
    return sim


# -- kill -> loot -> bag, in one loop --------------------------------------


def test_killing_an_enemy_in_the_sim_drops_loot() -> None:
    sim = _sim()
    target = spawn("treant", Vec2(sim.player.pos.x + TILE_MILLI, sim.player.pos.y), body_id=70)
    target.body.vitals.health = 5
    target.body.vitals.max_health = 5
    sim.enemies = [target]

    events: list[str] = []
    for _ in range(120):
        events.extend(sim.step(Intent(actions=frozenset({"attack"}))))
        if not target.body.vitals.alive:
            break

    assert not target.body.vitals.alive
    assert "enemy_died" in events
    assert any(e.startswith("enemy_dropped_") for e in events), f"no drop: {events}"


def test_loot_from_the_sim_lands_in_the_bag() -> None:
    sim = _sim()
    target = spawn("treant", Vec2(sim.player.pos.x + TILE_MILLI, sim.player.pos.y), body_id=71)
    target.body.vitals.health = 5
    target.body.vitals.max_health = 5
    sim.enemies = [target]

    for _ in range(120):
        sim.step(Intent(actions=frozenset({"attack"})))
        if not target.body.vitals.alive:
            break
    for _ in range(5):
        sim.step(Intent())

    carried = sum(sim.inventory.count_of(i) for i in ITEMS.items)
    assert carried > 0, "the drop was never collected"
    assert sim.snapshot()["pickups_on_ground"] == 0


def test_a_corpse_never_pays_twice_in_the_sim() -> None:
    sim = _sim()
    target = spawn("treant", Vec2(sim.player.pos.x + TILE_MILLI, sim.player.pos.y), body_id=72)
    target.body.vitals.health = 5
    target.body.vitals.max_health = 5
    sim.enemies = [target]

    for _ in range(60):
        sim.step(Intent(actions=frozenset({"attack"})))
    after_death = sum(sim.inventory.count_of(i) for i in ITEMS.items)
    for _ in range(60):
        sim.step(Intent())

    assert sum(sim.inventory.count_of(i) for i in ITEMS.items) == after_death


# -- boss inside the same loop ---------------------------------------------


def test_boss_patterns_damage_the_player_in_the_sim() -> None:
    sim = _boss_sim()
    for _ in range(400):
        sim.step(Intent())
    assert sim.vitals.health < 100, "the boss never hurt the player inside Sim"


def test_boss_defeat_is_reported_by_the_sim() -> None:
    sim = _boss_sim()
    sim.award_loot = False  # this test is about the event, not the payout
    assert sim.boss is not None
    apply_damage(sim.boss, 10_000)
    events = sim.step(Intent())
    assert "boss_defeated" in events
    assert sim.snapshot()["boss_defeated"] is True


def test_boss_death_pays_out_inside_the_sim() -> None:
    """The last piece of the merge: SIm used to report the victory and drop nothing."""
    sim = _boss_sim()
    sim.items = ITEMS
    sim.rng = random.Random(11)
    sim.inventory = Inventory(items=ITEMS, capacity=12)
    assert sim.boss is not None

    apply_damage(sim.boss, 10_000)
    events = sim.step(Intent())

    dropped = [e for e in events if e.startswith("boss_dropped_")]
    assert dropped, f"the boss died and paid nothing: {events}"
    assert events.count("boss_defeated") == 1

    # Then collected, like any other loot. The player must be near the corpse:
    # the boss stands at the arena centre, which is nowhere near the spawn point.
    assert sim.boss is not None
    sim.player.pos = sim.boss.body.pos
    for _ in range(5):
        sim.step(Intent())
    assert sum(sim.inventory.count_of(i) for i in ITEMS.items) > 0, "boss loot was never collected"


def test_boss_payout_happens_once_in_the_sim() -> None:
    sim = _boss_sim()
    sim.items = ITEMS
    sim.rng = random.Random(12)
    sim.inventory = Inventory(items=ITEMS, capacity=12)
    assert sim.boss is not None
    apply_damage(sim.boss, 10_000)

    first = sim.step(Intent())
    later: list[str] = []
    for _ in range(30):
        later.extend(sim.step(Intent()))

    assert first.count("boss_defeated") == 1
    assert "boss_defeated" not in later, "the victory was announced again"
    assert not [e for e in later if e.startswith("boss_dropped_")]


def test_sim_without_a_boss_does_not_touch_boss_state() -> None:
    sim = _sim()
    assert sim.snapshot()["boss_defeated"] is False
    sim.step(Intent())
    assert sim.snapshot()["boss_defeated"] is False


# -- the shared rules are genuinely shared --------------------------------


def test_sim_and_encounter_agree_on_loot_wiring() -> None:
    """Both loops must use the same helper, or the bug returns in one of them."""
    import tools.aether_sim.encounter as enc
    import tools.aether_sim.sim as sim_mod

    assert sim_mod.award_loot_for is enc.award_loot_for
    assert sim_mod.collect_nearby is enc.collect_nearby


def test_loot_disabled_needs_no_table() -> None:
    # Positioned in the open part of the room: the default spawn sits beside a
    # pillar, and the swing then connects with nothing.
    sim = Sim()
    sim.place_player_at_tile(9, 5)
    sim.player.facing = Vec2(1, 0)
    sim.award_loot = False
    # Inside the player's reach, so the swing can actually connect.
    target = spawn("slime", Vec2(sim.player.pos.x + TILE_MILLI, sim.player.pos.y), body_id=73)
    target.body.vitals.health = 1
    target.body.vitals.max_health = 1
    sim.enemies = [target]

    events: list[str] = []
    for _ in range(240):
        events.extend(sim.step(Intent(actions=frozenset({"attack"}))))
        if not target.body.vitals.alive:
            break

    assert not target.body.vitals.alive, f"the swing never connected: {events[:10]}"
    assert sim.pickups == []
    assert "enemy_died" in events


def test_snapshot_is_one_document_for_the_whole_loop() -> None:
    sim = _sim()
    snap = sim.snapshot()
    for key in ("health", "stamina", "alive", "enemies_alive", "pickups_on_ground", "boss_defeated"):
        assert key in snap, f"snapshot is missing {key}"


def test_unified_loop_is_deterministic() -> None:
    def run() -> dict:
        sim = _sim()
        target = spawn("wolf", Vec2(sim.player.pos.x + 2 * TILE_MILLI, sim.player.pos.y), body_id=74)
        sim.enemies = [target]
        for _ in range(200):
            sim.step(Intent(move_x=1, actions=frozenset({"attack"})))
        return sim.snapshot()

    assert run() == run()
