"""Phase 9 logic: recipes, atomic crafting, chest storage, farm plots."""

from __future__ import annotations

from pathlib import Path

import pytest

from tools.aether_sim.content import ItemDatabase
from tools.aether_sim.crafting import (
    GROWTH_STAGES,
    TICKS_PER_STAGE,
    Chest,
    CraftingError,
    Ingredient,
    Plot,
    Recipe,
    RecipeBook,
    craft,
)
from tools.aether_sim.inventory import Inventory, InventoryError

ROOT = Path(__file__).resolve().parent.parent
ITEMS = ItemDatabase.load(ROOT / "data" / "items" / "items_core.json")
BOOK = RecipeBook.load(ROOT / "data" / "items" / "recipes_core.json", ITEMS)


def _inv(capacity: int = 8) -> Inventory:
    return Inventory(items=ITEMS, capacity=capacity)


def test_every_recipe_references_real_items() -> None:
    """The loader validates this, so simply loading the book is the test."""
    assert len(BOOK.recipes) >= 4


def test_craft_consumes_ingredients_and_adds_result() -> None:
    inv = _inv()
    inv.add("wood_bundle", 5)
    craft(BOOK.get("forge_travel_blade"), inv)
    assert inv.count_of("wood_bundle") == 0
    assert inv.count_of("blade_trainee") == 1


def test_missing_ingredients_change_nothing() -> None:
    inv = _inv()
    inv.add("wood_bundle", 1)
    with pytest.raises(CraftingError, match="missing ingredients"):
        craft(BOOK.get("forge_travel_blade"), inv)
    assert inv.count_of("wood_bundle") == 1


def test_full_inventory_does_not_eat_ingredients() -> None:
    """Atomicity: a craft that cannot fit its result must not consume anything."""
    inv = _inv(capacity=1)
    inv.add("wood_bundle", 50)  # fills the only slot (stack_max 50)
    recipe = Recipe(
        id="test_blade",
        result_item="blade_trainee",
        result_count=1,
        ingredients=(Ingredient("wood_bundle", 5),),
        station="hand",
    )
    with pytest.raises(InventoryError, match="ingredients untouched"):
        craft(recipe, inv)
    assert inv.count_of("wood_bundle") == 50, "materials must survive a failed craft"


def test_available_recipes_respect_station_and_flags() -> None:
    inv = _inv()
    inv.add("wood_bundle", 20)
    inv.add("bread_travel", 5)
    inv.add("potion_small", 4)

    hand = BOOK.available(inv, flags=set(), station="hand")
    assert {r.id for r in hand} == {"bundle_wood"}

    forge_locked = BOOK.available(inv, flags=set(), station="forge")
    assert forge_locked == [], "the blade needs the guardian flag"

    forge_open = BOOK.available(inv, flags={"guardian_defeated"}, station="forge")
    assert {r.id for r in forge_open} == {"forge_travel_blade"}


def test_duplicate_ingredient_is_rejected() -> None:
    with pytest.raises(CraftingError, match="twice"):
        Recipe(
            id="bad",
            result_item="potion_small",
            result_count=1,
            ingredients=(Ingredient("wood_bundle", 1), Ingredient("wood_bundle", 2)),
        )


def test_unknown_station_is_rejected() -> None:
    with pytest.raises(CraftingError, match="station"):
        Recipe(
            id="bad",
            result_item="potion_small",
            result_count=1,
            ingredients=(Ingredient("wood_bundle", 1),),
            station="moon_oven",
        )


def test_chest_deposit_moves_items() -> None:
    inv = _inv()
    inv.add("wood_bundle", 10)
    chest = Chest(capacity=4)
    chest.deposit(inv, "wood_bundle", 6)
    assert chest.total_of("wood_bundle") == 6
    assert inv.count_of("wood_bundle") == 4


def test_chest_deposit_more_than_carried_raises() -> None:
    inv = _inv()
    inv.add("wood_bundle", 2)
    chest = Chest(capacity=4)
    with pytest.raises(InventoryError):
        chest.deposit(inv, "wood_bundle", 5)
    assert inv.count_of("wood_bundle") == 2


def test_full_chest_does_not_destroy_items() -> None:
    inv = _inv()
    inv.add("wood_bundle", 10)
    inv.add("shard_woods", 1)
    chest = Chest(capacity=1)
    chest.deposit(inv, "wood_bundle", 5)
    with pytest.raises(CraftingError, match="full"):
        chest.deposit(inv, "shard_woods", 1)
    assert inv.count_of("shard_woods") == 1, "the item must return to the bag"


def test_plot_grows_through_every_stage() -> None:
    plot = Plot(seed_item="wood_bundle")
    assert plot.stage_name == GROWTH_STAGES[0]
    seen = [plot.stage_name]
    for _ in range(len(GROWTH_STAGES) - 1):
        plot.advance(TICKS_PER_STAGE)
        seen.append(plot.stage_name)
    assert seen == list(GROWTH_STAGES)
    assert plot.is_ready


def test_plot_reports_ready_exactly_once() -> None:
    plot = Plot(seed_item="wood_bundle")
    ready_events = 0
    for _ in range(50):
        if plot.advance(TICKS_PER_STAGE):
            ready_events += 1
    assert ready_events == 1


def test_plot_cannot_grow_backwards() -> None:
    with pytest.raises(CraftingError, match="backwards"):
        Plot(seed_item="wood_bundle").advance(-1)
