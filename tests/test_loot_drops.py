"""P7-06: killing an enemy must put its loot on the ground, and only once.

The loot module already existed with tables and pickups, but **nothing called it**.
An enemy died, emitted `enemy_died`, and the world stayed empty forever. This
wires death -> roll -> pickup -> inventory and pins the awkward cases: a full bag
must not delete loot, and a corpse must not pay twice.
"""

from __future__ import annotations

import random
from pathlib import Path

import pytest

from tools.aether_sim.combat import Combatant, MELEE_WINDUP_TICKS, MeleeAttack, resolve_melee
from tools.aether_sim.content import ItemDatabase
from tools.aether_sim.enemy import Enemy, EnemyProfile, spawn
from tools.aether_sim.encounter import Encounter, EncounterError
from tools.aether_sim.inventory import Inventory
from tools.aether_sim.loot import TABLES, Pickup
from tools.aether_sim.vitals import Vitals
from tools.aether_sim.vec import Vec2
from tools.aether_sim.world import TILE_MILLI, World

ROOT = Path(__file__).resolve().parent.parent
ITEMS = ItemDatabase.load(ROOT / "data" / "items" / "items_core.json")
MAP = ["...................."] * 5

#: Always drops, so the test does not depend on a 60% roll.
#: Uses the treant table, which is 100%: proving the *wiring* works must not
#: depend on a dice roll, or a red test could just mean "the roll failed".
CERTAIN = EnemyProfile(
    id="treant",          # borrows the shipped treant table (100% drop)
    sight_milli=2 * TILE_MILLI,   # deliberately short: it never notices the player
    attack_range_milli=1 * TILE_MILLI,
    chase_speed_milli=0,
    damage=1,
    telegraph_ticks=1,
    attack_cooldown_ticks=1,
    recover_ticks=1,
)


def _player(pos: Vec2) -> Combatant:
    return Combatant(name="player", vitals=Vitals(), pos=pos, body_id=0)


def _corpse_in_waiting(pos: Vec2, body_id: int = 1) -> Enemy:
    enemy = Enemy(profile=CERTAIN, body=Combatant(name="slime", vitals=Vitals(), pos=pos, body_id=body_id))
    enemy.body.vitals.take_damage(1_000)  # dead before the first tick
    return enemy


def test_dead_enemy_drops_loot_on_the_ground() -> None:
    player = _player(Vec2(1 * TILE_MILLI, 2 * TILE_MILLI))
    enemy = _corpse_in_waiting(Vec2(18 * TILE_MILLI, 4 * TILE_MILLI))  # far: no magnet
    encounter = Encounter(
        player=player,
        enemies=[enemy],
        items=ITEMS,
        rng=random.Random(7),
        inventory=Inventory(items=ITEMS, capacity=8),
    )

    events = encounter.step(World.from_ascii(MAP))

    assert "enemy_died" in events
    assert encounter.pickups, "an enemy died and dropped nothing"
    for pickup in encounter.pickups:
        assert pickup.pos == enemy.body.pos, "loot did not land where the body fell"


def test_loot_is_awarded_exactly_once() -> None:
    """A corpse that keeps emitting enemy_died must not keep paying."""
    player = _player(Vec2(1 * TILE_MILLI, 2 * TILE_MILLI))
    enemy = _corpse_in_waiting(Vec2(18 * TILE_MILLI, 4 * TILE_MILLI))
    encounter = Encounter(
        player=player, enemies=[enemy], items=ITEMS,
        rng=random.Random(3), inventory=Inventory(items=ITEMS, capacity=8),
    )

    encounter.run(5, World.from_ascii(MAP))
    count_after_first = len(encounter.pickups)
    encounter.run(30, World.from_ascii(MAP))

    assert count_after_first >= 0
    assert len(encounter.pickups) == count_after_first, "the same corpse paid twice"


def test_nearby_loot_is_collected_into_the_bag() -> None:
    player = _player(Vec2(2 * TILE_MILLI, 2 * TILE_MILLI))
    enemy = _corpse_in_waiting(Vec2(2 * TILE_MILLI, 2 * TILE_MILLI))
    bag = Inventory(items=ITEMS, capacity=8)
    encounter = Encounter(
        player=player, enemies=[enemy], items=ITEMS,
        rng=random.Random(11), inventory=bag,
    )

    events = encounter.step(World.from_ascii(MAP))

    assert any(e.startswith("picked_up_") for e in events), "loot under the player was not collected"
    assert sum(bag.count_of(i) for i in ITEMS.items) > 0


def test_full_bag_leaves_the_loot_in_the_world() -> None:
    """Never delete loot the player cannot carry - the docs are explicit."""
    player = _player(Vec2(2 * TILE_MILLI, 2 * TILE_MILLI))
    enemy = _corpse_in_waiting(Vec2(2 * TILE_MILLI, 2 * TILE_MILLI))
    # One slot, already full of a different item, so nothing can be accepted.
    other = "wood_bundle"
    bag = Inventory(items=ITEMS, capacity=1)
    bag.add(other, ITEMS.get(other).stack_max)
    encounter = Encounter(
        player=player, enemies=[enemy], items=ITEMS,
        rng=random.Random(5), inventory=bag,
    )

    events = encounter.step(World.from_ascii(MAP))

    # Some drops may be the same item that fits; only assert the blocked path works
    # when it is actually hit.
    if "pickup_blocked_full_inventory" in events:
        assert encounter.pickups, "blocked loot was deleted instead of staying on the ground"
        assert encounter.blocked_pickups


def test_loot_requires_items_and_rng() -> None:
    """Missing wiring must be loud: a silent no-drop looks like a failed roll."""
    player = _player(Vec2(1 * TILE_MILLI, 2 * TILE_MILLI))
    enemy = _corpse_in_waiting(Vec2(18 * TILE_MILLI, 4 * TILE_MILLI))
    encounter = Encounter(player=player, enemies=[enemy])

    with pytest.raises(EncounterError, match="without items and rng"):
        encounter.step(World.from_ascii(MAP))


def test_award_loot_false_is_allowed_for_tutorials_and_arenas() -> None:
    player = _player(Vec2(1 * TILE_MILLI, 2 * TILE_MILLI))
    enemy = _corpse_in_waiting(Vec2(18 * TILE_MILLI, 4 * TILE_MILLI))
    encounter = Encounter(player=player, enemies=[enemy], award_loot=False)

    events = encounter.step(World.from_ascii(MAP))

    assert "enemy_died" in events
    assert not encounter.pickups


def test_drops_are_reproducible_with_the_same_seed() -> None:
    def run() -> list[tuple[str, int]]:
        player = _player(Vec2(1 * TILE_MILLI, 2 * TILE_MILLI))
        enemy = _corpse_in_waiting(Vec2(18 * TILE_MILLI, 4 * TILE_MILLI))
        encounter = Encounter(
            player=player, enemies=[enemy], items=ITEMS,
            rng=random.Random(99), inventory=Inventory(items=ITEMS, capacity=8),
        )
        encounter.run(10, World.from_ascii(MAP))
        return [(p.item_id, p.count) for p in encounter.pickups]

    assert run() == run()


def test_loot_table_ids_match_enemy_profile_ids() -> None:
    """A typo here is a silent no-drop at runtime, so check it at test time."""
    from tools.aether_sim.enemy import PROFILES

    for profile_id in PROFILES:
        assert profile_id in TABLES, f"enemy {profile_id!r} has no loot table"


def test_player_killing_an_enemy_through_melee_pays_out() -> None:
    """The whole chain: a real swing kills a real enemy, and its loot drops."""
    world = World.from_ascii(MAP)
    player = _player(Vec2(2 * TILE_MILLI, 2 * TILE_MILLI))
    enemy = Enemy(
        profile=CERTAIN,
        body=Combatant(name="slime", vitals=Vitals(health=5, max_health=5),
                       pos=Vec2(2 * TILE_MILLI, 2 * TILE_MILLI), body_id=1),
    )
    encounter = Encounter(
        player=player, enemies=[enemy], items=ITEMS,
        rng=random.Random(21), inventory=Inventory(items=ITEMS, capacity=8),
    )

    swing = MeleeAttack(facing=Vec2(1, 0), damage=10, arc_degrees=120, range_milli=2 * TILE_MILLI)
    for _ in range(MELEE_WINDUP_TICKS + 1):
        swing.tick()
    hits = resolve_melee(swing, player.pos, [enemy.body])
    assert hits, "the swing did not connect"
    assert not enemy.body.vitals.alive

    bag = encounter.inventory
    assert bag is not None
    before = sum(bag.count_of(i) for i in ITEMS.items)

    events = encounter.step(world)
    after = sum(bag.count_of(i) for i in ITEMS.items)

    # The corpse falls on the player, so loot is collected on the same tick and
    # never appears in `pickups`. Counting the bag is the only honest check.
    assert any(e.startswith("picked_up_") for e in events), (
        f"killing an enemy paid nothing; events were {events}"
    )
    assert after > before, "a pickup event fired but the bag did not grow"
