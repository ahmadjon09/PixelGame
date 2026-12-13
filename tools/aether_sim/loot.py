"""Loot tables, drops and pickup magnets (Phase 7 logic).

Rules:
  * rolls are deterministic given the same seeded RNG - a run must be replayable
  * a table's weights must sum sensibly and every entry must name a real item
  * drop chances are integers in percent, never floats, so they port exactly
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from .content import ItemDatabase
from .inventory import Inventory
from .rng import PortableRng
from .vec import MILLI, Vec2
from .world import TILE_MILLI


class LootError(ValueError):
    """Raised on an invalid loot table or a broken drop."""


@dataclass(frozen=True, slots=True)
class LootEntry:
    """One possible drop: an item id, a weight and a stack range."""

    item_id: str
    weight: int = 10
    min_count: int = 1
    max_count: int = 1

    def __post_init__(self) -> None:
        if self.weight <= 0:
            raise LootError(f"loot entry {self.item_id!r} needs a positive weight")
        if self.min_count < 1 or self.max_count < self.min_count:
            raise LootError(f"loot entry {self.item_id!r} has an invalid count range")


@dataclass(frozen=True, slots=True)
class LootTable:
    """Weighted table plus the chance that anything drops at all."""

    id: str
    entries: tuple[LootEntry, ...]
    drop_chance_percent: int = 100
    rolls: int = 1

    def __post_init__(self) -> None:
        if not self.id:
            raise LootError("loot table needs an id")
        if not self.entries:
            raise LootError(f"loot table {self.id!r} is empty")
        if not 0 <= self.drop_chance_percent <= 100:
            raise LootError(f"loot table {self.id!r} has an impossible chance")
        if self.rolls < 0:
            raise LootError(f"loot table {self.id!r} has a negative roll count")
        seen: set[str] = set()
        for entry in self.entries:
            if entry.item_id in seen:
                raise LootError(f"loot table {self.id!r} lists {entry.item_id!r} twice")
            seen.add(entry.item_id)

    def validate_items(self, items: ItemDatabase) -> None:
        for entry in self.entries:
            if entry.item_id not in items:
                raise LootError(
                    f"loot table {self.id!r} references unknown item {entry.item_id!r}"
                )

    def roll(self, rng: PortableRng | random.Random) -> list[tuple[str, int]]:
        """Roll the table. Returns ``[(item_id, count), ...]``.

        `rng` is typed as the portable generator because that is what the GDScript port
        uses and what a replay needs. A `random.Random` is still accepted: it has the same
        three methods, and older tests (and any ad-hoc script) pass one. The two produce
        different sequences from the same seed - that is the whole reason `PortableRng`
        exists - so a test that compares a replay to a recording must use `PortableRng`.
        """
        if rng.randrange(100) >= self.drop_chance_percent:
            return []
        results: list[tuple[str, int]] = []
        for _ in range(self.rolls):
            total = sum(entry.weight for entry in self.entries)
            pick = rng.randrange(total)
            cursor = 0
            for entry in self.entries:
                cursor += entry.weight
                if pick < cursor:
                    count = rng.randint(entry.min_count, entry.max_count)
                    results.append((entry.item_id, count))
                    break
        return results


#: Island 1 tables. Numbers are placeholders, not balanced.
TABLES: dict[str, LootTable] = {
    "slime": LootTable(
        id="slime",
        entries=(LootEntry("wood_bundle", weight=70, min_count=1, max_count=2),
                 LootEntry("potion_small", weight=30)),
        drop_chance_percent=60,
    ),
    "wolf": LootTable(
        id="wolf",
        entries=(LootEntry("bread_travel", weight=60),
                 LootEntry("wood_bundle", weight=40, min_count=1, max_count=3)),
        drop_chance_percent=75,
    ),
    "treant": LootTable(
        id="treant",
        entries=(LootEntry("wood_bundle", weight=50, min_count=2, max_count=4),
                 LootEntry("potion_memory", weight=25),
                 LootEntry("blade_trainee", weight=5)),
        drop_chance_percent=100,
    ),
    "boss_forest_guardian": LootTable(
        id="boss_forest_guardian",
        entries=(LootEntry("potion_memory", weight=50, min_count=2, max_count=3),
                 LootEntry("blade_trainee", weight=50)),
        drop_chance_percent=100,
        rolls=2,
    ),
}


@dataclass(slots=True)
class Pickup:
    """A dropped item lying in the world, with a magnet radius."""

    item_id: str
    count: int
    pos: Vec2
    #: Pickup radius. Was `2 * MILLI` - two *pixels*, smaller than one 16 px tile,
    #: so a player had to stand exactly on a drop to collect it. Loot fell one tile
    #: away in every real fight and was never picked up.
    magnet_radius: int = TILE_MILLI

    def __post_init__(self) -> None:
        if self.count < 1:
            raise LootError("pickup count must be positive")
        if self.magnet_radius < 0:
            raise LootError("magnet radius must not be negative")

    def should_attract(self, player_pos: Vec2) -> bool:
        return (self.pos - player_pos).length_sq() <= self.magnet_radius ** 2

    def collect_into(self, inventory: Inventory) -> None:
        """Move the pickup into an inventory, refusing silently-lost loot.

        Raises:
            InventoryError: when the inventory cannot hold it - the caller must
            tell the player, not delete the item.
        """
        inventory.add(self.item_id, self.count)


def roll_for(
    table_id: str, rng: PortableRng | random.Random, items: ItemDatabase
) -> list[Pickup]:
    """Roll a table and turn the results into world pickups at the origin."""
    try:
        table = TABLES[table_id]
    except KeyError:
        raise LootError(f"unknown loot table {table_id!r}") from None
    table.validate_items(items)
    return [
        Pickup(item_id=item_id, count=count, pos=Vec2(0, 0))
        for item_id, count in table.roll(rng)
    ]


def spawn_pickup_steps(rng: PortableRng | random.Random, count: int) -> list[int]:
    """Tick offsets at which spawners respawn enemies.

    Kept separate from the table so a spawner can be tested without items.
    Raises if the requested count is negative - a silent zero would hide a bug.
    """
    if count < 0:
        raise LootError("spawn count must not be negative")
    return [rng.randint(600, 1799) for _ in range(count)]
