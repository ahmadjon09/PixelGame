"""World geometry: a grid of solid and walkable tiles.

The world is defined by a small immutable description so tests can build a
world in one line. Collision here is deliberately simple (axis-aligned tiles,
swept per axis) because that is exactly what the GDScript port will do with
``CharacterBody2D`` + tile collisions.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .vec import MILLI, Vec2

#: Tile edge length in milli-units (16 source pixels at 1 px = 1 world unit).
TILE_MILLI: int = 16 * MILLI

#: Characters accepted by ``World.from_ascii``. Terrain kinds that block movement,
#: plus the walkable decorations produced by the island generator.
#: Water is walkable at this layer: swimming is a movement rule, not a collision one.
SOLID_CHARS: frozenset[str] = frozenset({"#", "T", "R"})
WALKABLE_CHARS: frozenset[str] = frozenset({".", ",", "*", "~"})


@dataclass(frozen=True, slots=True)
class World:
    """Immutable tile grid.

    Attributes:
        width: Number of tiles along X.
        height: Number of tiles along Y.
        solids: Frozen set of solid tile coordinates ``(x, y)``.
    """

    width: int
    height: int
    solids: frozenset[tuple[int, int]] = field(default_factory=frozenset)
    #: One-line description used by scenario files and dev logs.
    name: str = "test_world"

    def __post_init__(self) -> None:
        if self.width <= 0 or self.height <= 0:
            raise ValueError("world must have positive dimensions")
        for tx, ty in self.solids:
            if not (0 <= tx < self.width and 0 <= ty < self.height):
                raise ValueError(f"solid tile out of bounds: {(tx, ty)}")

    def is_solid_tile(self, tx: int, ty: int) -> bool:
        return (tx, ty) in self.solids

    def is_solid_at(self, pos: Vec2, radius_milli: int) -> bool:
        """True when the AABB of ``pos`` +- ``radius_milli`` overlaps a solid tile."""
        min_tx, min_ty = self.tile_at(Vec2(pos.x - radius_milli, pos.y - radius_milli))
        max_tx, max_ty = self.tile_at(Vec2(pos.x + radius_milli, pos.y + radius_milli))
        for tx in range(min_tx, max_tx + 1):
            for ty in range(min_ty, max_ty + 1):
                if self.is_solid_tile(tx, ty):
                    return True
        return False

    def tile_at(self, pos: Vec2) -> tuple[int, int]:
        """Tile coordinate containing ``pos``. Floor division, negatives safe."""
        return (pos.x // TILE_MILLI, pos.y // TILE_MILLI)

    def bounds_milli(self) -> tuple[int, int]:
        return (self.width * TILE_MILLI, self.height * TILE_MILLI)

    @classmethod
    def from_ascii(cls, rows: list[str], *, name: str = "ascii_world") -> "World":
        """Build a world from ASCII art.

        Solid: ``#`` rock, ``T`` tree, ``R`` ruin wall.
        Walkable: ``.`` grass, ``,`` path, ``*`` flower, ``~`` water.

        Water is walkable at this layer because swimming is a movement rule, not
        a collision one; the island generator marks it blocking for now and that
        decision is revisited when swimming exists.

        Raises:
            ValueError: on ragged rows or unknown characters.
        """
        if not rows:
            raise ValueError("ascii world needs at least one row")
        width: int = len(rows[0])
        solids: set[tuple[int, int]] = set()
        for ty, row in enumerate(rows):
            if len(row) != width:
                raise ValueError(f"ragged ascii world at row {ty}: {len(row)} != {width}")
            for tx, char in enumerate(row):
                if char in SOLID_CHARS:
                    solids.add((tx, ty))
                elif char in WALKABLE_CHARS:
                    continue
                else:
                    raise ValueError(f"unknown tile char {char!r} at {(tx, ty)}")
        return cls(width=width, height=len(rows), solids=frozenset(solids), name=name)
