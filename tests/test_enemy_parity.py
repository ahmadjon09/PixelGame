"""Phase 8 parity: `scripts/logic/enemy.gd` against `tools/aether_sim/enemy.py`.

The GDScript file is translated to Python by `tests/gd_subset.py` and run; every test here
compares it with the reference implementation, tick by tick where the behaviour is a state
machine. Godot has never executed the `.gd` file (B-01), so this is the only evidence that
the port is faithful — and it is evidence about the *translation*, which is why each case
also asserts the reference's own expectation, so a translator bug cannot pass both sides.

The twelve cases mirror `tests/test_enemy.py`, plus a full-run trace comparison that no
single hand-written test covers.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests import gd_subset
from tools.aether_sim.combat import Combatant
from tools.aether_sim.enemy import PROFILES as PY_PROFILES
from tools.aether_sim.enemy import AiState as PyAiState
from tools.aether_sim.enemy import Enemy as PyEnemy
from tools.aether_sim.vec import MILLI, Vec2
from tools.aether_sim.vitals import Vitals
from tools.aether_sim.world import TILE_MILLI
from tools.aether_sim.world import World as PyWorld

Vector2i = gd_subset.GODOT_RUNTIME["Vector2i"]

REPO = Path(__file__).resolve().parent.parent
LOGIC = REPO / "scripts" / "logic"
DEPENDS = [
    str(LOGIC / "enemy_profile.gd"),
    str(LOGIC / "sight.gd"),
    str(LOGIC / "world.gd"),
    str(LOGIC / "vitals.gd"),
]

#: GDScript enum values are ints with the same ordering as the Python enum.
IDLE, PATROL, CHASE, ATTACK, RECOVER, DEAD = range(6)

#: Python's `AiState` is a *string* enum; GDScript's is an int. This is the only bridge.
PY_STATE_ORDER = [
    PyAiState.IDLE,
    PyAiState.PATROL,
    PyAiState.CHASE,
    PyAiState.ATTACK,
    PyAiState.RECOVER,
    PyAiState.DEAD,
]


@pytest.fixture(scope="module")
def gd() -> dict[str, object]:
    """The translated `enemy.gd` namespace, with its sibling classes re-exported.

    `load(..., depends=...)` injects `World`, `Sight`, `Vitals` and `EnemyProfile` as
    globals so `enemy.gd` can name them; the tests need the same names to build fixtures.
    """
    return gd_subset.load(str(LOGIC / "enemy.gd"), depends=DEPENDS)


def _gd_enemy(gd: dict[str, object], profile_id: str = "wolf", pos=(0, 0)):
    return gd["Enemy"].spawn(profile_id, Vector2i(*pos), 1)


def _py_enemy(profile_id: str = "wolf", pos: Vec2 = Vec2(0, 0)) -> PyEnemy:
    body = Combatant(name=profile_id, vitals=Vitals(), pos=pos, body_id=1)
    return PyEnemy(profile=PY_PROFILES[profile_id], body=body)


def _s(value: str):
    """A GDScript `String` literal, as the translator models it."""
    return gd_subset._GdStringBase(value)


def _rows(*lines: str):
    """`Array[String]` is a translated `_GdArray`; a plain list has no `.is_empty()`."""
    return gd_subset._GdArray(lines)


# -- the reference's own cases, mirrored -------------------------------------


def test_gd_enemy_spots_a_player_inside_sight(gd) -> None:
    enemy = _gd_enemy(gd)
    events = [str(e) for e in enemy.tick(Vector2i(5 * MILLI, 0))]
    assert enemy.state == CHASE
    assert "enemy_spotted_player" in events


def test_gd_enemy_starts_patrolling_when_nothing_happens(gd) -> None:
    enemy = _gd_enemy(gd)
    events: list[str] = []
    for _ in range(70):
        events += [str(e) for e in enemy.tick(Vector2i(100 * TILE_MILLI, 0))]
    assert enemy.state == PATROL, events
    assert "enemy_patrolling" in events


def test_gd_enemy_never_damages_without_a_telegraph(gd) -> None:
    """The single fairness rule: `enemy_attack_lands` cannot arrive first."""
    enemy = _gd_enemy(gd)
    events: list[str] = []
    for _ in range(80):
        events += [str(e) for e in enemy.tick(Vector2i(2 * MILLI, 0))]
    attacks = [i for i, e in enumerate(events) if e == "enemy_attack_lands"]
    windups = [i for i, e in enumerate(events) if e == "enemy_winding_up"]
    assert attacks and windups, events
    for attack_index in attacks:
        assert any(w < attack_index for w in windups), "an attack landed before any warning"


def test_gd_telegraph_duration_matches_the_profile(gd) -> None:
    profile = PY_PROFILES["wolf"]
    enemy = _gd_enemy(gd)
    enemy.tick(Vector2i(2 * MILLI, 0))  # enters CHASE
    enemy.tick(Vector2i(2 * MILLI, 0))  # enters ATTACK, telegraph created
    assert enemy.telegraphing
    assert enemy.telegraph_ticks_left == profile.telegraph_ticks
    for _ in range(profile.telegraph_ticks - 1):
        events = [str(e) for e in enemy.tick(Vector2i(2 * MILLI, 0))]
        assert "enemy_attack_lands" not in events
    assert "enemy_attack_lands" in [str(e) for e in enemy.tick(Vector2i(2 * MILLI, 0))]


def test_gd_enemy_enters_recover_after_attacking(gd) -> None:
    enemy = _gd_enemy(gd)
    while not enemy.telegraphing:
        enemy.tick(Vector2i(2 * MILLI, 0))
    while enemy.state != RECOVER:
        enemy.tick(Vector2i(2 * MILLI, 0))
    assert enemy.cooldown > 0


def test_gd_dead_enemy_reports_death_once_and_stops_thinking(gd) -> None:
    enemy = _gd_enemy(gd)
    enemy.vitals.take_damage(999)
    first = [str(e) for e in enemy.tick(Vector2i(0, 0))]
    second = [str(e) for e in enemy.tick(Vector2i(0, 0))]
    assert "enemy_died" in first
    assert second == []
    assert enemy.state == DEAD


@pytest.mark.parametrize("profile_id", ["slime", "wolf", "treant"])
def test_gd_every_island1_enemy_satisfies_the_fairness_rule(gd, profile_id: str) -> None:
    enemy = _gd_enemy(gd, profile_id)
    events: list[str] = []
    for _ in range(200):
        events += [str(e) for e in enemy.tick(Vector2i(1 * MILLI, 0))]
    if "enemy_attack_lands" in events:
        first_attack = events.index("enemy_attack_lands")
        assert "enemy_winding_up" in events[:first_attack]


def test_gd_chase_is_deterministic(gd) -> None:
    """Same setup, same movement — an AI that cannot be replayed cannot be tested."""

    def run() -> list[tuple[int, int]]:
        enemy = _gd_enemy(gd)
        positions = [(enemy.body_pos.x, enemy.body_pos.y)]
        for _ in range(30):
            enemy.tick(Vector2i(20 * MILLI, 7 * MILLI))
            positions.append((enemy.body_pos.x, enemy.body_pos.y))
        return positions

    assert run() == run()


def test_gd_wall_breaks_aggro_when_a_world_is_supplied(gd) -> None:
    """An enemy must not chase through solid geometry (docs: sight + line of sight)."""
    world = gd["World"].from_ascii(_rows(".......", "...#...", "......."), "wall_test")
    enemy = _gd_enemy(gd, "wolf", (TILE_MILLI // 2, TILE_MILLI + TILE_MILLI // 2))
    player = Vector2i(5 * TILE_MILLI + TILE_MILLI // 2, TILE_MILLI + TILE_MILLI // 2)

    delta = (player.x - enemy.body_pos.x, player.y - enemy.body_pos.y)
    assert delta[0] ** 2 + delta[1] ** 2 < enemy.enemy_profile.sight_milli**2, (
        "test setup error: the player must be inside the sight radius"
    )
    enemy.tick(player, world)
    assert enemy.state != CHASE, "a wall must block aggro"

    open_world = gd["World"].from_ascii(_rows(".......", ".......", "......."), "open_test")
    fresh = _gd_enemy(gd, "wolf", (TILE_MILLI // 2, TILE_MILLI + TILE_MILLI // 2))
    fresh.tick(player, open_world)
    assert fresh.state == CHASE


def test_gd_enemy_loses_the_player_when_a_wall_appears(gd) -> None:
    """A chasing enemy that loses sight must give up, not keep hunting blind."""
    open_world = gd["World"].from_ascii(_rows(".......", ".......", "......."), "open")
    enemy = _gd_enemy(gd, "wolf", (TILE_MILLI // 2, TILE_MILLI + TILE_MILLI // 2))
    player = Vector2i(8 * TILE_MILLI + TILE_MILLI // 2, TILE_MILLI + TILE_MILLI // 2)
    enemy.tick(player, open_world)
    assert enemy.state == CHASE

    walled = gd["World"].from_ascii(_rows(".........", "....#....", "........."), "walled")
    events: list[str] = []
    for _ in range(3):
        events += [str(e) for e in enemy.tick(player, walled)]
    assert "enemy_lost_player" in events
    assert enemy.state == IDLE


# -- the tick-by-tick comparison the reference's own tests do not make ------


@pytest.mark.parametrize("profile_id", ["slime", "wolf", "treant"])
@pytest.mark.parametrize(
    "player_offset", [(2 * MILLI, 0), (20 * MILLI, 7 * MILLI), (100 * TILE_MILLI, 0)]
)
def test_gd_matches_the_reference_tick_by_tick(gd, profile_id: str, player_offset) -> None:
    """120 ticks of identical input must produce identical events, states and positions."""
    py = _py_enemy(profile_id)
    gd_enemy = _gd_enemy(gd, profile_id)
    px, py_y = player_offset

    for tick in range(120):
        py_events = [str(e) for e in py.tick(Vec2(px, py_y))]
        gd_events = [str(e) for e in gd_enemy.tick(Vector2i(px, py_y))]
        where = f"{profile_id} tick {tick} player={player_offset}"
        assert gd_events == py_events, where
        assert gd_enemy.state == PY_STATE_ORDER.index(py.state), where
        assert (gd_enemy.body_pos.x, gd_enemy.body_pos.y) == (py.body.pos.x, py.body.pos.y), where
        assert gd_enemy.vitals.health == py.body.vitals.health, where


def test_gd_spawn_rejects_a_non_player_distinct_body_id(gd) -> None:
    gd_subset.clear_errors()
    gd["Enemy"].spawn("slime", Vector2i(0, 0), 0)
    assert any("body_id" in message for message in gd_subset.errors())


def test_gd_unknown_profile_is_reported_not_silently_defaulted(gd) -> None:
    gd_subset.clear_errors()
    profile = gd["Enemy"].profile_for(_s("dragon"))
    assert any("unknown enemy profile" in message for message in gd_subset.errors())
    assert str(profile.id) == "invalid"


def test_gd_profiles_match_the_reference_numbers(gd) -> None:
    for profile_id, py_profile in PY_PROFILES.items():
        profile = gd["Enemy"].profile_for(_s(profile_id))
        assert str(profile.id) == py_profile.id
        assert profile.sight_milli == py_profile.sight_milli
        assert profile.attack_range_milli == py_profile.attack_range_milli
        assert profile.chase_speed_milli == py_profile.chase_speed_milli
        assert profile.damage == py_profile.damage
        assert profile.telegraph_ticks == py_profile.telegraph_ticks
        assert profile.attack_cooldown_ticks == py_profile.attack_cooldown_ticks
        assert profile.recover_ticks == py_profile.recover_ticks
        assert [(v.x, v.y) for v in profile.patrol] == [
            (v.x, v.y) for v in py_profile.patrol
        ]


def test_gd_profile_validation_rejects_unfair_and_zero_telegraph_profiles(gd) -> None:
    Profile = gd["EnemyProfile"]
    gd_subset.clear_errors()
    Profile.new(_s("bad"), 100, 200, 10, 1, 5, 5, 5, gd_subset._GdArray())
    assert any("cannot exceed sight" in m for m in gd_subset.errors())

    gd_subset.clear_errors()
    Profile.new(_s("bad"), 200, 100, 10, 1, 0, 5, 5, gd_subset._GdArray())
    assert any("telegraph" in m for m in gd_subset.errors())


def test_gd_to_dict_reports_the_same_state_as_the_reference(gd) -> None:
    py = _py_enemy("wolf")
    gd_enemy = _gd_enemy(gd, "wolf")
    for _ in range(80):
        py.tick(Vec2(2 * MILLI, 0))
        gd_enemy.tick(Vector2i(2 * MILLI, 0))
    snapshot = gd_enemy.to_dict()
    assert set(snapshot) == {"profile", "state", "cooldown", "telegraphing"}
    assert str(snapshot["state"]) == py.state.value
    assert str(snapshot["profile"]) == py.profile.id
    assert snapshot["cooldown"] == py.cooldown
    assert bool(snapshot["telegraphing"]) is (py.telegraph is not None)


# -- three rules the tick-by-tick run alone does not pin down ---------------


def test_gd_aggro_is_exactly_the_sight_radius(gd) -> None:
    """One milli past the radius must not aggro: the boundary is the profile's number.

    The full-run comparison never walks this edge, and a 2x-radius mutant survives it, so
    the boundary is asserted directly on both sides of the line.
    """
    sight = PY_PROFILES["wolf"].sight_milli
    for offset, expected in [
        (sight - 1, CHASE),
        (sight, CHASE),
        (sight + 1, IDLE),
        (sight * 2 + 1, IDLE),
    ]:
        py = _py_enemy("wolf")
        gd_enemy = _gd_enemy(gd, "wolf")
        py.tick(Vec2(offset, 0))
        gd_enemy.tick(Vector2i(offset, 0))
        assert py.state == PY_STATE_ORDER[expected], f"reference disagrees at {offset}"
        assert gd_enemy.state == expected, f"offset {offset} (sight {sight})"


def test_gd_patrol_reverses_at_the_end_of_the_route(gd) -> None:
    """Ping-pong is the route's shape: walk to the last waypoint, then walk back."""
    enemy = _gd_enemy(gd, "slime")  # (0,0) (32k,0) (32k,32k) (0,32k)
    for _ in range(70):
        enemy.tick(Vector2i(100 * TILE_MILLI, 0))  # far away: nothing to chase
    assert enemy.state == PATROL

    seen: list[tuple[int, int]] = []
    for _ in range(2000):
        enemy.tick(Vector2i(100 * TILE_MILLI, 0))
        position = (enemy.body_pos.x, enemy.body_pos.y)
        if not seen or seen[-1] != position:
            seen.append(position)

    xs = [p[0] for p in seen]
    assert max(xs) >= 2 * TILE_MILLI, "never reached the far end"
    # After the far end the route must come *back*: some position after the maximum has a
    # smaller x. A route that never reverses keeps growing and never comes home.
    peak = xs.index(max(xs))
    assert any(x < max(xs) for x in xs[peak:]), "the patrol never walked back"

    py = _py_enemy("slime")
    for _ in range(70):
        py.tick(Vec2(100 * TILE_MILLI, 0))
    gd_enemy = _gd_enemy(gd, "slime")
    for _ in range(70):
        gd_enemy.tick(Vector2i(100 * TILE_MILLI, 0))
    for _ in range(2000):
        py.tick(Vec2(100 * TILE_MILLI, 0))
        gd_enemy.tick(Vector2i(100 * TILE_MILLI, 0))
    assert (gd_enemy.body_pos.x, gd_enemy.body_pos.y) == (py.body.pos.x, py.body.pos.y)


def test_gd_a_blocked_patrol_skips_the_waypoint(gd) -> None:
    """A wall on the route must be stepped around, not ground against forever.

    The slime spawns at (0,0) and its first waypoint is (2T, 0). A solid tile at (1,0)
    sits directly on that leg, so the walk to waypoint 1 is refused. The rule under test
    is what happens *next*: skip to another waypoint. A port that keeps the index still
    reports "blocked" on every single tick from then on and never moves again.
    """
    world = gd["World"].from_ascii(_rows("............."), "corridor")
    world.add_solid(1, 0)
    enemy = _gd_enemy(gd, "slime")
    for _ in range(70):
        enemy.tick(Vector2i(100 * TILE_MILLI, 0), world)
    assert enemy.state == PATROL

    events: list[str] = []
    positions: list[tuple[int, int]] = []
    for _ in range(60):
        events += [str(e) for e in enemy.tick(Vector2i(100 * TILE_MILLI, 0), world)]
        positions.append((enemy.body_pos.x, enemy.body_pos.y))

    blocked = events.count("enemy_patrol_blocked")
    assert blocked >= 1, "test setup error: the wall never blocked the walk"
    assert blocked < 60, "blocked on every tick: the waypoint was never skipped"
    assert len(set(positions)) > 1, "the enemy never moved after being blocked"

    # And the reference, given the same geometry, ends up in the same place. Its `World`
    # is immutable, so the wall comes from the ASCII map instead of a mutator.
    py_world = PyWorld.from_ascii([".#..........."], name="corridor")
    py = _py_enemy("slime")
    for _ in range(70):
        py.tick(Vec2(100 * TILE_MILLI, 0), py_world)
    for _ in range(60):
        py.tick(Vec2(100 * TILE_MILLI, 0), py_world)
    assert (enemy.body_pos.x, enemy.body_pos.y) == (py.body.pos.x, py.body.pos.y)


# -- things a translated file must not contain ------------------------------


def test_gd_enemy_has_no_untranslated_construct() -> None:
    """`match`, ternaries on statements and `@` annotations are outside the subset."""
    source = (LOGIC / "enemy.gd").read_text(encoding="utf-8")
    code = "\n".join(
        line for line in source.splitlines() if not line.lstrip().startswith("#")
    )
    assert not re.search(r"^\s*match\s", code, re.MULTILINE), "match is outside the subset"
    assert not re.search(r"^\s*@", code, re.MULTILINE), "annotations are outside the subset"


def test_gd_enemy_states_stay_in_sync_with_the_reference_enum(gd) -> None:
    assert [name for name in gd["Enemy"].STATE_NAMES.values()] == [
        state.name.lower() for state in PyAiState
    ]
