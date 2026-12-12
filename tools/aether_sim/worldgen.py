"""Procedural island layout with hand-authored anchors (Phase 2 logic).

The docs want a ~100x100 island with a forest, a river, ruins, a village
clearing and a hidden chest - and they want secrets placed by hand, not by dice.
So: a deterministic generator draws the terrain, and named anchors are placed
at fixed coordinates on top of it. Nothing is random that a player must find.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from .world import World


class Tile(Enum):
    """Terrain kinds. Only SOLID and WATER block movement."""

    GRASS = "."
    PATH = ","
    TREE = "T"
    ROCK = "#"
    WATER = "~"
    RUIN = "R"
    FLOWER = "*"


SOLID_TILES: frozenset[Tile] = frozenset({Tile.TREE, Tile.ROCK, Tile.RUIN})
#: Tiles the player cannot walk on yet. Water is here only until swimming exists;
#: the docs allow either choice as long as it is documented.
BLOCKING_TILES: frozenset[Tile] = SOLID_TILES | {Tile.WATER}


class WorldgenError(ValueError):
    """Raised when an island cannot be generated as specified."""


@dataclass(frozen=True, slots=True)
class Anchor:
    """A hand-placed point of interest. These are never random."""

    id: str
    tile_x: int
    tile_y: int
    radius: int = 2

    def __post_init__(self) -> None:
        if self.radius < 0:
            raise WorldgenError(f"anchor {self.id!r} has a negative radius")


#: Verdant Wilds anchors. Coordinates are hand-chosen for pacing, not generated.
VERDANT_ANCHORS: tuple[Anchor, ...] = (
    Anchor("village_clearing", 55, 55, radius=7),
    Anchor("ruins", 25, 30, radius=5),
    Anchor("river_dam", 70, 35, radius=4),
    Anchor("guardian_arena", 80, 78, radius=8),
    Anchor("hidden_chest", 12, 88, radius=1),
    Anchor("mira_workshop", 40, 70, radius=4),
    # Quest targets that needed a place in the world. Until these existed the
    # player could not walk to the gate or the beacon, only be teleported there by
    # a test (docs/verification/P6-04.md, "The act is played by script").
    Anchor("verdant_gate", 18, 60, radius=3),
    Anchor("beacon_panel", 55, 49, radius=2),
)


@dataclass(slots=True)
class IslandLayout:
    """A generated island: a tile grid plus its anchors."""

    width: int
    height: int
    tiles: list[list[Tile]] = field(default_factory=list)
    anchors: dict[str, Anchor] = field(default_factory=dict)
    seed: int = 0

    def tile_at(self, x: int, y: int) -> Tile:
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise WorldgenError(f"tile {(x, y)} is outside the island")
        return self.tiles[y][x]

    def is_walkable(self, x: int, y: int) -> bool:
        return self.tile_at(x, y) not in BLOCKING_TILES

    def to_ascii(self) -> list[str]:
        return ["".join(tile.value for tile in row) for row in self.tiles]

    def to_world(self) -> World:
        """Convert to the collision world used by the simulation."""
        solids: set[tuple[int, int]] = set()
        for y, row in enumerate(self.tiles):
            for x, tile in enumerate(row):
                if tile in BLOCKING_TILES:
                    solids.add((x, y))
        return World(width=self.width, height=self.height,
                     solids=frozenset(solids), name="verdant_wilds")

    def count(self, tile: Tile) -> int:
        return sum(row.count(tile) for row in self.tiles)


def generate_verdant(width: int = 100, height: int = 100) -> IslandLayout:
    """Build the Verdant Wilds deterministically.

    The generator uses an integer hash of the coordinates, not ``random``, so the
    island is byte-identical on every machine and in every engine.
    """
    if width < 32 or height < 32:
        raise WorldgenError("an island needs at least 32x32 tiles to hold its anchors")

    layout = IslandLayout(width=width, height=height, seed=0)
    layout.tiles = [[Tile.GRASS for _ in range(width)] for _ in range(height)]

    # Border: an impassable tree ring keeps the player inside the island.
    for x in range(width):
        layout.tiles[0][x] = Tile.TREE
        layout.tiles[height - 1][x] = Tile.TREE
    for y in range(height):
        layout.tiles[y][0] = Tile.TREE
        layout.tiles[y][width - 1] = Tile.TREE

    # Forest patches: clustered, deterministic, never on top of an anchor.
    for y in range(6, height - 6):
        for x in range(6, width - 6):
            noise = _hash2d(x, y)
            if noise % 97 < 22:
                layout.tiles[y][x] = Tile.TREE
            elif noise % 89 < 4:
                layout.tiles[y][x] = Tile.ROCK
            elif noise % 53 < 6:
                layout.tiles[y][x] = Tile.FLOWER

    # River: a vertical band with a bend, and a drivable-ford gap.
    river_x = width // 3
    for y in range(1, height - 1):
        offset = (y // 10) % 3
        for dx in range(2):
            rx = river_x + offset + dx
            if 0 < rx < width - 1:
                layout.tiles[y][rx] = Tile.WATER
    ford_y = height // 2
    for dy in (-1, 0, 1):
        for dx in range(2):
            layout.tiles[ford_y + dy][river_x + dx] = Tile.PATH

    # Anchors: carve a walkable clearing, then decorate by hand-defined kind.
    for anchor in VERDANT_ANCHORS:
        if not (0 < anchor.tile_x < width - 1 and 0 < anchor.tile_y < height - 1):
            raise WorldgenError(f"anchor {anchor.id!r} is outside the island")
        layout.anchors[anchor.id] = anchor
        for dy in range(-anchor.radius, anchor.radius + 1):
            for dx in range(-anchor.radius, anchor.radius + 1):
                tx, ty = anchor.tile_x + dx, anchor.tile_y + dy
                if not (0 < tx < width - 1 and 0 < ty < height - 1):
                    continue
                if dx * dx + dy * dy > (anchor.radius + 1) ** 2:
                    continue
                layout.tiles[ty][tx] = Tile.PATH

    # Ruins get rock walls around a walkable core so they read as a place.
    ruins = layout.anchors["ruins"]
    for dy in range(-ruins.radius, ruins.radius + 1):
        for dx in range(-ruins.radius, ruins.radius + 1):
            if abs(dx) == ruins.radius or abs(dy) == ruins.radius:
                layout.tiles[ruins.tile_y + dy][ruins.tile_x + dx] = Tile.RUIN

    # Guarantee a real door: a path corridor from the core, through the ring,
    # and one tile beyond it. Carving only the ring tile left the wall intact on
    # both sides, which the reachability check caught immediately.
    for dx in range(ruins.radius + 2):
        layout.tiles[ruins.tile_y][ruins.tile_x + dx] = Tile.PATH

    # Roads between the anchors. Hand-placed content needs hand-placed paths:
    # a generated clearing surrounded by generated forest is a closed room.
    _carve_road(layout, layout.anchors["village_clearing"], layout.anchors["ruins"])
    _carve_road(layout, layout.anchors["village_clearing"], layout.anchors["river_dam"])
    _carve_road(layout, layout.anchors["river_dam"], layout.anchors["guardian_arena"])
    _carve_road(layout, layout.anchors["village_clearing"], layout.anchors["mira_workshop"])
    _carve_road(layout, layout.anchors["mira_workshop"], layout.anchors["hidden_chest"])

    _assert_reachable(layout)
    return layout


def _carve_road(layout: IslandLayout, a: Anchor, b: Anchor, width: int = 2) -> None:
    """Carve an L-shaped path between two anchors, wide enough to walk.

    Roads never cut through the border ring, so the island stays sealed.
    """
    x0, y0 = a.tile_x, a.tile_y
    x1, y1 = b.tile_x, b.tile_y
    step_x = 1 if x1 >= x0 else -1
    for x in range(x0, x1 + step_x, step_x):
        for w in range(width):
            row = y0 + w
            if 1 <= row < layout.height - 1 and 1 <= x < layout.width - 1:
                if layout.tiles[row][x] in BLOCKING_TILES:
                    layout.tiles[row][x] = Tile.PATH
    step_y = 1 if y1 >= y0 else -1
    for y in range(y0, y1 + step_y, step_y):
        for w in range(width):
            col = x1 + w
            if 1 <= col < layout.width - 1 and 1 <= y < layout.height - 1:
                if layout.tiles[y][col] in BLOCKING_TILES:
                    layout.tiles[y][col] = Tile.PATH


def _hash2d(x: int, y: int) -> int:
    """Deterministic integer hash. Same value on every platform and in GDScript."""
    h = (x * 374761393 + y * 668265263) & 0xFFFFFFFF
    h = (h ^ (h >> 13)) * 1274126177 & 0xFFFFFFFF
    return h ^ (h >> 16)


def _assert_reachable(layout: IslandLayout) -> None:
    """Every anchor must be walkable and connected to the village clearing."""
    start = layout.anchors["village_clearing"]
    if not layout.is_walkable(start.tile_x, start.tile_y):
        raise WorldgenError("the village clearing must be walkable")

    seen: set[tuple[int, int]] = {(start.tile_x, start.tile_y)}
    queue: list[tuple[int, int]] = [(start.tile_x, start.tile_y)]
    while queue:
        x, y = queue.pop()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = x + dx, y + dy
            if not (0 <= nx < layout.width and 0 <= ny < layout.height):
                continue
            if (nx, ny) in seen:
                continue
            if not layout.is_walkable(nx, ny):
                continue
            seen.add((nx, ny))
            queue.append((nx, ny))

    for anchor_id, anchor in layout.anchors.items():
        if (anchor.tile_x, anchor.tile_y) not in seen:
            raise WorldgenError(
                f"anchor {anchor_id!r} is not reachable from the village clearing"
            )
