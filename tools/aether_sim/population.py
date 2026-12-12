"""Populating the island: who lives where.

`generate_verdant()` builds terrain and names eight anchors, and until now nothing
lived on it. The Act I playthrough walked 50 tiles from the beacon to the guardian's
arena through an empty world, which is not a game - it is a walking simulator with
an arithmetic problem.

This module answers "who lives where" from the data that already exists: each anchor
gets a small, deterministic population drawn from `enemy.PROFILES`. Placement is
seeded, so the same island seed always produces the same inhabitants; an island that
reshuffles its monsters on every load is worse than an empty one, because the player
cannot learn it.

Design rules, each for a reason:

- **Never near a safe anchor.** The village clearing and Mira's workshop are places
  the player is meant to stand still and talk; spawning a wolf there makes a
  conversation impossible. Safe anchors are named explicitly rather than guessed.
- **Never on a solid tile.** A treant inside a rock cannot be fought and cannot be
  walked around; it shows up as an enemy that never dies.
- **Never inside another anchor's radius** where the anchor is safe (see above), but
  *inside* the guardian arena's radius when it comes to the boss's guard.
- **Body ids are stable and positive**, because `0` is the player throughout this
  codebase and duplicate ids make two enemies share hit bookkeeping.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from .enemy import Enemy, PROFILES, spawn
from .vec import Vec2
from .world import TILE_MILLI, World
from .worldgen import Anchor

#: Anchors where the player is meant to be safe. No enemies are placed inside them
#: and none within `SAFE_MARGIN_TILES` of their edge.
SAFE_ANCHORS: frozenset[str] = frozenset({"village_clearing", "mira_workshop", "beacon_panel"})

#: How much clear ground to leave around a safe anchor, in tiles.
SAFE_MARGIN_TILES: int = 3

#: Which creatures belong to which kind of place. Keys are anchor ids; `None` is the
#: fallback for the open wilds between anchors.
BESTIARY: dict[str | None, tuple[tuple[str, int], ...]] = {
    None: (("slime", 1), ("wolf", 1)),
    "ruins": (("treant", 2), ("slime", 1)),
    "river_dam": (("slime", 2),),
    "guardian_arena": (("treant", 1),),
    "hidden_chest": (("wolf", 2),),
    "verdant_gate": (("slime", 1),),
}

#: Guards posted inside the boss arena itself. Few, because the boss is the fight.
ARENA_GUARD_COUNT: int = 2


class PopulationError(ValueError):
    """Raised when a population cannot be placed without breaking a rule."""


@dataclass(slots=True)
class Population:
    """The enemies an island holds, plus where each came from."""

    enemies: list[Enemy] = field(default_factory=list)
    #: anchor id -> how many enemies were placed for it (``""`` for the open wilds).
    by_anchor: dict[str, int] = field(default_factory=dict)

    def __len__(self) -> int:
        return len(self.enemies)

    def alive(self) -> list[Enemy]:
        return [e for e in self.enemies if e.body.vitals.alive]


def _tile_centre(tile_x: int, tile_y: int) -> Vec2:
    return Vec2(tile_x * TILE_MILLI + TILE_MILLI // 2, tile_y * TILE_MILLI + TILE_MILLI // 2)


def _too_close_to_safe_anchor(pos: Vec2, anchors: tuple[Anchor, ...]) -> bool:
    for anchor in anchors:
        if anchor.id not in SAFE_ANCHORS:
            continue
        limit = (anchor.radius + SAFE_MARGIN_TILES) * TILE_MILLI
        dx = pos.x - anchor.tile_x * TILE_MILLI
        dy = pos.y - anchor.tile_y * TILE_MILLI
        if dx * dx + dy * dy <= limit * limit:
            return True
    return False


def populate(
    world: World,
    anchors: tuple[Anchor, ...],
    *,
    seed: int = 0,
) -> Population:
    """Place the island's creatures deterministically.

    Walks the anchors in a fixed order (their declared order), places each anchor's
    bestiary around it, then scatters a few wanderers in the open wilds. Everything
    is driven by one `random.Random(seed)`, so the layout is reproducible.

    Raises:
        PopulationError: if the world is too small to hold the safe zones.
    """
    rng = random.Random(seed)
    result = Population()
    next_body_id = 1  # 0 is the player throughout this codebase.

    def place(profile_id: str, pos: Vec2) -> bool:
        nonlocal next_body_id
        if profile_id not in PROFILES:
            raise PopulationError(f"unknown enemy profile {profile_id!r}")
        tile_x, tile_y = world.tile_at(pos)
        if not (0 <= tile_x < world.width and 0 <= tile_y < world.height):
            return False
        if world.is_solid_tile(tile_x, tile_y):
            return False
        if _too_close_to_safe_anchor(pos, anchors):
            return False
        result.enemies.append(spawn(profile_id, pos, next_body_id))
        next_body_id += 1
        return True

    for anchor in anchors:
        if anchor.id in SAFE_ANCHORS:
            result.by_anchor[anchor.id] = 0
            continue
        wanted = BESTIARY.get(anchor.id, ())
        # The arena guards are placed inside the ring, tighter than the open radius.
        spread = min(anchor.radius, 3) if anchor.id == "guardian_arena" else anchor.radius + 2
        placed = 0
        for profile_id, count in wanted:
            for _ in range(count):
                for _attempt in range(60):
                    offset_x = rng.randint(-spread, spread)
                    offset_y = rng.randint(-spread, spread)
                    pos = _tile_centre(anchor.tile_x + offset_x, anchor.tile_y + offset_y)
                    if place(profile_id, pos):
                        placed += 1
                        break
                else:
                    raise PopulationError(
                        f"could not place a {profile_id} near {anchor.id!r}: no walkable ground"
                    )
        result.by_anchor[anchor.id] = placed

    # Wanderers in the open. Kept few: this is sprinkling, not a horde.
    wanderers = 6
    placed_wanderers = 0
    for _ in range(wanderers * 20):
        if placed_wanderers >= wanderers:
            break
        pos = Vec2(rng.randrange(0, world.width * TILE_MILLI), rng.randrange(0, world.height * TILE_MILLI))
        options = BESTIARY[None]
        profile_id = rng.choice(options)[0]
        if place(profile_id, pos):
            placed_wanderers += 1
    result.by_anchor[""] = placed_wanderers

    return result


def attach(sim, population: Population) -> None:
    """Put a population into a running simulation.

    Guards against duplicate body ids, because two enemies sharing an id silently
    share hit bookkeeping and one of them becomes immortal (BUG-005).
    """
    existing = {e.body.body_id for e in getattr(sim, "enemies", [])}
    incoming = {e.body.body_id for e in population.enemies}
    clash = existing & incoming
    if clash:
        raise PopulationError(f"body ids already in the sim: {sorted(clash)}")
    if 0 in incoming:
        raise PopulationError("body id 0 is the player")
    sim.enemies.extend(population.enemies)
