"""P1-10 parity: content, inventory and loot, GDScript against Python.

Three modules are covered together because they are one pipeline: a content database
validates the items, an inventory stacks them, a loot table rolls them with the portable
RNG. Testing them apart would leave the seams - the unknown item id that only shows up at
drop time, the full inventory that silently eats a pickup - untested.

Every comparison uses `PortableRng` on both sides. That is not a convenience: the whole
point of `portable_rng.gd` is that a seed means the same thing in both languages, and a
test that used `random.Random` here would be checking nothing at all.

Named `P1-10` in the phase plan; `docs/verification/P1-10.md` records it.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests import gd_subset
from tools.aether_sim.content import ITEM_TYPES
from tools.aether_sim.content import ItemDatabase as PyItemDatabase
from tools.aether_sim.inventory import Inventory as PyInventory
from tools.aether_sim.loot import TABLES as PY_TABLES
from tools.aether_sim.loot import roll_for as py_roll_for
from tools.aether_sim.loot import spawn_pickup_steps as py_spawn_steps
from tools.aether_sim.rng import PortableRng as PyRng

REPO = Path(__file__).resolve().parent.parent
LOGIC = REPO / "scripts" / "logic"
ITEMS_JSON = REPO / "data" / "items" / "items_core.json"

DEPENDS = [
    str(LOGIC / "item_data.gd"),
    str(LOGIC / "item_database.gd"),
    str(LOGIC / "portable_rng.gd"),
    str(LOGIC / "inventory.gd"),
]


@pytest.fixture(scope="module")
def gd() -> dict[str, object]:
    return gd_subset.load(str(LOGIC / "loot.gd"), depends=DEPENDS + [str(LOGIC / "loot.gd")][:0])


@pytest.fixture(scope="module")
def gd_items(gd: dict[str, object]):
    return gd["ItemDatabase"].from_json(ITEMS_JSON.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def py_items() -> PyItemDatabase:
    return PyItemDatabase.load(ITEMS_JSON)


def _py_item_dict(item) -> dict[str, object]:
    """The Python `ItemData` as a dictionary, for comparison with the port's `to_dict`."""
    return {
        "id": item.id,
        "name_key": item.name_key,
        "type": item.type,
        "description_key": item.description_key,
        "value": item.value,
        "stack_max": item.stack_max,
        "icon": item.icon,
    }


# -- content -----------------------------------------------------------------


def test_the_item_database_loads_the_same_items(gd, gd_items, py_items) -> None:
    assert gd_items.is_valid()
    assert gd_items.size() == len(py_items)
    for item_id in py_items.items:
        found = gd_items.find(item_id)
        assert found is not None, item_id
        assert found.to_dict() == _py_item_dict(py_items.get(item_id)), item_id


def test_the_allowed_item_types_are_the_same_list(gd) -> None:
    assert set(gd["ItemData"].ITEM_TYPES) == set(ITEM_TYPES)


def test_an_unknown_item_is_refused_not_invented(gd, gd_items) -> None:
    gd_subset.clear_errors()
    assert gd_items.find("no_such_item") is None
    assert any("unknown item id" in e for e in gd_subset.errors())


def test_a_duplicate_item_id_is_refused(gd) -> None:
    """Two items with one id would make `find` return whichever loaded last."""
    gd_subset.clear_errors()
    dupes = gd["_GdArray"]([
        gd["_GdDictionary"]({"id": "a", "name_key": "k", "type": "potion"}),
        gd["_GdDictionary"]({"id": "a", "name_key": "k", "type": "potion"}),
    ])
    db = gd["ItemDatabase"].from_list(dupes)
    assert not db.is_valid()
    assert any("duplicate item id" in e for e in gd_subset.errors())


def test_an_empty_database_is_refused(gd) -> None:
    gd_subset.clear_errors()
    assert not gd["ItemDatabase"].from_list(gd["_GdArray"]([])).is_valid()
    assert any("empty" in e for e in gd_subset.errors())


def test_an_unknown_item_type_is_refused(gd) -> None:
    gd_subset.clear_errors()
    item = gd["ItemData"].from_dict_new(
        gd["_GdDictionary"]({"id": "x", "name_key": "k", "type": "spaceship"})
    )
    assert not item.is_valid()
    assert any("unknown type" in e for e in gd_subset.errors())


# -- inventory ---------------------------------------------------------------


def _pair_inventory(gd, gd_items, py_items, capacity: int = 8):
    return gd["Inventory"].new(gd_items, capacity), PyInventory(items=py_items, capacity=capacity)


def test_a_fresh_inventory_is_the_same_shape(gd, gd_items, py_items) -> None:
    gd_inv, py_inv = _pair_inventory(gd, gd_items, py_items, 6)
    assert gd_inv.is_empty() and py_inv.is_empty()
    assert gd_inv.to_dict() == py_inv.to_dict()


def test_stacks_fill_existing_slots_before_opening_new_ones(gd, gd_items, py_items) -> None:
    gd_inv, py_inv = _pair_inventory(gd, gd_items, py_items, 6)
    for amount in (1, 2, 4, 3, 7):
        assert gd_inv.add("wood_bundle", amount) is True
        py_inv.add("wood_bundle", amount)
        assert gd_inv.to_dict() == py_inv.to_dict(), f"after adding {amount}"


def test_removing_takes_from_the_last_stack_backwards(gd, gd_items, py_items) -> None:
    gd_inv, py_inv = _pair_inventory(gd, gd_items, py_items, 6)
    for amount in (5, 6, 2):
        gd_inv.add("wood_bundle", amount)
        py_inv.add("wood_bundle", amount)
    assert gd_inv.to_dict() == py_inv.to_dict()
    for amount in (1, 3, 4):
        assert gd_inv.remove("wood_bundle", amount) is True
        py_inv.remove("wood_bundle", amount)
        assert gd_inv.to_dict() == py_inv.to_dict(), f"after removing {amount}"


def test_a_full_inventory_refuses_atomically(gd, gd_items, py_items) -> None:
    """The add must leave *nothing* behind when it does not fit - not a partial stack."""
    gd_inv, py_inv = _pair_inventory(gd, gd_items, py_items, 3)
    # `blade_trainee` stacks to 1, so three of them fill three slots.
    for _ in range(3):
        assert gd_inv.add("blade_trainee", 1) is True
        py_inv.add("blade_trainee", 1)
    assert gd_inv.to_dict() == py_inv.to_dict()

    gd_subset.clear_errors()
    assert gd_inv.add("blade_trainee", 1) is False
    with pytest.raises(Exception):
        py_inv.add("blade_trainee", 1)
    assert gd_inv.to_dict() == py_inv.to_dict(), "a refused add changed the inventory"
    assert any("inventory full" in e for e in gd_subset.errors())


def test_removing_more_than_present_is_refused(gd, gd_items, py_items) -> None:
    gd_inv, py_inv = _pair_inventory(gd, gd_items, py_items, 4)
    gd_inv.add("wood_bundle", 2)
    py_inv.add("wood_bundle", 2)
    gd_subset.clear_errors()
    assert gd_inv.remove("wood_bundle", 5) is False
    with pytest.raises(Exception):
        py_inv.remove("wood_bundle", 5)
    assert gd_inv.count_of("wood_bundle") == py_inv.count_of("wood_bundle") == 2
    assert any("not enough" in e for e in gd_subset.errors())


def test_the_save_round_trip_matches(gd, gd_items, py_items) -> None:
    gd_inv, py_inv = _pair_inventory(gd, gd_items, py_items, 5)
    for item_id, count in (("wood_bundle", 4), ("potion_memory", 2), ("blade_trainee", 1)):
        gd_inv.add(item_id, count)
        py_inv.add(item_id, count)

    # The dictionary goes through `_GdDictionary`: `to_dict()` returns a plain dict in
    # translation, while a save that came from JSON is a `Dictionary` with `.has()`. The
    # port is written against the engine type, so that is what the test supplies.
    raw = gd["_GdDictionary"](dict(gd_inv.to_dict()))
    gd_restored = gd["Inventory"].from_dict(raw, gd_items)
    py_restored = PyInventory.from_dict(py_inv.to_dict(), py_items)
    assert gd_restored.is_valid()
    assert gd_restored.to_dict() == py_restored.to_dict()


def test_a_save_with_a_bad_slot_count_is_refused(gd, gd_items) -> None:
    gd_subset.clear_errors()
    raw = gd["_GdDictionary"]({"capacity": 3, "stacks": gd["_GdArray"]([None, None])})
    inv = gd["Inventory"].from_dict(raw, gd_items)
    assert not inv.is_valid()
    assert any("slot count" in e for e in gd_subset.errors())


def test_a_save_with_an_unknown_item_is_refused(gd, gd_items) -> None:
    """A save that names a deleted item is a migration problem, not a slot to drop."""
    gd_subset.clear_errors()
    raw = gd["_GdDictionary"]({
        "capacity": 2,
        "stacks": gd["_GdArray"]([gd["_GdDictionary"]({"item_id": "ghost", "count": 1}), None]),
    })
    inv = gd["Inventory"].from_dict(raw, gd_items)
    assert not inv.is_valid()
    assert any("unknown item" in e for e in gd_subset.errors())


# -- loot --------------------------------------------------------------------


@pytest.mark.parametrize("table_id", sorted(PY_TABLES))
def test_every_table_rolls_the_same_drops_for_200_seeds(
    gd, gd_items, py_items, table_id: str
) -> None:
    """The core of the phase: identical drops, seed for seed, table for table.

    Drop chances are 60-100%, so a table with a 60% chance produces nothing 40% of the
    time; over 200 seeds both empty and full rows are exercised. The count ranges
    (`min_count`..`max_count`) are what makes `randint` matter, and the boss table's two
    rolls are what makes the loop over `rolls` matter.
    """
    gd_table = gd["LootTable"]
    for seed in range(200):
        gd_drops = [
            (drop["item_id"], drop["count"])
            for drop in gd_table.roll_for(table_id, gd["PortableRng"].new(seed), gd_items)
        ]
        py_drops = [
            (drop.item_id, drop.count)
            for drop in py_roll_for(table_id, PyRng(seed), py_items)
        ]
        assert gd_drops == py_drops, f"{table_id} seed {seed}"


def test_the_table_definitions_match(gd) -> None:
    """Weights and chances, compared field by field.

    A roll comparison over 200 seeds would catch most weight changes, but a change that
    keeps the *sum* the same (70/30 -> 60/40) could pass by luck; this makes it explicit.
    """
    gd_tables = gd["LootTable"].tables()
    assert set(gd_tables.keys()) == set(PY_TABLES.keys())
    for table_id, py_table in PY_TABLES.items():
        gd_table = gd_tables[table_id]
        assert gd_table.drop_chance_percent == py_table.drop_chance_percent, table_id
        assert gd_table.rolls == py_table.rolls, table_id
        gd_entries = [
            (entry["item_id"], entry["weight"], entry["min_count"], entry["max_count"])
            for entry in gd_table.entries
        ]
        py_entries = [
            (entry.item_id, entry.weight, entry.min_count, entry.max_count)
            for entry in py_table.entries
        ]
        assert gd_entries == py_entries, table_id


def test_the_boss_table_really_rolls_twice(gd, gd_items) -> None:
    """The one table with `rolls=2`, checked as a property so a broken loop shows up."""
    gd_table = gd["LootTable"]
    counts = [len(gd_table.roll_for("boss_forest_guardian", gd["PortableRng"].new(s), gd_items))
              for s in range(20)]
    assert all(count == 2 for count in counts), counts


def test_an_unknown_table_is_refused(gd, gd_items) -> None:
    gd_subset.clear_errors()
    assert list(gd["LootTable"].roll_for("no_such_table", gd["PortableRng"].new(1), gd_items)) == []
    assert any("unknown loot table" in e for e in gd_subset.errors())


def test_a_table_naming_a_missing_item_is_refused(gd, gd_items) -> None:
    """Validated at roll time, because a table may be added before its item exists."""
    gd_subset.clear_errors()
    table = gd["LootTable"].new(
        "bad",
        gd["_GdArray"]([gd["_GdDictionary"]({
            "item_id": "ghost_item", "weight": 1, "min_count": 1, "max_count": 1,
        })]),
        100,
        1,
    )
    assert table.is_valid(), "the table itself is well formed"
    assert not table.validate_items(gd_items)
    assert any("references unknown item" in e for e in gd_subset.errors())


def test_a_zero_chance_table_never_drops(gd, gd_items) -> None:
    table = gd["LootTable"].new(
        "never",
        gd["_GdArray"]([gd["_GdDictionary"]({
            "item_id": "wood_bundle", "weight": 1, "min_count": 1, "max_count": 1,
        })]),
        0,
        1,
    )
    for seed in range(30):
        assert list(table.roll(gd["PortableRng"].new(seed))) == []


def test_different_seeds_do_change_the_drops(gd, gd_items) -> None:
    """The guard on the guard: a table that always dropped the same thing would pass."""
    gd_table = gd["LootTable"]
    results = {
        tuple((d["item_id"], d["count"])
              for d in gd_table.roll_for("slime", gd["PortableRng"].new(seed), gd_items))
        for seed in range(60)
    }
    assert len(results) > 1


# -- pickups -----------------------------------------------------------------


def test_the_magnet_radius_is_one_tile(gd) -> None:
    """It used to be two *pixels* - smaller than a tile - so drops were never collected."""
    assert gd["LootTable"].TILE_MILLI == 16000


def test_a_pickup_attracts_within_the_radius_and_not_outside(gd) -> None:
    gd_table, V = gd["LootTable"], gd["Vector2i"]
    near = gd_table.make_pickup("wood_bundle", 1, V(16000, 0))
    assert gd_table.should_attract(near, V(0, 0)), "one tile away must attract"
    far = gd_table.make_pickup("wood_bundle", 1, V(16001, 0))
    assert not gd_table.should_attract(far, V(0, 0)), "one unit past the radius must not"
    # The boundary is inclusive on both axes' squares, so this is the exact edge.
    edge = gd_table.make_pickup("wood_bundle", 1, V(0, -16000))
    assert gd_table.should_attract(edge, V(0, 0))


def test_spawn_steps_match_the_python_ones(gd) -> None:
    gd_steps = list(gd["LootTable"].spawn_pickup_steps(gd["PortableRng"].new(3), 20))
    py_steps = py_spawn_steps(PyRng(3), 20)
    assert gd_steps == py_steps


def test_a_negative_spawn_count_is_refused(gd) -> None:
    gd_subset.clear_errors()
    assert list(gd["LootTable"].spawn_pickup_steps(gd["PortableRng"].new(1), -1)) == []
    assert any("must not be negative" in e for e in gd_subset.errors())


# -- gaps found by mutation testing ------------------------------------------
#
# The mutation run caught 13 of 16 and left three real holes. Each one is a behaviour the
# port could get wrong while every test above still passed.


def test_the_drop_chance_boundary_is_inclusive(gd, gd_items) -> None:
    """`>=` versus `>`: seed 690 draws exactly `drop_chance_percent` on its first word.

    With `>=` (the correct rule) that seed drops nothing for a 60% table, because the draw
    is not *below* the chance. With `>` it drops - one seed in a thousand behaves
    differently, which is invisible in a 200-seed sweep and real in a playthrough.
    """
    lucky = next(seed for seed in range(3000) if gd["PortableRng"].new(seed).randrange(100) == 60)
    table = gd["LootTable"].new(
        "boundary",
        gd["_GdArray"]([gd["_GdDictionary"]({
            "item_id": "wood_bundle", "weight": 1, "min_count": 1, "max_count": 1,
        })]),
        60,
        1,
    )
    assert list(table.roll(gd["PortableRng"].new(lucky))) == [], (
        f"seed {lucky} drew exactly 60 for a 60% table and must not drop"
    )
    # And one seed lower does drop, so the assertion above is not passing on a dead table.
    lower = next(seed for seed in range(3000) if gd["PortableRng"].new(seed).randrange(100) == 59)
    assert len(table.roll(gd["PortableRng"].new(lower))) == 1


def test_a_dry_run_counts_room_in_existing_stacks(gd) -> None:
    """Filling a partially-used stack must not need a free slot.

    `wood_bundle` stacks to 50, so the earlier tests never filled one and the `+ room`
    half of the dry run was never exercised. A 2-slot inventory with 49 wood and nothing
    else can still take one more wood - there is room in the stack - and must refuse 51.
    """
    gd_items = gd["ItemDatabase"].from_json(ITEMS_JSON.read_text(encoding="utf-8"))
    inv = gd["Inventory"].new(gd_items, 1)
    assert inv.add("wood_bundle", int(gd_items.find("wood_bundle").stack_max) - 1) is True
    # One slot, full to one-below capacity: the room is inside the stack, not a new slot.
    assert inv.add("wood_bundle", 1) is True, "adding into existing stack room was refused"
    assert inv.free_slots() == 0
    gd_subset.clear_errors()
    assert inv.add("wood_bundle", 1) is False, "a genuinely full stack must refuse"
    assert any("inventory full" in e for e in gd_subset.errors())


def test_remove_takes_from_the_last_stack_first(gd, gd_items, py_items) -> None:
    """Order matters for the UI: the grid must empty from the bottom.

    `blade_trainee` stacks to 1, so three of them are three separate slots and the order
    is visible. Removing from the front instead of the back leaves the same total count
    but a different grid, and the parity comparison is what catches it.
    """
    gd_inv = gd["Inventory"].new(gd_items, 4)
    py_inv = PyInventory(items=py_items, capacity=4)
    gd_inv.add("blade_trainee", 3)
    py_inv.add("blade_trainee", 3)
    assert gd_inv.to_dict() == py_inv.to_dict()

    gd_inv.remove("blade_trainee", 1)
    py_inv.remove("blade_trainee", 1)
    gd_slots = [slot is not None for slot in gd_inv.to_dict()["stacks"]]
    py_slots = [slot is not None for slot in py_inv.to_dict()["stacks"]]
    assert gd_slots == py_slots
    # The last occupied slot (index 2) is the one that emptied, not the first.
    assert gd_slots == [True, True, False, False], gd_slots


def test_two_partial_stacks_take_more_than_one_new_slot_would(gd) -> None:
    """`needed` is net of existing-stack room; the guard must not count it twice.

    This is the regression test for a bug that shipped on this branch's base: the dry run
    read `needed > free_slots() + _slots_with_room(item)`, but `_slots_needed` *already*
    subtracts that room, so the second term cancelled real pressure. `[50/50, 48/50]` in a
    2-slot bag accepted 50 more wood, wrote 52 into the stacks, then fell into the
    unreachable branch and raised "internal error: 48 items unplaced" - **after** changing
    the bag. 48 items were destroyed and the caller was told nothing was added.

    Both halves are checked: a bag with no free slots but room in a stack must accept, and
    a bag whose stacks are genuinely full must refuse without touching anything.
    """
    gd_items = gd["ItemDatabase"].from_json(ITEMS_JSON.read_text(encoding="utf-8"))
    inv = gd["Inventory"].new(gd_items, 2)
    assert inv.add("wood_bundle", 50) is True
    assert inv.add("wood_bundle", 49) is True
    assert inv.free_slots() == 0
    # Exactly one unit of room is left in the second stack, and no free slot at all.
    assert inv.add("wood_bundle", 1) is True, (
        "a bag with no free slots but room in an existing stack must accept"
    )
    assert inv.count_of("wood_bundle") == 100
    gd_subset.clear_errors()
    assert inv.add("wood_bundle", 1) is False
    assert any("inventory full" in e for e in gd_subset.errors())


def test_an_add_that_does_not_fit_leaves_the_bag_untouched(gd, gd_items, py_items) -> None:
    """The bug this phase found in the Python spec, pinned on both implementations.

    `[50/50, 48/50]` in a 2-slot bag, adding 50: only 2 units of room exist, so it must be
    refused with the bag exactly as it was. The pre-fix code accepted, placed 52 units,
    then failed *after* writing - destroying 48 items while reporting failure.

    This is the most valuable test in the phase: it is a real defect in `main`, found by
    the port, not a hypothetical.
    """
    gd_inv = gd["Inventory"].new(gd_items, 2)
    py_inv = PyInventory(items=py_items, capacity=2)
    for inventory in (gd_inv, py_inv):
        inventory.add("wood_bundle", 49)
        inventory.add("wood_bundle", 49)
    before_gd = gd_inv.to_dict()
    assert before_gd == py_inv.to_dict()

    gd_subset.clear_errors()
    assert gd_inv.add("wood_bundle", 50) is False
    with pytest.raises(Exception):
        py_inv.add("wood_bundle", 50)

    assert gd_inv.to_dict() == before_gd, "a refused add mutated the inventory"
    assert py_inv.to_dict() == before_gd
    assert gd_inv.count_of("wood_bundle") == 98
    assert py_inv.count_of("wood_bundle") == 98
