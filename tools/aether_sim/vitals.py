"""Health, stamina and the invulnerability window (Phase 3 logic).

Signal-style output is explicit: every mutation returns events the presentation
layer may react to. Nothing here reaches into a UI node, which is what makes it
portable and testable.
"""

from __future__ import annotations

from dataclasses import dataclass, field

#: Frames of invulnerability after taking a hit (tick-based, C0).
I_FRAMES_TICKS: int = 20

#: Stamina drain per tick while sprinting / per dash, and regen per tick.
SPRINT_DRAIN_PER_TICK: int = 1
DASH_COST: int = 150
STAMINA_REGEN_PER_TICK: int = 2

#: A melee swing costs stamina as well as time.
#:
#: Before this, attacking was free and unlimited: the only brake was the 13-tick
#: swing animation, and holding the button produced 5 swings per second (the swing is
#: 13 ticks, so 4 was already the ceiling - the fifth came from a swing starting on
#: the same tick another finished). Free attacks make stamina a movement-only
#: resource, which turns every fight into "hold attack and walk forward".
ATTACK_COST: int = 60

#: Ticks after a swing ends before the next one may start.
#:
#: Distinct from the swing itself: the 13-tick animation is the attack *committing*,
#: the cooldown is the player *recovering*.
ATTACK_COOLDOWN_TICKS: int = 8


class VitalsError(RuntimeError):
    """Raised on an illegal vitals operation (healing the dead, negative damage)."""


@dataclass(slots=True)
class Vitals:
    """Player resources. All values are integers so they port cleanly to GDScript."""

    max_health: int = 100
    health: int = 100
    max_stamina: int = 1000
    stamina: int = 1000
    invulnerable_ticks: int = 0
    alive: bool = True
    events: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.max_health <= 0 or self.max_stamina <= 0:
            raise VitalsError("maximums must be positive")
        if not 0 <= self.health <= self.max_health:
            raise VitalsError("health must be within [0, max_health]")
        if not 0 <= self.stamina <= self.max_stamina:
            raise VitalsError("stamina must be within [0, max_stamina]")
        self.alive = self.health > 0

    # -- damage -------------------------------------------------------------

    def take_damage(self, amount: int) -> int:
        """Apply damage and return the health actually lost.

        Returns 0 while invulnerable or dead: no exceptions here because enemy
        attacks are allowed to land on an i-framed player every tick. The event
        log records it so tests can assert the invulnerability window works.
        """
        if amount < 0:
            raise VitalsError("damage must not be negative")
        self.events = []
        if not self.alive:
            self.events.append("damage_ignored_dead")
            return 0
        if self.invulnerable_ticks > 0:
            self.events.append("damage_ignored_iframes")
            return 0
        before = self.health
        self.health = max(0, self.health - amount)
        self.invulnerable_ticks = I_FRAMES_TICKS
        self.events.append("damaged")
        if self.health == 0:
            self.alive = False
            self.events.append("died")
        return before - self.health

    def heal(self, amount: int) -> int:
        """Heal up to max. Healing a corpse is an error, not a resurrection."""
        if amount < 0:
            raise VitalsError("heal must not be negative")
        self.events = []
        if not self.alive:
            raise VitalsError("cannot heal a dead player; respawn instead")
        before = self.health
        self.health = min(self.max_health, self.health + amount)
        healed = self.health - before
        if healed:
            self.events.append("healed")
        return healed

    # -- stamina ------------------------------------------------------------

    def spend_stamina(self, amount: int) -> bool:
        """Spend stamina if available. Returns whether it was spent."""
        if amount < 0:
            raise VitalsError("stamina cost must not be negative")
        self.events = []
        if self.stamina < amount:
            self.events.append("stamina_empty")
            return False
        self.stamina -= amount
        self.events.append("stamina_spent")
        return True

    def regen_stamina(self) -> None:
        if self.stamina < self.max_stamina:
            self.stamina = min(self.max_stamina, self.stamina + STAMINA_REGEN_PER_TICK)

    # -- per-tick ------------------------------------------------------------

    def tick(self, sprinting: bool = False) -> None:
        """Advance one tick: i-frames count down, stamina drains or regenerates."""
        if not self.alive:
            return
        if self.invulnerable_ticks > 0:
            self.invulnerable_ticks -= 1
        if sprinting:
            if self.stamina > 0:
                self.stamina = max(0, self.stamina - SPRINT_DRAIN_PER_TICK)
        else:
            self.regen_stamina()

    @property
    def can_sprint(self) -> bool:
        return self.alive and self.stamina > 0

    def to_dict(self) -> dict[str, object]:
        return {
            "health": self.health,
            "max_health": self.max_health,
            "stamina": self.stamina,
            "max_stamina": self.max_stamina,
            "invulnerable_ticks": self.invulnerable_ticks,
            "alive": self.alive,
        }


def scaled_fraction(value: int, maximum: int) -> int:
    """Percentage 0-100 for a bar. Integer maths; no float drift in a save."""
    if maximum <= 0:
        raise VitalsError("maximum must be positive")
    return (value * 100) // maximum
