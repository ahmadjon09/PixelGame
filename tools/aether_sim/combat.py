"""Combat rules: melee arcs, hit timing and the memory-reflection loop (Phase 4 logic).

Design goals straight from the docs:
  * enemies telegraph before they hurt you, so every attack has a warning window
  * memory shards can be reflected back - the Warden fights by understanding, not only by cutting
  * every hit resolves through data, so the same rules can run in tests and in-engine

All distances are milli-units, all timings are ticks. No float physics.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from .vec import MILLI, Vec2
from .vitals import Vitals


class CombatError(ValueError):
    """Raised on an illegal combat operation."""


class AttackPhase(Enum):
    """A melee attack is a small timeline, not an instantaneous event."""

    WINDUP = "windup"
    ACTIVE = "active"
    RECOVERY = "recovery"


#: Tick timings for the Warden's basic melee. Tuned to feel responsive, untested in play.
MELEE_WINDUP_TICKS: int = 3
MELEE_ACTIVE_TICKS: int = 4
MELEE_RECOVERY_TICKS: int = 6
MELEE_RANGE_MILLI: int = 20 * MILLI
MELEE_ARC_DEGREES: int = 100
MELEE_DAMAGE: int = 8


@dataclass(slots=True)
class MeleeAttack:
    """Deterministic melee timeline. One attack per swing, no hidden state."""

    facing: Vec2
    phase: AttackPhase = AttackPhase.WINDUP
    ticks_in_phase: int = 0
    damage: int = MELEE_DAMAGE
    range_milli: int = MELEE_RANGE_MILLI
    arc_degrees: int = MELEE_ARC_DEGREES
    #: Targets hit during this swing, so one swing cannot hit the same body twice.
    already_hit: set[int] = field(default_factory=set)

    def __post_init__(self) -> None:
        if self.facing.is_zero():
            raise CombatError("a melee attack needs a facing direction")
        if self.damage <= 0:
            raise CombatError("damage must be positive")

    @property
    def is_active(self) -> bool:
        return self.phase is AttackPhase.ACTIVE

    @property
    def is_finished(self) -> bool:
        return self.phase is AttackPhase.RECOVERY and self.ticks_in_phase >= MELEE_RECOVERY_TICKS

    def tick(self) -> None:
        """Advance one tick through windup -> active -> recovery."""
        self.ticks_in_phase += 1
        if self.phase is AttackPhase.WINDUP and self.ticks_in_phase >= MELEE_WINDUP_TICKS:
            self.phase = AttackPhase.ACTIVE
            self.ticks_in_phase = 0
        elif self.phase is AttackPhase.ACTIVE and self.ticks_in_phase >= MELEE_ACTIVE_TICKS:
            self.phase = AttackPhase.RECOVERY
            self.ticks_in_phase = 0

    def can_hit(self, attacker_pos: Vec2, target_pos: Vec2, target_radius: int) -> bool:
        """True when the target lies inside the arc and reach this tick."""
        if not self.is_active:
            return False
        offset = target_pos - attacker_pos
        distance_sq = offset.length_sq()
        reach = self.range_milli + target_radius
        if distance_sq > reach * reach:
            return False
        if distance_sq == 0:
            return True
        # cos(angle) >= cos(half_arc) in integer form
        dot = offset.x * self.facing.x + offset.y * self.facing.y
        if dot <= 0:
            return False
        # |offset| * |facing| * cos(threshold) <= dot, using squared values to stay integer
        cos_num, cos_den = _cos_thousandths(self.arc_degrees // 2)
        # dot / (|offset|*|facing|) >= cos_num/cos_den  <=>
        # dot * cos_den >= cos_num * |offset| * |facing|
        import math

        offset_len = _safe_isqrt(distance_sq)
        facing_len = _safe_isqrt(self.facing.length_sq())
        return dot * cos_den >= cos_num * offset_len * facing_len


def _safe_isqrt(value: int) -> int:
    if value <= 0:
        return 0
    x = value
    y = (x + 1) // 2
    while y < x:
        x = y
        y = (x + value // x) // 2
    return x


def _cos_thousandths(degrees: int) -> tuple[int, int]:
    """cos at 0.001 resolution using a small fixed table (no float in the sim).

    The table covers 0-90 degrees in 5 degree steps and clamps outside it, which
    is enough for arc tests and keeps the maths identical in GDScript.
    """
    if degrees < 0 or degrees > 180:
        raise CombatError("arc half-angle must be between 0 and 180 degrees")
    half = min(90, degrees)
    table = {
        0: 1000, 5: 996, 10: 985, 15: 966, 20: 940, 25: 906, 30: 866,
        35: 819, 40: 766, 45: 707, 50: 643, 55: 574, 60: 500, 65: 423,
        70: 342, 75: 259, 80: 174, 85: 87, 90: 0,
    }
    nearest = min(table, key=lambda k: abs(k - half))
    return (table[nearest], 1000)


@dataclass(slots=True)
class Combatant:
    """Anything that can be hit: a player, an enemy or the training dummy."""

    name: str
    vitals: Vitals
    pos: Vec2
    radius: int = 5 * MILLI
    #: Stable id used by the "one hit per swing" set.
    body_id: int = 0

    def __post_init__(self) -> None:
        if not self.name:
            raise CombatError("combatant needs a name")


def resolve_melee(
    attack: MeleeAttack, attacker_pos: Vec2, targets: list[Combatant]
) -> list[Combatant]:
    """Apply an active melee swing to every eligible target once.

    Returns the list of targets that actually lost health this tick.
    """
    hits: list[Combatant] = []
    if not attack.is_active:
        return hits
    for target in targets:
        if target.body_id in attack.already_hit:
            continue
        if not target.vitals.alive:
            continue
        if not attack.can_hit(attacker_pos, target.pos, target.radius):
            continue
        lost = target.vitals.take_damage(attack.damage)
        if lost:
            attack.already_hit.add(target.body_id)
            hits.append(target)
    return hits


@dataclass(slots=True)
class Telegraph:
    """An enemy attack warning. The player must be able to *see* it coming."""

    ticks_until_active: int
    damage: int
    range_milli: int = 24 * MILLI

    def __post_init__(self) -> None:
        if self.ticks_until_active < 1:
            raise CombatError(
                "a telegraph needs at least one tick; attacks must be visible before they land"
            )
        if self.damage <= 0:
            raise CombatError("telegraph damage must be positive")

    def tick(self) -> bool:
        """Advance; returns True on the tick the attack becomes active."""
        self.ticks_until_active -= 1
        return self.ticks_until_active == 0


def spell_cost_check(stamina_or_mana: int, cost: int) -> bool:
    """Spells and dashes share one affordability rule; false means 'do not cast'."""
    if cost < 0:
        raise CombatError("cost must not be negative")
    return stamina_or_mana >= cost
