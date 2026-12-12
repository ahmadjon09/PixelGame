"""PS-04: enemies walk a patrol route instead of standing in place (Phase 7 logic).

The AI already had a PATROL *state*; nothing moved while in it. These tests pin
the behaviour that was missing: a route is walked, reversed at the ends, paused
at each waypoint, and never walked through a wall.
"""

from __future__ import annotations

from tools.aether_sim.combat import Combatant
from tools.aether_sim.enemy import PATROL_PAUSE_TICKS, AiState, Enemy, EnemyProfile
from tools.aether_sim.vitals import Vitals
from tools.aether_sim.vec import Vec2
from tools.aether_sim.world import TILE_MILLI, World

#: A wall two tiles wide, far from the route, plus open floor around it.
MAP = [
    "....................",
    "....................",
    "....................",
    "....................",
    "....................",
]

#: Same map with a tree wall in the middle of the patrol corridor.
WALLED = [
    "....................",
    "....................",
    "........##..........",
    "........##..........",
    "....................",
]


def _off(x_tiles: int, y_tiles: int) -> Vec2:
    """Patrol waypoints are offsets from the spawn point, so tests read in tiles."""
    return Vec2(x_tiles * TILE_MILLI, y_tiles * TILE_MILLI)


def _profile(patrol: tuple[Vec2, ...]) -> EnemyProfile:
    return EnemyProfile(
        id="patroller",
        sight_milli=3 * TILE_MILLI,
        attack_range_milli=1 * TILE_MILLI,
        chase_speed_milli=4_000,
        damage=5,
        telegraph_ticks=6,
        attack_cooldown_ticks=30,
        recover_ticks=10,
        patrol=patrol,
    )


def _enemy(patrol: tuple[Vec2, ...], start: Vec2) -> Enemy:
    profile = _profile(patrol)
    return Enemy(profile=profile, body=Combatant(name="e", vitals=Vitals(), pos=start))


def _far_away() -> Vec2:
    """Player position far outside any sight radius, so the enemy stays passive.

    The map is 20x5 tiles, so the opposite corner is ~17 tiles away - well beyond
    the 3-tile sight used here. Putting the player at (0, 0) instead looked
    harmless but sat inside the radius, which is exactly the kind of fixture bug
    that makes a passing test meaningless.
    """
    return Vec2(19 * TILE_MILLI, 4 * TILE_MILLI)


def test_route_with_one_waypoint_is_rejected() -> None:
    try:
        EnemyProfile(
            id="bad",
            sight_milli=1,
            attack_range_milli=1,
            chase_speed_milli=1,
            damage=1,
            telegraph_ticks=1,
            attack_cooldown_ticks=1,
            recover_ticks=1,
            patrol=(Vec2(0, 0),),
        )
    except Exception as exc:  # AiError
        assert "at least two waypoints" in str(exc)
    else:
        raise AssertionError("a one-point patrol must be rejected")


def test_enemy_starts_patrolling_after_idling() -> None:
    enemy = _enemy((_off(0, 0), _off(4, 0)), _off(2, 2))
    world = World.from_ascii(MAP)
    for _ in range(70):
        enemy.tick(_far_away(), world)
    assert enemy.state is AiState.PATROL


def test_patrolling_enemy_actually_moves() -> None:
    """The regression this task exists for: PATROL used to be motionless."""
    start = _off(2, 2)
    enemy = _enemy((_off(0, 0), _off(4, 0)), start)
    world = World.from_ascii(MAP)

    for _ in range(70):
        enemy.tick(_far_away(), world)
    before = enemy.body.pos
    for _ in range(30):
        enemy.tick(_far_away(), world)

    assert enemy.body.pos != before, "enemy did not move while patrolling"
    assert enemy.body.pos.x > before.x, "enemy moved away from its waypoint"


def test_enemy_reaches_waypoint_and_pauses() -> None:
    start = _off(2, 2)
    goal = _off(6, 2)
    enemy = _enemy((_off(0, 0), _off(4, 0)), start)
    world = World.from_ascii(MAP)

    events: list[str] = []
    for _ in range(200):
        events.extend(enemy.tick(_far_away(), world))
        if "enemy_reached_waypoint" in events:
            break
    assert "enemy_reached_waypoint" in events
    assert enemy.body.pos == goal
    assert enemy.patrol_pause == PATROL_PAUSE_TICKS


def test_route_ping_pongs_at_the_end() -> None:
    """Walking to the last point must reverse the route, not teleport to the start."""
    a = _off(2, 2)
    b = _off(5, 2)
    enemy = _enemy((_off(0, 0), _off(3, 0)), a)
    world = World.from_ascii(MAP)

    reached_b = False
    for _ in range(400):
        events = enemy.tick(_far_away(), world)
        if enemy.body.pos == b:
            reached_b = True
        if reached_b and enemy.body.pos == a:
            break
    assert reached_b, "never reached the second waypoint"
    assert enemy.body.pos == a, "route did not bring the enemy back"
    assert enemy.patrol_direction == 1


def test_deterministic_route_replays_identically() -> None:
    """No randomness anywhere in patrol: two runs must match tick for tick."""
    def run() -> list[tuple[int, int]]:
        start = _off(2, 2)
        enemy = _enemy((_off(0, 0), _off(4, 0), _off(4, 2)), start)
        world = World.from_ascii(MAP)
        trail: list[tuple[int, int]] = []
        for _ in range(150):
            enemy.tick(_far_away(), world)
            trail.append((enemy.body.pos.x, enemy.body.pos.y))
        return trail

    assert run() == run()


def test_patrol_never_walks_into_a_wall() -> None:
    """A blocked route must be skipped, not ground into the collider."""
    start = _off(2, 2)
    # The waypoint sits behind the blocked tiles at x=8..9, i.e. 8 tiles to the right.
    enemy = _enemy((_off(0, 0), _off(8, 0)), start)
    world = World.from_ascii(WALLED)

    for _ in range(300):
        enemy.tick(_far_away(), world)
        assert not world.is_solid_at(enemy.body.pos, enemy.body.radius), (
            f"enemy entered a wall at {enemy.body.pos}"
        )


def test_patrol_yields_to_chase_when_the_player_appears() -> None:
    start = _off(2, 2)
    enemy = _enemy((_off(0, 0), _off(4, 0)), start)
    world = World.from_ascii(MAP)

    for _ in range(70):
        enemy.tick(_far_away(), world)
    assert enemy.state is AiState.PATROL

    near = _off(3, 2)
    events = enemy.tick(near, world)
    assert enemy.state is AiState.CHASE
    assert "enemy_spotted_player" in events


def test_enemy_without_a_route_does_not_walk() -> None:
    enemy = _enemy((), _off(2, 2))
    world = World.from_ascii(MAP)
    positions = set()
    for _ in range(120):
        enemy.tick(_far_away(), world)
        positions.add((enemy.body.pos.x, enemy.body.pos.y))
    assert len(positions) == 1


def test_two_enemies_sharing_a_profile_patrol_different_areas() -> None:
    """Profiles are shared and frozen; absolute waypoints would merge their routes.

    This is the bug the offset design exists to prevent: every slime in the world
    walking to the same corner of the map because they share one profile object.
    """
    profile = _profile((_off(0, 0), _off(2, 0)))
    world = World.from_ascii(MAP)
    near = Enemy(profile=profile, body=Combatant(name="a", vitals=Vitals(), pos=_off(2, 2)))
    far = Enemy(profile=profile, body=Combatant(name="b", vitals=Vitals(), pos=_off(14, 3)))

    for _ in range(200):
        near.tick(_far_away(), world)
        far.tick(_far_away(), world)

    assert near.patrol_route()[0] == _off(2, 2)
    assert far.patrol_route()[0] == _off(14, 3)
    assert near.body.pos.x < _off(6, 0).x
    assert far.body.pos.x > _off(10, 0).x


def test_shipped_profiles_have_routes_and_spawn_walks_them() -> None:
    """The feature must exist in the game, not only in these tests."""
    from tools.aether_sim.enemy import PROFILES, spawn

    for profile_id, profile in PROFILES.items():
        assert profile.patrol, f"{profile_id} has no patrol route"
        assert len(profile.patrol) >= 2, f"{profile_id} route is a single point"

    world = World.from_ascii(MAP)
    enemy = spawn("slime", _off(5, 2), body_id=11)
    start = enemy.body.pos
    for _ in range(200):
        enemy.tick(_far_away(), world)
    assert enemy.state is AiState.PATROL
    assert enemy.body.pos != start, "a spawned slime never left its spawn point"


def test_spawn_rejects_an_unknown_profile() -> None:
    from tools.aether_sim.enemy import spawn

    try:
        spawn("dragon", Vec2(0, 0), body_id=12)
    except Exception as exc:
        assert "unknown enemy profile" in str(exc)
    else:
        raise AssertionError("an unknown profile must not silently spawn a placeholder")


def test_spawn_requires_a_player_distinct_body_id() -> None:
    """Defaulting to 0 silently collided with the player's own id."""
    from tools.aether_sim.enemy import spawn

    try:
        spawn("slime", _off(3, 3), body_id=0)
    except Exception as exc:
        assert "body_id" in str(exc)
    else:
        raise AssertionError("body_id 0 must be refused")
