"""The Forest Guardian: a multi-phase boss with telegraphed patterns (Phase 7).

Design rules taken from the docs:
  * three visible attack patterns, each with a warning the player can read
  * a phase change at 50% health that changes the pattern set, not just the numbers
  * the arena locks during the fight; losing means retry, and the defeat flag is
    written only on a real kill (docs: "boss flag faqat haqiqiy g'alabada yoziladi")
  * the Guardian is a protector, not a villain - so it stops at the phase change
    to show intent rather than only speeding up like a generic boss
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from .combat import Combatant, Telegraph
from .vec import MILLI, Vec2
from .world import TILE_MILLI


class BossError(ValueError):
    """Raised on an invalid boss configuration or illegal transition."""


class BossPhase(Enum):
    """Phase one threatens a lane, phase two denies the ground."""

    AWAKENING = "awakening"
    ROOTS = "roots"
    STORM = "storm"      # phase two
    DEFEATED = "defeated"


class Pattern(Enum):
    """The three readable attacks. Each maps to a different safe response."""

    SLAM = "slam"            # area around the Guardian: step away
    THORN_LINE = "thorn_line"  # a line along the facing axis: step aside
    BANK_CLAIM = "bank_claim"  # three lanes, one gap: find the gap


#: Pattern cycle per phase. Deterministic, so a fight can be replayed and tested.
PHASE_ONE_CYCLE: tuple[Pattern, ...] = (Pattern.SLAM, Pattern.THORN_LINE)
PHASE_TWO_CYCLE: tuple[Pattern, ...] = (
    Pattern.SLAM,
    Pattern.THORN_LINE,
    Pattern.BANK_CLAIM,
)

PHASE_CHANGE_AT: int = 50  # percent


@dataclass(slots=True)
class BossFight:
    """Deterministic boss controller. Owns the state, not the rendering."""

    body: Combatant
    arena_center: Vec2
    arena_radius: int = 10 * TILE_MILLI
    phase: BossPhase = BossPhase.AWAKENING
    pattern_index: int = 0
    phase_ticks: int = 0
    telegraph: Telegraph | None = None
    active_pattern: Pattern | None = None
    arena_locked: bool = False
    #: Set once, only on a genuine kill.
    defeated: bool = False
    events: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.arena_radius <= 0:
            raise BossError("arena radius must be positive")
        if not self.body.vitals.max_health:
            raise BossError("boss needs health")

    # -- lifecycle -----------------------------------------------------------

    def begin(self) -> None:
        """Lock the arena and start the fight. Idempotent."""
        if self.phase is BossPhase.DEFEATED:
            raise BossError("cannot begin a defeated fight")
        if self.arena_locked:
            return
        self.arena_locked = True
        self.phase = BossPhase.ROOTS
        self.events = ["boss_arena_locked", "boss_fight_started"]

    def tick(self, player_pos: Vec2) -> list[str]:
        """Advance one tick of the fight and return events to display."""
        self.events = []
        if self.phase is BossPhase.DEFEATED:
            return self.events
        if not self.arena_locked:
            raise BossError("tick() called before begin()")

        if not self.body.vitals.alive:
            self._on_death()
            return self.events

        self.phase_ticks += 1
        self._maybe_enter_phase_two()

        # Keep the arena honest: the player cannot leave during a fight.
        offset = player_pos - self.arena_center
        if offset.length_sq() > self.arena_radius * self.arena_radius:
            self.events.append("player_outside_arena")

        if self.telegraph is None:
            if self.phase_ticks % self._pattern_breather() == 0:
                self._start_pattern(player_pos)
        else:
            if self.telegraph.tick():
                self.events.append(f"boss_attack_{self.active_pattern.value}")
                self.telegraph = None
                self.active_pattern = None

        return self.events

    # -- internals -----------------------------------------------------------

    def _pattern_breather(self) -> int:
        """Ticks between attacks. Phase two is faster but never frantic."""
        return 40 if self.phase is BossPhase.ROOTS else 30

    def _current_cycle(self) -> tuple[Pattern, ...]:
        return PHASE_ONE_CYCLE if self.phase is BossPhase.ROOTS else PHASE_TWO_CYCLE

    def _start_pattern(self, player_pos: Vec2) -> None:
        cycle = self._current_cycle()
        pattern = cycle[self.pattern_index % len(cycle)]
        self.pattern_index += 1
        self.active_pattern = pattern

        damage, telegraph_ticks = self._pattern_stats(pattern)
        self.telegraph = Telegraph(ticks_until_active=telegraph_ticks, damage=damage)
        self.events.append(f"boss_telegraph_{pattern.value}")

    def _pattern_stats(self, pattern: Pattern) -> tuple[int, int]:
        base = 10 if self.phase is BossPhase.ROOTS else 14
        if pattern is Pattern.SLAM:
            return (base, 24 if self.phase is BossPhase.ROOTS else 18)
        if pattern is Pattern.THORN_LINE:
            return (base - 2, 18 if self.phase is BossPhase.ROOTS else 14)
        return (base + 4, 26)  # BANK_CLAIM, phase two only: big damage, long warning

    def _maybe_enter_phase_two(self) -> None:
        if self.phase is not BossPhase.ROOTS:
            return
        percent = (self.body.vitals.health * 100) // self.body.vitals.max_health
        if percent <= PHASE_CHANGE_AT:
            self.phase = BossPhase.STORM
            self.phase_ticks = 0
            self.telegraph = None
            self.active_pattern = None
            self.events.extend(["boss_phase_two", "boss_shows_intent"])

    def _on_death(self) -> None:
        if self.defeated:
            return
        self.defeated = True
        self.phase = BossPhase.DEFEATED
        self.arena_locked = False
        self.events.extend(["boss_defeated", "boss_arena_unlocked"])

    # -- queries -------------------------------------------------------------

    def safe_gap(self) -> int:
        """Which of the three BANK_CLAIM lanes is safe. Deterministic per attempt."""
        return self.pattern_index % 3

    def to_dict(self) -> dict[str, object]:
        return {
            "phase": self.phase.value,
            "health": self.body.vitals.health,
            "arena_locked": self.arena_locked,
            "defeated": self.defeated,
            "active_pattern": self.active_pattern.value if self.active_pattern else None,
        }


def apply_damage(fight: BossFight, amount: int) -> list[str]:
    """Damage the boss through one path so the defeat flag cannot be duplicated."""
    if amount <= 0:
        raise BossError("damage must be positive")
    fight.body.vitals.take_damage(amount)
    return fight.tick(fight.arena_center)
