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

#: Base walk speed: **100 px/s**, which is 6.25 tiles/s on a 16x16 grid.
#:
#: History and why this number is not 200: the constant used to be ``2 * MILLI``
#: (2 px/s) because the comment read "2 world units per second" while one world
#: unit here is a *pixel*, not a tile. At 2 px/s a single 16 px tile took 8
#: seconds and the 1600 px island took 13 minutes - not a walkable world.
#:
#: The GDScript plan names ``speed: float = 200.0``, which at 16x16 tiles would be
#: 12.5 tiles/s: the player would cross the whole 100-tile island in 8 seconds and
#: every corridor would flick past. 100 px/s keeps the plan's *feel* target (fast,
#: responsive top-down movement) while staying readable at this tile size. This is
#: a deliberate deviation from the plan's literal number, recorded in
#: ``docs/verification/P1-02.md``; it needs a real playtest to confirm (B-02).
BASE_SPEED_MILLI_PER_SEC: int = 100 * MILLI

#: Sprint multiplier, matching the GDScript plan's sprint tuning hook.
SPRINT_SPEED_MILLI_PER_SEC: int = 150 * MILLI

#: Dash tuning (Phase 4 docs: "dash/dodge-roll: i-frames, stamina cost, cooldown").
#: A dash covers a fixed distance in fixed ticks, so it is identical in every replay.
#: A dash covers ~2.5 tiles: 8 ticks at 3x walk speed (300 px/s = 18.75 tiles/s).
DASH_TICKS: int = 8
DASH_SPEED_MILLI_PER_SEC: int = 300 * MILLI
#: Ticks of invulnerability granted by a dash. Shorter than the dash itself, so a
#: dash is a dodge window and not an escape button.
DASH_I_FRAMES_TICKS: int = 10
#: Ticks before another dash may start.
DASH_COOLDOWN_TICKS: int = 36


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
    #: Ticks of dash movement still owed, and ticks until another dash is allowed.
    dash_ticks_left: int = 0
    dash_cooldown: int = 0
    #: True on ticks the player actually spent stamina to move faster.
    sprinting: bool = False

    @property
    def is_dashing(self) -> bool:
        return self.dash_ticks_left > 0

    def can_dash(self) -> bool:
        return self.dash_ticks_left == 0 and self.dash_cooldown == 0

    def begin_dash(self, intent: Intent) -> bool:
        """Start a dash. Returns False when one is already running or on cooldown."""
        if not self.can_dash():
            return False
        # A dash with no movement input still dashes: it goes where the player looks.
        direction = Vec2(intent.move_x, intent.move_y)
        if direction.is_zero():
            direction = self.facing
        # axis_sign() returns a new Vec2; assigning is what actually turns the player.
        self.facing = direction.axis_sign()
        self.dash_ticks_left = DASH_TICKS
        self.dash_cooldown = DASH_COOLDOWN_TICKS
        return True

    def tick_dash(self) -> None:
        """Count the dash and its cooldown down by one tick."""
        if self.dash_ticks_left > 0:
            self.dash_ticks_left -= 1
        if self.dash_cooldown > 0:
            self.dash_cooldown -= 1

    @property
    def is_sprinting(self) -> bool:
        return self.sprinting

    def desired_delta(self, intent: Intent, sprinting: bool = False) -> Vec2:
        """Velocity for this tick implied by ``intent``.

        Diagonal movement is normalised so it is not faster than axis movement.
        Sprinting is a movement mode, not an action: the caller decides whether the
        player can afford it, so this stays a pure calculation.
        """
        if self.is_dashing:
            # A dash keeps its direction for its whole duration; letting the player
            # steer mid-dash would make it a second, faster walk.
            step = speed_per_tick(DASH_SPEED_MILLI_PER_SEC)
            # `facing` is -1/0/1, not milli-scaled, so multiply directly instead of
            # going through _scale() (which expects a milli-unit direction and gave
            # zero for every axis-aligned dash).
            return Vec2(self.facing.x * step, self.facing.y * step)

        raw = Vec2(intent.move_x, intent.move_y)
        if raw.is_zero():
            return Vec2(0, 0)
        unit = raw.normalised_milli()
        speed = SPRINT_SPEED_MILLI_PER_SEC if sprinting else self.speed_milli_per_sec
        step = speed_per_tick(speed)
        return Vec2(_scale(unit.x, step), _scale(unit.y, step))

    def apply(self, intent: Intent, delta: Vec2) -> None:
        """Commit the movement that the world resolved as legal."""
        self.pos = self.pos + delta
        # Only a *directional intent* may turn the player. An empty intent during a
        # dash has axis_sign() == (0, 0), which used to wipe the dash direction on
        # its second tick and stop the burst dead after one step.
        intended = Vec2(intent.move_x, intent.move_y)
        if not intended.is_zero():
            self.facing = intended.axis_sign()
        self.moving = not delta.is_zero()

    def to_dict(self) -> dict[str, object]:
        return {
            "pos": self.pos.to_dict(),
            "facing": self.facing.to_dict(),
            "moving": self.moving,
            "dashing": self.is_dashing,
            "dash_cooldown": self.dash_cooldown,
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
