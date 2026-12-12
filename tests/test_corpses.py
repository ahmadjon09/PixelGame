"""P7-11: a dead enemy leaves something behind.

Dead enemies stayed in `Sim.enemies` (their loot and death bookkeeping lives there)
but were invisible to anything drawing the world. Nothing recorded **where** a
creature fell or **when**, so the presentation layer could not show that a fight
happened and a player who looked away could not tell whether the thing they hit died
or walked off.
"""

from __future__ import annotations

import random
from pathlib import Path

from tools.aether_sim.content import ItemDatabase
from tools.aether_sim.enemy import spawn
from tools.aether_sim.intent import Intent
from tools.aether_sim.inventory import Inventory
from tools.aether_sim.sim import Sim
from tools.aether_sim.vec import Vec2

ROOT = Path(__file__).resolve().parent.parent
ITEMS = ItemDatabase.load(ROOT / "data" / "items" / "items_core.json")


def _sim_with_slime() -> tuple[Sim, object]:
    """A sim with a slime one tile to the right of the player, wielding loot."""
    sim = Sim()
    sim.place_player_at_tile(9, 5)
    sim.items = ITEMS
    sim.rng = random.Random(9)
    sim.inventory = Inventory(items=ITEMS, capacity=24)
    sim.player.facing = Vec2(1, 0)
    slime = spawn("slime", Vec2(sim.player.pos.x + 12_000, sim.player.pos.y), 2)
    sim.enemies.append(slime)
    return sim, slime


def _kill(sim: Sim, enemy) -> list[str]:
    """Kill the enemy outright and let one tick notice."""
    enemy.body.vitals.take_damage(10_000)
    return sim.step(Intent())


# -- recording --------------------------------------------------------------


def test_a_death_records_a_corpse() -> None:
    sim, slime = _sim_with_slime()

    events = _kill(sim, slime)

    assert "enemy_died" in events
    assert "corpse_slime" in events
    assert len(sim.corpses) == 1
    name, x, y, tick = sim.corpses[0]
    assert name == "slime"
    assert (x, y) == (slime.body.pos.x, slime.body.pos.y)
    assert tick == 0


def test_a_corpse_is_recorded_exactly_once() -> None:
    """The same guard that stops enemy_died repeating must cover corpses."""
    sim, slime = _sim_with_slime()
    _kill(sim, slime)

    corpses_after_one = len(sim.corpses)
    events: list[str] = []
    for _ in range(60):
        events.extend(sim.step(Intent()))

    assert len(sim.corpses) == corpses_after_one, "a corpse was recorded every tick"
    assert "corpse_slime" not in events, "the corpse event repeated"


def test_the_corpse_records_the_tick_of_death() -> None:
    sim, slime = _sim_with_slime()
    for _ in range(10):
        sim.step(Intent())

    _kill(sim, slime)

    assert sim.corpses[0][3] >= 10, "the death tick was not recorded"


def test_killing_by_swing_also_leaves_a_corpse() -> None:
    """The two death paths (killed outside the loop, or by the loop) must agree.

    The first version of this test wrapped its assertions in `if not slime.alive`,
    which means it would have passed silently if the swing never connected. The
    health is set to exactly one hit's worth first so the kill is guaranteed.
    """
    from tools.aether_sim.combat import (
        MELEE_ACTIVE_TICKS,
        MELEE_DAMAGE,
        MELEE_WINDUP_TICKS,
    )

    sim, slime = _sim_with_slime()
    slime.body.vitals.health = MELEE_DAMAGE  # one clean hit kills it

    events: list[str] = [*sim.step(Intent(actions=frozenset({"attack"})))]
    for _ in range(MELEE_WINDUP_TICKS + MELEE_ACTIVE_TICKS + 2):
        events.extend(sim.step(Intent()))

    assert not slime.body.vitals.alive, "the swing never connected; the test proves nothing"
    assert "corpse_slime" in events
    assert len(sim.corpses) == 1


def test_two_dead_enemies_make_two_corpses() -> None:
    sim, slime = _sim_with_slime()
    wolf = spawn("wolf", Vec2(sim.player.pos.x, sim.player.pos.y + 12_000), 3)
    sim.enemies.append(wolf)

    slime.body.vitals.take_damage(10_000)
    wolf.body.vitals.take_damage(10_000)
    sim.step(Intent())

    assert len(sim.corpses) == 2
    assert {c[0] for c in sim.corpses} == {"slime", "wolf"}


def test_corpses_survive_the_enemy_being_forgotten() -> None:
    """A corpse is a fact about the world, not a property of the enemy object."""
    sim, slime = _sim_with_slime()
    _kill(sim, slime)
    remembered = list(sim.corpses)

    sim.enemies.clear()

    assert sim.corpses == remembered


# -- reporting --------------------------------------------------------------


def test_the_snapshot_counts_corpses() -> None:
    sim, slime = _sim_with_slime()
    assert sim.snapshot()["corpses"] == 0

    _kill(sim, slime)

    assert sim.snapshot()["corpses"] == 1


def test_a_living_enemy_leaves_no_corpse() -> None:
    sim, _slime = _sim_with_slime()
    for _ in range(120):
        sim.step(Intent())

    assert sim.corpses == []
