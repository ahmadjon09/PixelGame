"""Crafting recipes and the Sanctuary home base (Phase 9 logic).

Rules from the docs:
  * recipes are data: ingredients -> result, with station and unlock flags
  * a craft must be atomic: if the inventory cannot hold the result, ingredients
    are NOT consumed
  * the Sanctuary is a hub: chest storage, farm plots with growth stages,
    furniture placement on a grid
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .content import ContentError, ItemDatabase, _load_payload, _require_id
from .inventory import Inventory, InventoryError


class CraftingError(RuntimeError):
    """Raised on an invalid recipe or an impossible craft."""


#: Stations. A recipe names the one it needs.
STATIONS: frozenset[str] = frozenset({"hand", "workbench", "forge", "alchemy"})


@dataclass(frozen=True, slots=True)
class Ingredient:
    """One ``count`` of ``item_id`` required by a recipe."""

    item_id: str
    count: int = 1

    def __post_init__(self) -> None:
        if self.count < 1:
            raise CraftingError(f"ingredient {self.item_id!r} needs count >= 1")


@dataclass(frozen=True, slots=True)
class Recipe:
    """A craftable item and what it costs."""

    id: str
    result_item: str
    result_count: int
    ingredients: tuple[Ingredient, ...]
    station: str = "hand"
    requires_flags: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _require_id(self.id, "recipe")
        if self.result_count < 1:
            raise CraftingError(f"recipe {self.id!r} produces nothing")
        if not self.ingredients:
            raise CraftingError(f"recipe {self.id!r} has no ingredients")
        if self.station not in STATIONS:
            raise CraftingError(f"recipe {self.id!r} needs an unknown station {self.station!r}")
        seen: set[str] = set()
        for ingredient in self.ingredients:
            if ingredient.item_id in seen:
                raise CraftingError(
                    f"recipe {self.id!r} lists {ingredient.item_id!r} twice; merge the counts"
                )
            seen.add(ingredient.item_id)

    def missing(self, inventory: Inventory) -> dict[str, int]:
        """What the inventory is short of. Empty dict means craftable."""
        shortfall: dict[str, int] = {}
        for ingredient in self.ingredients:
            have = inventory.count_of(ingredient.item_id)
            if have < ingredient.count:
                shortfall[ingredient.item_id] = ingredient.count - have
        return shortfall


@dataclass(frozen=True, slots=True)
class RecipeBook:
    """All recipes, validated against the item database."""

    recipes: dict[str, Recipe] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.recipes:
            raise CraftingError("recipe book is empty")

    def available(self, inventory: Inventory, flags: set[str], station: str = "hand") -> list[Recipe]:
        return [
            recipe
            for recipe in self.recipes.values()
            if recipe.station == station
            and all(f in flags for f in recipe.requires_flags)
            and not recipe.missing(inventory)
        ]

    def get(self, recipe_id: str) -> Recipe:
        try:
            return self.recipes[recipe_id]
        except KeyError:
            raise CraftingError(f"unknown recipe {recipe_id!r}") from None

    @classmethod
    def from_list(cls, raw: list[dict[str, Any]], items: ItemDatabase) -> "RecipeBook":
        parsed: dict[str, Recipe] = {}
        for entry in raw:
            try:
                recipe = Recipe(
                    id=str(entry["id"]),
                    result_item=str(entry["result_item"]),
                    result_count=int(entry.get("result_count", 1)),
                    ingredients=tuple(
                        Ingredient(str(i["item_id"]), int(i.get("count", 1)))
                        for i in entry["ingredients"]
                    ),
                    station=str(entry.get("station", "hand")),
                    requires_flags=tuple(str(f) for f in entry.get("requires_flags", [])),
                )
            except KeyError as exc:
                raise CraftingError(f"recipe is missing field {exc.args[0]!r}") from exc
            if recipe.id in parsed:
                raise CraftingError(f"duplicate recipe id {recipe.id!r}")
            # every referenced item must exist
            if recipe.result_item not in items:
                raise CraftingError(
                    f"recipe {recipe.id!r} produces unknown item {recipe.result_item!r}"
                )
            for ingredient in recipe.ingredients:
                if ingredient.item_id not in items:
                    raise CraftingError(
                        f"recipe {recipe.id!r} needs unknown item {ingredient.item_id!r}"
                    )
            parsed[recipe.id] = recipe
        return cls(recipes=parsed)

    @classmethod
    def load(cls, path: Path, items: ItemDatabase) -> "RecipeBook":
        return cls.from_list(_load_payload(path, root_key="recipes"), items)


def craft(recipe: Recipe, inventory: Inventory) -> None:
    """Craft atomically.

    Ingredients are removed only after the result is confirmed to fit, so a full
    bag can never eat the materials and produce nothing.

    Raises:
        CraftingError: when ingredients are missing.
        InventoryError: when the result cannot fit (nothing is consumed).
    """
    shortfall = recipe.missing(inventory)
    if shortfall:
        detail = ", ".join(f"{k} x{v}" for k, v in sorted(shortfall.items()))
        raise CraftingError(f"missing ingredients for {recipe.id!r}: {detail}")

    # Probe the result before consuming anything.
    probe = Inventory(items=inventory.items, capacity=inventory.capacity)
    probe.stacks = [
        None if s is None else type(s)(s.item_id, s.count) for s in inventory.stacks
    ]
    try:
        probe.add(recipe.result_item, recipe.result_count)
    except InventoryError as exc:
        raise InventoryError(
            f"cannot craft {recipe.id!r}: {exc} (ingredients untouched)"
        ) from exc

    for ingredient in recipe.ingredients:
        inventory.remove(ingredient.item_id, ingredient.count)
    inventory.add(recipe.result_item, recipe.result_count)


# ---------------------------------------------------------------------------
# Sanctuary: chest storage, farm plots
# ---------------------------------------------------------------------------


@dataclass(slots=True)
class Chest:
    """Shared storage at the Sanctuary. Same rules as the player's bag."""

    capacity: int = 40
    stacks: list[tuple[str, int] | None] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.capacity < 1:
            raise CraftingError("chest capacity must be positive")
        while len(self.stacks) < self.capacity:
            self.stacks.append(None)

    def deposit(self, inventory: Inventory, item_id: str, amount: int) -> None:
        if amount < 1:
            raise CraftingError("deposit amount must be positive")
        inventory.remove(item_id, amount)  # raises if not enough
        free = sum(1 for s in self.stacks if s is None)
        if free == 0:
            # put it back rather than destroy it
            inventory.add(item_id, amount)
            raise CraftingError("chest is full; nothing was moved")
        for index, stack in enumerate(self.stacks):
            if stack is not None and stack[0] == item_id:
                self.stacks[index] = (item_id, stack[1] + amount)
                return
        for index, stack in enumerate(self.stacks):
            if stack is None:
                self.stacks[index] = (item_id, amount)
                return

    def total_of(self, item_id: str) -> int:
        return sum(s[1] for s in self.stacks if s is not None and s[0] == item_id)


#: Farm growth stages, tick-based so they follow the day/night cycle.
GROWTH_STAGES: tuple[str, ...] = ("seed", "sprout", "bud", "bloom")
#: Ticks per stage. 3 stages x 2 in-game hours at 60 ticks.
TICKS_PER_STAGE: int = 7200


@dataclass(slots=True)
class Plot:
    """One farm plot. Growth is a tick counter, not a timer thread."""

    seed_item: str
    growth_ticks: int = 0
    stage: int = 0

    def __post_init__(self) -> None:
        if not self.seed_item:
            raise CraftingError("plot needs a seed item")

    def advance(self, ticks: int) -> bool:
        """Returns True on the tick the plant becomes harvestable."""
        if ticks < 0:
            raise CraftingError("cannot advance growth backwards")
        was_ready = self.is_ready
        self.growth_ticks += ticks
        self.stage = min(len(GROWTH_STAGES) - 1, self.growth_ticks // TICKS_PER_STAGE)
        return self.is_ready and not was_ready

    @property
    def is_ready(self) -> bool:
        return self.stage >= len(GROWTH_STAGES) - 1

    @property
    def stage_name(self) -> str:
        return GROWTH_STAGES[self.stage]
