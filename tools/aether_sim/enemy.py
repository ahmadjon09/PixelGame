"""Enemy AI as a deterministic state machine (Phase 7 logic).

Docs require enemies that telegraph, chase, attack and recover - and never
attack without warning. This module is the brain; the body is a Combatant.

All decisions are integer tick counters. Given the same start state and the same
player positions, the enemy does exactly the same thing - which is the only way
an AI can be regression-tested.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from .combat import Combatant, Telegraph
from .sight import has_line_of_sight
from .vec import MILLI, Vec2
from .world import TILE_MILLI, World


class AiError(ValueError):
    """Raised on an invalid AI configuration."""


class AiState(Enum):
    """The five states the docs call for, plus DEAD as a terminal state."""

    IDLE = "idle"
    PATROL = "patrol"
    CHASE = "chase"
    ATTACK = "attack"
    RECOVER = "recover"
    DEAD = "dead"


@dataclass(frozen=True, slots=True)
class EnemyProfile:
    """Tunable numbers for one enemy type. Separate from behaviour on purpose."""

    id: str
    sight_milli: int
    attack_range_milli: int
    chase_speed_milli: int
    damage: int
    telegraph_ticks: int
    attack_cooldown_ticks: int
    recover_ticks: int

    def __post_init__(self) -> None:
        if not self.id:
            raise AiError("profile needs an id")
        if self.sight_milli <= 0 or self.attack_range_milli <= 0:
            raise AiError(f"{self.id}: ranges must be positive")
        if self.attack_range_milli > self.sight_milli:
            raise AiError(f"{self.id}: attack range cannot exceed sight range")
        if self.telegraph_ticks < 1:
            raise AiError(f"{self.id}: telegraph must last at least one tick")
        if self.damage <= 0:
            raise AiError(f"{self.id}: damage must be positive")


#: The three Island 1 enemies. Ranges are in **tiles** converted with TILE_MILLI
#: so they are meaningful against the 16x16 grid. Numbers are placeholders, not tuned.
#: Speeds are *milli per tick* (already divided by 60), so a wolf covers ~4 px/tick.
PROFILES: dict[str, EnemyProfile] = {
    "slime": EnemyProfile(
        id="slime",
        sight_milli=6 * TILE_MILLI,
        attack_range_milli=2 * TILE_MILLI,
        chase_speed_milli=1 * MILLI,      # ~1 px per tick
        damage=4, telegraph_ticks=10,
        attack_cooldown_ticks=40, recover_ticks=15,
    ),
    "wolf": EnemyProfile(
        id="wolf",
        sight_milli=10 * TILE_MILLI,
        attack_range_milli=3 * TILE_MILLI,
        chase_speed_milli=3 * MILLI,      # ~3 px per tick, noticeably faster
        damage=7, telegraph_ticks=6,
        attack_cooldown_ticks=30, recover_ticks=10,
    ),
    "treant": EnemyProfile(
        id="treant",
        sight_milli=5 * TILE_MILLI,
        attack_range_milli=4 * TILE_MILLI,
        chase_speed_milli=1 * MILLI,
        damage=14, telegraph_ticks=20,
        attack_cooldown_ticks=60, recover_ticks=30,
    ),
}


@dataclass(slots=True)
class Enemy:
    """One enemy body plus its brain state."""

    profile: EnemyProfile
    body: Combatant
    state: AiState = AiState.IDLE
    state_ticks: int = 0
    cooldown: int = 0
    telegraph: Telegraph | None = None
    #: Last position where the player was seen; used to keep chasing briefly.
    last_known: Vec2 = field(default_factory=lambda: Vec2(0, 0))

    def tick(self, player_pos: Vec2, world: World | None = None) -> list[str]:
        """Advance one tick. Returns events the presentation layer must show.

        Args:
            player_pos: where the player is now.
            world: when given, aggro also requires a clear line of sight, so an
                enemy cannot chase through a wall. Omitting it keeps the older
                radius-only behaviour for tests that do not model geometry.
        """
        events: list[str] = []
        if not self.body.vitals.alive:
            if self.state is not AiState.DEAD:
                self.state = AiState.DEAD
                events.append("enemy_died")
            return events

        self.state_ticks += 1
        if self.cooldown > 0:
            self.cooldown -= 1

        distance = player_pos - self.body.pos
        distance_sq = distance.length_sq()

        can_see = distance_sq <= self.profile.sight_milli ** 2
        if can_see and world is not None:
            can_see = has_line_of_sight(world, self.body.pos, player_pos)

        if self.state in (AiState.IDLE, AiState.PATROL):
            if can_see:
                self._enter(AiState.CHASE)
                self.last_known = player_pos
                events.append("enemy_spotted_player")
            elif self.state is AiState.IDLE and self.state_ticks > 60:
                self._enter(AiState.PATROL)
                events.append("enemy_patrolling")

        elif self.state is AiState.CHASE:
            self.last_known = player_pos
            if distance_sq <= self.profile.attack_range_milli ** 2:
                self._enter(AiState.ATTACK)
                # A telegraph is created *now*; damage only after it completes.
                self.telegraph = Telegraph(
                    ticks_until_active=self.profile.telegraph_ticks,
                    damage=self.profile.damage,
                )
                events.append("enemy_winding_up")
            else:
                step = self.profile.chase_speed_milli
                if step <= 0:
                    step = 1
                move = Vec2(
                    _clamp(distance.x, step),
                    _clamp(distance.y, step),
                )
                self.body.pos = self.body.pos + move
                lost = distance_sq > (self.profile.sight_milli * 2) ** 2
                if not lost and world is not None:
                    lost = not has_line_of_sight(world, self.body.pos, player_pos)
                if lost:
                    self._enter(AiState.IDLE)
                    events.append("enemy_lost_player")

        elif self.state is AiState.ATTACK:
            if self.telegraph is None:
                raise AiError("attack state without a telegraph")
            if self.telegraph.tick():
                events.append("enemy_attack_lands")
                self.telegraph = None
                self._enter(AiState.RECOVER)
                self.cooldown = self.profile.attack_cooldown_ticks

        elif self.state is AiState.RECOVER:
            if self.state_ticks >= self.profile.recover_ticks:
                self._enter(AiState.CHASE if distance_sq <= self.profile.sight_milli ** 2 else AiState.IDLE)

        return events

    def _enter(self, state: AiState) -> None:
        self.state = state
        self.state_ticks = 0

    def to_dict(self) -> dict[str, object]:
        return {
            "profile": self.profile.id,
            "state": self.state.value,
            "cooldown": self.cooldown,
            "telegraphing": self.telegraph is not None,
        }


def _clamp(value: int, limit: int) -> int:
    if value > limit:
        return limit
    if value < -limit:
        return -limit
    return value
