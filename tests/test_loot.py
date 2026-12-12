"""Phase 7 logic: loot tables, determinism, pickups and spawn timers."""

from __future__ import annotations

import random
from pathlib import Path

import pytest

from tools.aether_sim.content import ItemDatabase
from tools.aether_sim.inventory import Inventory, InventoryError as InvError
from tools.aether_sim.loot import (
    TABLES,
    LootEntry,
    LootError,
    LootTable,
    Pickup,
    roll_for,
    spawn_pickup_steps,
)
from tools.aether_sim.vec import MILLI, Vec2

ROOT = Path(__file__).resolve().parent.parent
ITEMS = ItemDatabase.load(ROOT / "data" / "items" / "items_core.json")


def test_all_tables_reference_real_items() -> None:
    for table in TABLES.values():
        table.validate_items(ITEMS)


def test_same_seed_gives_same_drops() -> None:
    a = roll_for("treant", random.Random(42), ITEMS)
    b = roll_for("treant", random.Random(42), ITEMS)
    assert [(p.item_id, p.count) for p in a] == [(p.item_id, p.count) for p in b]


def test_different_seeds_generally_differ() -> None:
    results = {
        tuple((p.item_id, p.count) for p in roll_for("slime", random.Random(seed), ITEMS))
        for seed in range(40)
    }
    assert len(results) > 1, "a loot table that always drops the same thing is broken"


def test_zero_chance_never_drops() -> None:
    table = LootTable(
        id="never", entries=(LootEntry("wood_bundle"),), drop_chance_percent=0
    )
    assert table.roll(random.Random(1)) == []


def test_boss_drops_two_rolls() -> None:
    table = TABLES["boss_forest_guardian"]
    drops = table.roll(random.Random(7))
    assert len(drops) == 2, "the boss table rolls twice by design"


def test_unknown_item_in_table_is_rejected() -> None:
    table = LootTable(id="bad", entries=(LootEntry("ghost_item"),))
    with pytest.raises(LootError, match="unknown item"):
        table.validate_items(ITEMS)


def test_duplicate_entry_is_rejected() -> None:
    with pytest.raises(LootError, match="twice"):
        LootTable(
            id="dup",
            entries=(LootEntry("wood_bundle"), LootEntry("wood_bundle")),
        )


def test_impossible_chance_is_rejected() -> None:
    with pytest.raises(LootError, match="impossible"):
        LootTable(id="x", entries=(LootEntry("wood_bundle"),), drop_chance_percent=140)


def test_inverted_count_range_is_rejected() -> None:
    with pytest.raises(LootError, match="count range"):
        LootEntry("wood_bundle", min_count=5, max_count=2)


def test_pickup_magnet_radius() -> None:
    near = Pickup(item_id="wood_bundle", count=1, pos=Vec2(MILLI, 0), magnet_radius=2 * MILLI)
    far = Pickup(item_id="wood_bundle", count=1, pos=Vec2(5 * MILLI, 0), magnet_radius=2 * MILLI)
    assert near.should_attract(Vec2(0, 0))
    assert not far.should_attract(Vec2(0, 0))


def test_pickup_into_full_inventory_raises_and_keeps_the_item() -> None:
    """Loot must never vanish silently; the caller has to tell the player."""
    inv = Inventory(items=ITEMS, capacity=1)
    inv.add("potion_small", 9)
    pickup = Pickup(item_id="wood_bundle", count=1, pos=Vec2(0, 0))
    with pytest.raises(InvError, match="inventory full"):
        pickup.collect_into(inv)
    assert pickup.count == 1, "the pickup still exists after a failed collect"


def test_pickup_collects_into_inventory() -> None:
    inv = Inventory(items=ITEMS, capacity=4)
    Pickup(item_id="wood_bundle", count=3, pos=Vec2(0, 0)).collect_into(inv)
    assert inv.count_of("wood_bundle") == 3


def test_spawn_steps_are_within_a_plausible_window() -> None:
    steps = spawn_pickup_steps(random.Random(3), 20)
    assert len(steps) == 20
    assert all(600 <= s < 1800 for s in steps)


def test_negative_spawn_count_is_rejected() -> None:
    with pytest.raises(LootError, match="negative"):
        spawn_pickup_steps(random.Random(1), -1)
