"""Integer world coordinates.

Rationale: float positions would diverge between Python and GDScript on a long
replay. The simulation therefore stores positions in thousandths of a world unit
(``Pos = int``). Determinism over prettiness; the view layer scales them.
"""

from __future__ import annotations

from dataclasses import dataclass

#: Base grid unit. **1 MILLI = 1 source pixel = 1 world unit.**
#: A tile is 16 MILLI (see ``world.TILE_MILLI``), so a "3-tile range" is ``48 * MILLI``.
#:
#: Naming note (learned the hard way in P7-02): "MILLI" is a historical name and is
#: misleading - it is *not* a thousandth of a tile. Every range/speed number must be
#: multiplied by MILLI to become comparable with positions. Mixing raw numbers with
#: MILLI-scaled ones silently produces ranges of 0.3 tiles, which looks like an AI
#: bug and is really a unit bug.
MILLI: int = 1000


@dataclass(frozen=True, slots=True)
class Vec2:
    """A 2D vector in milli-units. Immutable so it is safe to share."""

    x: int = 0
    y: int = 0

    def __add__(self, other: "Vec2") -> "Vec2":
        return Vec2(self.x + other.x, self.y + other.y)

    def __sub__(self, other: "Vec2") -> "Vec2":
        return Vec2(self.x - other.x, self.y - other.y)

    def is_zero(self) -> bool:
        return self.x == 0 and self.y == 0

    def length_sq(self) -> int:
        return self.x * self.x + self.y * self.y

    def axis_sign(self) -> "Vec2":
        """Vector with each component clamped to -1, 0 or 1."""
        return Vec2(_sign(self.x), _sign(self.y))

    def normalised_milli(self) -> "Vec2":
        """Unit-length vector scaled by MILLI, rounded half away from zero.

        Pure integer maths: no floating point anywhere in the simulation.

        The vector is scaled to MILLI *before* the integer square root so that
        tiny inputs such as ``(1, 1)`` keep their precision. Taking ``isqrt`` of
        an unscaled ``(1, 1)`` yields 1, which would make a diagonal step
        sqrt(2) times faster than an axis step (regression: BUG-003).
        """
        if self.is_zero():
            return Vec2(0, 0)
        # Scale to MILLI first, then normalise, so the sqrt keeps precision.
        sx: int = self.x * MILLI
        sy: int = self.y * MILLI
        length: int = _isqrt(sx * sx + sy * sy)
        if length == 0:
            return Vec2(0, 0)
        return Vec2(_div_round(sx * MILLI, length), _div_round(sy * MILLI, length))

    def to_dict(self) -> dict[str, int]:
        return {"x": self.x, "y": self.y}


def _sign(value: int) -> int:
    if value > 0:
        return 1
    if value < 0:
        return -1
    return 0


def _isqrt(value: int) -> int:
    """Integer square root, no float rounding error (Newton's method)."""
    if value <= 0:
        return 0
    x: int = value
    y: int = (x + 1) // 2
    while y < x:
        x = y
        y = (x + value // x) // 2
    return x


def _div_round(numerator: int, denominator: int) -> int:
    """Integer division rounding half away from zero, den > 0."""
    if numerator >= 0:
        return (numerator + denominator // 2) // denominator
    return -((-numerator + denominator // 2) // denominator)
