"""P7-09: the victory must be reported exactly once, whichever way the boss dies.

`Encounter` dropped the `boss_defeated` / `boss_arena_unlocked` lines that
`BossFight.tick` emitted. State was right (the arena *was* unlocked) and the
event log said nothing, so a UI had no way to open the exit or stop the music.

Fixing that naively produced the opposite bug: `boss.apply_damage()` runs its own
`tick()` internally, so the killing blow's events were already consumed by the
time `Encounter.step()` looked at the boss again - and a second, independent
`boss_defeated` line came from the loot payout. Two owners, two victories.

These tests pin both directions.
"""

from __future__ import annotations

import random
from pathlib import Path

from tools.aether_sim.boss import BossFight, apply_damage
from tools.aether_sim.combat import Combatant
from tools.aether_sim.content import ItemDatabase
from tools.aether_sim.encounter import Encounter
from tools.aether_sim.inventory import Inventory
from tools.aether_sim.vitals import Vitals
from tools.aether_sim.vec import Vec2
from tools.aether_sim.world import TILE_MILLI

ROOT = Path(__file__).resolve().parent.parent
ITEMS = ItemDatabase.load(ROOT / "data" / "items" / "items_core.json")
CENTER = Vec2(10 * TILE_MILLI, 10 * TILE_MILLI)


def _pair():
    fight = BossFight(
        body=Combatant(
            name="forest_guardian",
            vitals=Vitals(max_health=200, health=200),
            pos=CENTER,
            body_id=99,
        ),
        arena_center=CENTER,
    )
    fight.begin()
    encounter = Encounter(
        player=Combatant(name="player", vitals=Vitals(), pos=CENTER, body_id=0),
        enemies=[],
        boss=fight,
        items=ITEMS,
        rng=random.Random(8),
        inventory=Inventory(items=ITEMS, capacity=12),
    )
    return fight, encounter


def test_arena_unlock_is_reported_when_the_kill_happened_outside_step() -> None:
    """The UI needs the unlock line even though apply_damage ate its own tick."""
    fight, encounter = _pair()
    apply_damage(fight, 10_000)
    assert fight.defeated

    events = encounter.step()

    assert "boss_defeated" in events
    assert "boss_arena_unlocked" in events, (
        "the arena unlocked in state but never said so; a UI cannot open the exit"
    )


def test_victory_is_reported_exactly_once() -> None:
    fight, encounter = _pair()
    apply_damage(fight, 10_000)

    events = encounter.step()
    assert events.count("boss_defeated") == 1

    later: list[str] = []
    for _ in range(30):
        later.extend(encounter.step())
    assert "boss_defeated" not in later, "the victory was announced again later"
    assert "boss_arena_unlocked" not in later


def test_kill_between_ticks_also_reports_once() -> None:
    """The other path: the encounter ticks first, the killing blow lands after.

    Note: the boss body also has i-frames, so many small `apply_damage` calls are
    mostly ignored - a loop of 15-damage hits never killed it in testing. One fatal
    blow is the honest way to model "the player's swing landed".
    """
    fight, encounter = _pair()
    encounter.step()  # a normal living tick
    assert not fight.defeated

    apply_damage(fight, 10_000)
    announced: list[str] = []
    for _ in range(5):
        events = encounter.step()
        announced.extend(e for e in events if e in ("boss_defeated", "boss_arena_unlocked"))

    assert announced.count("boss_defeated") == 1, f"announcements were {announced}"
    assert announced.count("boss_arena_unlocked") == 1


def test_arena_is_actually_unlocked_after_defeat() -> None:
    fight, encounter = _pair()
    apply_damage(fight, 10_000)
    encounter.step()
    assert not fight.arena_locked, "the player stays locked in with the corpse"


def test_loot_and_events_do_not_own_the_same_line() -> None:
    """Only one code path may emit boss_defeated."""
    fight, encounter = _pair()
    apply_damage(fight, 10_000)
    events = encounter.step()
    drops = [e for e in events if e.startswith("boss_dropped_")]
    assert drops, "no drops, so this test would not detect a shared owner"
    assert events.count("boss_defeated") == 1
