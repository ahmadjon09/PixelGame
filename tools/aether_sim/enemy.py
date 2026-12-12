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
from .vitals import Vitals
from .vec import MILLI, Vec2
from .world import TILE_MILLI, World


#: How many ticks a patrolling enemy stands at each waypoint before moving on.
PATROL_PAUSE_TICKS: int = 30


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
    #: Optional patrol route as **offsets from the spawn point**, in milli-units.
    #: Offsets rather than absolute positions because a profile is shared by every
    #: enemy of that type: absolute waypoints would march every slime in the world
    #: to the same corner of the map. Walked in order and reversed at the ends.
    #: Empty means "stand still and look around".
    patrol: tuple[Vec2, ...] = ()

    def __post_init__(self) -> None:
        if self.patrol and len(self.patrol) < 2:
            raise AiError(f"{self.id}: a patrol needs at least two waypoints")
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
        #: The player's melee reach. An enemy that outranges it can never be traded
        #: with, which is not a difficulty setting - it is an unwinnable fight.
        player_reach = 20 * MILLI
        if self.attack_range_milli > player_reach + TILE_MILLI // 2:
            raise AiError(
                f"{self.id}: attack range {self.attack_range_milli} is beyond the "
                f"player's reach ({player_reach}); the enemy would hit without "
                "ever being hittable"
            )


#: The three Island 1 enemies. Ranges are in **tiles** converted with TILE_MILLI
#: so they are meaningful against the 16x16 grid. Numbers are placeholders, not tuned.
#: Speeds are *milli per tick* (already divided by 60), so a wolf covers ~4 px/tick.
PROFILES: dict[str, EnemyProfile] = {
    "slime": EnemyProfile(
        id="slime",
        sight_milli=6 * TILE_MILLI,
        # Ranges must stay inside the player's own reach (20 px). At 2 tiles a slime
        # could hit a player who could not hit back, and never had to walk closer:
        # the fight was unwinnable in melee.
        attack_range_milli=1 * TILE_MILLI,
        chase_speed_milli=1 * MILLI,      # ~1 px per tick
        damage=4, telegraph_ticks=10,
        attack_cooldown_ticks=40, recover_ticks=15,
        # A slime oozes in a small circle around its patch of ground.
        patrol=(Vec2(0, 0), Vec2(2 * TILE_MILLI, 0), Vec2(2 * TILE_MILLI, 2 * TILE_MILLI),
                Vec2(0, 2 * TILE_MILLI)),
    ),
    "wolf": EnemyProfile(
        id="wolf",
        sight_milli=10 * TILE_MILLI,
        attack_range_milli=1 * TILE_MILLI,
        # A wolf is faster than a walk but slower than a sprint, so it *can* be left
        # behind by a player who spends stamina. At `3 * MILLI` (180 px/s) it outran
        # the player's 100 px/s walk outright: a wolf that appears anywhere on a long
        # route was an unavoidable death, and the Act I walk from the beacon to the
        # arena became impossible. Balance is not only about damage.
        chase_speed_milli=2 * 1000 // 3,  # ~67 px/s: faster than nothing, slower than a walk
        damage=7, telegraph_ticks=6,
        attack_cooldown_ticks=30, recover_ticks=10,
        # A wolf runs a wider loop, which is what makes it feel like a hunter.
        patrol=(Vec2(0, 0), Vec2(6 * TILE_MILLI, 0), Vec2(6 * TILE_MILLI, 3 * TILE_MILLI)),
    ),
    "treant": EnemyProfile(
        id="treant",
        sight_milli=5 * TILE_MILLI,
        # A treant is big and slow, but its reach still has to be tradeable.
        attack_range_milli=1 * TILE_MILLI + TILE_MILLI // 2,
        chase_speed_milli=1 * MILLI,
        damage=14, telegraph_ticks=20,
        attack_cooldown_ticks=60, recover_ticks=30,
        # A treant barely moves, so its route is short and slow.
        patrol=(Vec2(0, 0), Vec2(3 * TILE_MILLI, 0)),
    ),
}


def spawn(profile_id: str, pos: Vec2, body_id: int) -> Enemy:
    """Create an enemy of ``profile_id`` at ``pos`` with its patrol anchored there.

    ``body_id`` is required: defaulting it to 0 made every spawned enemy share the
    player's id, and "one hit per swing" bookkeeping then ignores the real target.
    """
    if body_id <= 0:
        raise AiError("enemy body_id must be a positive, player-distinct id")
    try:
        profile = PROFILES[profile_id]
    except KeyError:
        raise AiError(f"unknown enemy profile {profile_id!r}") from None
    return Enemy(
        profile=profile,
        body=Combatant(name=profile_id, vitals=Vitals(), pos=pos, body_id=body_id),
        spawn_pos=pos,
    )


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
    #: Index of the waypoint the enemy is walking toward.
    patrol_index: int = 0
    #: +1 walks the route forward, -1 walks it back (ping-pong).
    patrol_direction: int = 1
    #: Ticks spent waiting at a waypoint before moving on.
    patrol_pause: int = 0
    #: Where this body started, so patrol offsets can be resolved per instance.
    spawn_pos: Vec2 | None = None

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

        if self.spawn_pos is None:
            self.spawn_pos = self.body.pos

        # The enemy body owns the same Vitals as the player, so it also has i-frames
        # after being hit. Nobody ticked them, which meant one hit granted permanent
        # immunity: an enemy could be struck once and then never damaged again for the
        # rest of the game. Ticking the body here is what makes a second hit possible.
        self.body.vitals.tick()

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
                self._begin_patrol()
                events.append("enemy_patrolling")
            elif self.state is AiState.PATROL:
                # Walk the route only when the player has not been spotted.
                events.extend(self._walk_patrol(world))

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

    def patrol_route(self) -> tuple[Vec2, ...]:
        """The profile's offsets resolved against this body's spawn point."""
        origin = self.spawn_pos if self.spawn_pos is not None else self.body.pos
        return tuple(origin + offset for offset in self.profile.patrol)

    def _begin_patrol(self) -> None:
        """Start walking from the *next* waypoint, not the one under our feet.

        An enemy usually spawns on its first waypoint. Without this it would
        announce "reached waypoint" on the tick it starts patrolling and then
        stand still for a pause it never earned.
        """
        route = self.patrol_route()
        if len(route) < 2:
            return
        nearest = min(
            range(len(route)),
            key=lambda i: (route[i] - self.body.pos).length_sq(),
        )
        self.patrol_index = (nearest + 1) % len(route)
        if nearest == len(route) - 1:
            self.patrol_direction = -1

    def _walk_patrol(self, world: World | None) -> list[str]:
        """Move one step along the route. Never steps into a solid tile."""
        route = self.patrol_route()
        if len(route) < 2:
            return []

        if self.patrol_pause > 0:
            self.patrol_pause -= 1
            return []

        target = route[self.patrol_index % len(route)]
        offset = target - self.body.pos
        step = self.profile.chase_speed_milli or 1

        if offset.length_sq() <= step * step:
            # Close enough: snap to the waypoint, then pause and pick the next.
            self.body.pos = target
            self.patrol_pause = PATROL_PAUSE_TICKS
            last = len(route) - 1
            if self.patrol_index >= last:
                self.patrol_direction = -1
            elif self.patrol_index <= 0:
                self.patrol_direction = 1
            self.patrol_index += self.patrol_direction
            return ["enemy_reached_waypoint"]

        move = Vec2(_clamp(offset.x, step), _clamp(offset.y, step))
        candidate = self.body.pos + move
        if world is not None:
            radius = self.body.radius
            if world.is_solid_at(candidate, radius):
                # Blocked: skip to the next waypoint instead of grinding a wall.
                self.patrol_index = (self.patrol_index + 1) % len(route)
                return ["enemy_patrol_blocked"]
        self.body.pos = candidate
        return []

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
