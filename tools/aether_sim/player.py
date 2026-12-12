"""Player actor state and movement rules.

All numbers are integer milli-units and integer ticks. Speed is therefore
expressed as *milli-units per tick*, not per second: 60 ticks per second at
1 world unit per second = 1000/60 milli per tick, which we round once here so
the arithmetic stays exact and reproducible in GDScript (which uses ints).
"""

from __future__ import annotations

from dataclasses import dataclass

from .intent import Intent
from .vec import MILLI, Vec2

#: Simulation tick rate. Fixed; never derived from real frame time (C0).
TICK_RATE: int = 60

#: Base walk speed: 2 world units per second => 2000 milli per second.
BASE_SPEED_MILLI_PER_SEC: int = 2 * MILLI


def speed_per_tick(speed_milli_per_sec: int) -> int:
    """Convert milli-units/second to integer milli-units/tick (rounded)."""
    return (speed_milli_per_sec + TICK_RATE // 2) // TICK_RATE


@dataclass(slots=True)
class Player:
    """The Warden. Position is the bottom-centre of the body, like top-down RPGs."""

    pos: Vec2 = Vec2(40 * MILLI, 40 * MILLI)
    facing: Vec2 = Vec2(0, 1)
    #: Half-extent of the collision box in milli-units (a little smaller than the sprite).
    radius: int = 5 * MILLI
    speed_milli_per_sec: int = BASE_SPEED_MILLI_PER_SEC
    moving: bool = False

    def desired_delta(self, intent: Intent) -> Vec2:
        """Velocity for this tick implied by ``intent``.

        Diagonal movement is normalised so it is not faster than axis movement.
        """
        raw = Vec2(intent.move_x, intent.move_y)
        if raw.is_zero():
            return Vec2(0, 0)
        unit = raw.normalised_milli()
        step = speed_per_tick(self.speed_milli_per_sec)
        return Vec2(_scale(unit.x, step), _scale(unit.y, step))

    def apply(self, intent: Intent, delta: Vec2) -> None:
        """Commit the movement that the world resolved as legal."""
        self.pos = self.pos + delta
        self.facing = Vec2(intent.move_x, intent.move_y).axis_sign() if not delta.is_zero() else self.facing
        self.moving = not delta.is_zero()

    def to_dict(self) -> dict[str, object]:
        return {
            "pos": self.pos.to_dict(),
            "facing": self.facing.to_dict(),
            "moving": self.moving,
        }


def _scale(unit_milli: int, step_milli: int) -> int:
    """Multiply a unit vector component by a step length, back to milli-units.

    Rounds half away from zero so that positive and negative directions move by
    the same distance (a plain ``//`` would bias negative movement).
    """
    if unit_milli == 0:
        return 0
    product: int = unit_milli * step_milli
    if product >= 0:
        return (product + MILLI // 2) // MILLI
    return -((-product + MILLI // 2) // MILLI)
