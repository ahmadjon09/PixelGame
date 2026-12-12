"""Phase 3 logic: inventory stacking, capacity and atomicity."""

from __future__ import annotations

from pathlib import Path

import pytest

from tools.aether_sim.content import ContentError, ItemDatabase
from tools.aether_sim.inventory import Inventory, InventoryError, Stack

ROOT = Path(__file__).resolve().parent.parent
ITEMS = ItemDatabase.load(ROOT / "data" / "items" / "items_core.json")


def test_add_stacks_up_to_stack_max() -> None:
    inv = Inventory(items=ITEMS, capacity=4)
    inv.add("potion_small", 5)
    inv.add("potion_small", 6)
    assert inv.count_of("potion_small") == 11
    assert inv.stacks[0] == Stack("potion_small", 9)
    assert inv.stacks[1] == Stack("potion_small", 2)


def test_unique_items_take_one_slot_each() -> None:
    inv = Inventory(items=ITEMS, capacity=4)
    inv.add("shard_woods")
    inv.add("shard_ruins")
    inv.add("shard_river")
    assert inv.free_slots() == 1


def test_adding_beyond_capacity_is_atomic() -> None:
    inv = Inventory(items=ITEMS, capacity=1)
    inv.add("potion_small", 9)
    with pytest.raises(InventoryError, match="inventory full"):
        inv.add("potion_small", 10)
    assert inv.count_of("potion_small") == 9, "a failed add must not partially fill"


def test_unknown_item_is_rejected() -> None:
    inv = Inventory(items=ITEMS, capacity=2)
    with pytest.raises(ContentError, match="unknown item id"):
        inv.add("not_a_real_item")


def test_remove_more_than_present_is_an_error_and_changes_nothing() -> None:
    inv = Inventory(items=ITEMS, capacity=2)
    inv.add("bread_travel", 3)
    with pytest.raises(InventoryError, match="not enough"):
        inv.remove("bread_travel", 4)
    assert inv.count_of("bread_travel") == 3


def test_remove_empties_slots_backwards() -> None:
    inv = Inventory(items=ITEMS, capacity=3)
    inv.add("wood_bundle", 60)  # 50 + 10
    inv.remove("wood_bundle", 50)
    assert inv.count_of("wood_bundle") == 10
    assert inv.stacks[0] == Stack("wood_bundle", 10)
    assert inv.stacks[1] is None


def test_remove_all_clears_the_slot() -> None:
    inv = Inventory(items=ITEMS, capacity=2)
    inv.add("shard_woods")
    inv.remove("shard_woods")
    assert inv.is_empty()


def test_non_positive_amounts_are_rejected() -> None:
    inv = Inventory(items=ITEMS, capacity=2)
    with pytest.raises(InventoryError, match="positive"):
        inv.add("potion_small", 0)
    with pytest.raises(InventoryError, match="positive"):
        inv.remove("potion_small", 0)


def test_inventory_round_trips_through_save_dict() -> None:
    inv = Inventory(items=ITEMS, capacity=4)
    inv.add("potion_small", 12)
    inv.add("shard_woods")
    payload = inv.to_dict()
    restored = Inventory.from_dict(payload, ITEMS)
    assert restored.to_dict() == payload
    assert restored.count_of("potion_small") == 12


def test_save_with_unknown_item_is_rejected() -> None:
    payload = {"capacity": 2, "stacks": [{"item_id": "ghost_item", "count": 1}, None]}
    with pytest.raises(InventoryError, match="unknown item"):
        Inventory.from_dict(payload, ITEMS)


def test_save_exceeding_stack_max_is_rejected() -> None:
    payload = {"capacity": 1, "stacks": [{"item_id": "potion_small", "count": 999}]}
    with pytest.raises(InventoryError, match="stack_max"):
        Inventory.from_dict(payload, ITEMS)


def test_slot_count_mismatch_is_rejected() -> None:
    payload = {"capacity": 4, "stacks": [None]}
    with pytest.raises(InventoryError, match="does not match capacity"):
        Inventory.from_dict(payload, ITEMS)
