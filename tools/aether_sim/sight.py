"""Line of sight and separation steering (closing the Phase 7 gap).

Two things the docs ask for that radius-only aggro cannot do:

1. **Line of sight** - a wall between enemy and player must break aggro, otherwise
   enemies chase through stone and the world stops feeling physical.
2. **Separation** - enemies must not stack into one sprite, or three wolves look
   like one wolf with three health bars.

Both are implemented with integer grid walks so they port to GDScript unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass

from .vec import MILLI, Vec2
from .world import TILE_MILLI, World


def has_line_of_sight(world: World, start: Vec2, end: Vec2) -> bool:
    """Bresenham walk between two points; false if any solid tile is crossed.

    The walk samples tile centres, which is enough for 16x16 tiles and avoids
    floating-point stepping entirely.
    """
    x0, y0 = world.tile_at(start)
    x1, y1 = world.tile_at(end)
    dx = abs(x1 - x0)
    dy = abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx - dy

    x, y = x0, y0
    while True:
        if (x, y) != (x0, y0) and world.is_solid_tile(x, y):
            return False
        if x == x1 and y == y1:
            return True
        e2 = 2 * err
        if e2 > -dy:
            err -= dy
            x += sx
        if e2 < dx:
            err += dx
            y += sy


@dataclass(frozen=True, slots=True)
class SeparationResult:
    """A nudge that keeps bodies apart without breaking their own steering."""

    offset: Vec2
    crowded: bool


def separate(
    pos: Vec2,
    neighbours: list[Vec2],
    radius_milli: int,
    push_milli: int = 250,
) -> SeparationResult:
    """Push a body away from overlapping neighbours.

    Only *overlapping* bodies push: enemies at a comfortable distance never
    feel the force, so patrol paths stay stable.
    """
    if radius_milli <= 0:
        raise ValueError("radius must be positive")
    if push_milli < 0:
        raise ValueError("push must not be negative")

    total_x = 0
    total_y = 0
    crowded = False
    min_distance = radius_milli * 2

    for other in neighbours:
        offset = pos - other
        distance_sq = offset.length_sq()
        if distance_sq == 0:
            # Exactly stacked: pick a deterministic direction, never random.
            total_x += push_milli
            crowded = True
            continue
        if distance_sq >= min_distance * min_distance:
            continue
        crowded = True
        # integer normalisation: scale by push*radius / distance
        length = _isqrt(distance_sq)
        total_x += (offset.x * push_milli) // length
        total_y += (offset.y * push_milli) // length

    # Clamp the total so a crowd cannot launch a body across the map.
    max_push = push_milli * 2
    total_x = max(-max_push, min(max_push, total_x))
    total_y = max(-max_push, min(max_push, total_y))
    return SeparationResult(offset=Vec2(total_x, total_y), crowded=crowded)


def _isqrt(value: int) -> int:
    if value <= 0:
        return 0
    x = value
    y = (x + 1) // 2
    while y < x:
        x = y
        y = (x + value // x) // 2
    return x
