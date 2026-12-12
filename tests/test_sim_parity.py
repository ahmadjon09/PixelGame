"""P1-09 parity: `scripts/logic/sim.gd` against `tools/aether_sim/sim.py`.

The Python simulation is the executable spec; this suite runs the **text of `sim.gd`** -
translated by `tests/gd_subset.py` and executed - beside the original, tick by tick, and
requires the two to agree on every field, every event and the trace hash.

Three independent checks, because they can fail separately:

1. **Field parity.** After every tick, `snapshot()` must be equal. A missed event, a
   one-tick difference in a cooldown, a rounding difference in a position: each one shows
   up as a named field rather than a hash.
2. **Event parity.** `step()` returns the tick's events. The snapshot carries `events` too,
   but the return value is the contract the presentation layer consumes, so it is compared
   directly as well.
3. **Trace hash.** `trace_hash()` is SHA-256 over `JSON.stringify(snapshot(), "", true)`.
   Godot's `JSON.stringify` with sorted keys and no indent emits exactly the bytes Python's
   `json.dumps(..., sort_keys=True, separators=(",", ":"))` emits (verified on the engine
   before the port was written). A hash that matches after a long script is much stronger
   evidence than a handful of spot checks.

What this proves: the control flow and arithmetic written in the `.gd` file are the same as
`sim.py`. What it does not prove: that Godot loads the file - that is
`tests/test_godot_engine.py`, which runs the real binary. `docs/verification/P1-09.md`
states the split.

**Scope.** This port covers movement, collision, dash, sprint, melee combat, enemies,
death and corpses. Loot, inventory, NPCs, dialogue, quests, triggers and the boss fight are
*not* ported yet, so the fixtures here disable loot (`award_loot=False`) exactly as the
Python tests do when they only care about the fight. A port that silently ignored a
missing loot table would hide the seam; `sim.gd` has no `award_loot` field at all, which
is the honest representation of "not implemented".
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests import gd_subset
from tools.aether_sim.enemy import spawn as py_spawn
from tools.aether_sim.intent import Intent as PyIntent
from tools.aether_sim.sim import WORLD as PY_WORLD
from tools.aether_sim.sim import Sim as PySim
from tools.aether_sim.vec import Vec2 as PyVec

REPO = Path(__file__).resolve().parent.parent
LOGIC = REPO / "scripts" / "logic"

#: Every script `sim.gd` names. `depends` injects each `class_name` as a global, which is
#: what Godot's global class cache does for free.
DEPENDS = [
    str(LOGIC / "vec2i.gd"),
    str(LOGIC / "vitals.gd"),
    str(LOGIC / "world.gd"),
    str(LOGIC / "sight.gd"),
    str(LOGIC / "enemy_profile.gd"),
    str(LOGIC / "enemy.gd"),
    str(LOGIC / "intent.gd"),
    str(LOGIC / "player_actor.gd"),
    str(LOGIC / "animation.gd"),
    str(LOGIC / "combatant.gd"),
    str(LOGIC / "combat.gd"),
]

#: The harness room as `sim.WORLD` builds it. Kept as a literal list because the GDScript
#: side needs `Array[String]` and the Python side takes a list of `str`; comparing the two
#: worlds cell by cell is the first test.
ROWS = [
    "####################",
    "#..................#",
    "#..................#",
    "#....##............#",
    "#....##............#",
    "#..................#",
    "#..................#",
    "#.............##...#",
    "#.............##...#",
    "#..................#",
    "####################",
]


@pytest.fixture(scope="module")
def gd() -> dict[str, object]:
    """The translated `sim.gd` namespace with its siblings available as globals."""
    return gd_subset.load(str(LOGIC / "sim.gd"), depends=DEPENDS)


def _gd_sim(gd: dict[str, object]):
    """A `Sim` on the harness room, mirrored by the Python one, loot disabled."""
    world = gd["World"].from_ascii(gd["_GdArray"](ROWS), "harness_room")
    return gd["Sim"].new(world)


def _pair(gd: dict[str, object]):
    return _gd_sim(gd), PySim(award_loot=False)


def _gd_intent(gd: dict[str, object], move_x: int = 0, move_y: int = 0, actions=()):
    return gd["Intent"].new(move_x, move_y, gd["_GdArray"](list(actions)))


def _py_intent(move_x: int = 0, move_y: int = 0, actions=()) -> PyIntent:
    return PyIntent(move_x=move_x, move_y=move_y, actions=frozenset(actions))


def _step_both(gd: dict[str, object], gd_sim, py_sim, move_x=0, move_y=0, actions=()):
    """Advance both sims one tick and return the two event lists."""
    gd_events = gd_sim.step(_gd_intent(gd, move_x, move_y, actions))
    py_events = py_sim.step(_py_intent(move_x, move_y, actions))
    return gd_events, py_events


# -- the world ---------------------------------------------------------------


def test_the_harness_room_is_the_same_world(gd: dict[str, object]) -> None:
    """Cell by cell, so a typo in the ASCII rows cannot hide behind a matching size."""
    world = gd["World"].from_ascii(gd["_GdArray"](ROWS), "harness_room")
    assert (world.width, world.height) == (PY_WORLD.width, PY_WORLD.height)
    mismatches = [
        (tx, ty)
        for ty in range(PY_WORLD.height)
        for tx in range(PY_WORLD.width)
        if world.is_solid_tile(tx, ty) != PY_WORLD.is_solid_tile(tx, ty)
    ]
    assert mismatches == [], f"solidity differs at {mismatches[:10]}"


def test_a_fresh_sim_agrees_before_anything_happens(gd: dict[str, object]) -> None:
    gd_sim, py_sim = _pair(gd)
    gd_sim.place_player_at_tile(2, 9)
    py_sim.place_player_at_tile(2, 9)
    assert gd_sim.snapshot() == py_sim.snapshot()
    assert str(gd_sim.trace_hash()) == py_sim.trace_hash()


# -- movement, collision, dash, sprint ---------------------------------------


def test_a_long_scripted_run_matches_tick_by_tick(gd: dict[str, object]) -> None:
    """The whole movement vocabulary in one run: walk, collide, dash, sprint, attack.

    Every tick is compared, so a divergence is reported at the tick it starts rather than
    at the end of the run.
    """
    gd_sim, py_sim = _pair(gd)
    gd_sim.place_player_at_tile(2, 9)
    py_sim.place_player_at_tile(2, 9)

    script = (
        [(1, 0, ())] * 40  # walk right
        + [(0, -1, ())] * 30  # walk up into the pillar
        + [(1, 0, ("dash",))] * 8  # dash right
        + [(1, 0, ())] * 12  # dash cooldown
        + [(1, 0, ("sprint",))] * 30  # sprint
        + [(0, 0, ("sprint",))] * 10  # refused: standing still
        + [(0, 1, ("attack",))] * 20  # swing into nothing
        + [(0, 0, ())] * 20
        + [(0, 0, ("interact",))] * 5
    )
    for n, (move_x, move_y, actions) in enumerate(script):
        gd_events, py_events = _step_both(gd, gd_sim, py_sim, move_x, move_y, actions)
        assert list(gd_events) == py_events, f"events differ at tick {n}"
        gd_state, py_state = gd_sim.snapshot(), py_sim.snapshot()
        differing = {k: (gd_state[k], py_state.get(k))
                     for k in gd_state if gd_state[k] != py_state.get(k)}
        assert differing == {}, f"state differs at tick {n}: {differing}"
    assert str(gd_sim.trace_hash()) == py_sim.trace_hash()


@pytest.mark.parametrize("direction", [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, 1)])
def test_diagonal_and_axis_walks_land_on_the_same_millis(
    gd: dict[str, object], direction: tuple[int, int]
) -> None:
    """The rounding rules, on their own.

    `_scale` and `normalised_milli` round half away from zero; truncation would make a
    left/down walk fractionally faster than a right/up one and the drift would only show
    after hundreds of ticks. Thirty ticks per direction is enough for a one-unit-per-tick
    bias to become visible.
    """
    gd_sim, py_sim = _pair(gd)
    gd_sim.place_player_at_tile(9, 5)
    py_sim.place_player_at_tile(9, 5)
    for _ in range(30):
        _step_both(gd, gd_sim, py_sim, direction[0], direction[1])
    assert gd_sim.player.pos.x == py_sim.player.pos.x
    assert gd_sim.player.pos.y == py_sim.player.pos.y


def test_a_wall_stops_the_same_axis_and_reports_it(gd: dict[str, object]) -> None:
    """Walking into the pillar from below: `blocked_y` on both sides, and no slide."""
    gd_sim, py_sim = _pair(gd)
    gd_sim.place_player_at_tile(5, 5)
    py_sim.place_player_at_tile(5, 5)
    gd_events: list[str] = []
    for _ in range(60):
        one, two = _step_both(gd, gd_sim, py_sim, 0, -1)
        gd_events.extend(one)
        assert list(one) == two
    assert "blocked_y" in gd_events
    # Compared field by field: `Vector2i` and `Vec2` are different types with the same
    # two integers, and `==` between them is meaningless in Python.
    assert gd_sim.player.pos.x == py_sim.player.pos.x
    assert gd_sim.player.pos.y == py_sim.player.pos.y


def test_dash_costs_the_same_stamina_and_has_the_same_cooldown(gd: dict[str, object]) -> None:
    gd_sim, py_sim = _pair(gd)
    gd_sim.place_player_at_tile(2, 9)
    py_sim.place_player_at_tile(2, 9)
    for _ in range(8):
        _step_both(gd, gd_sim, py_sim, 1, 0, ("dash",))
    assert gd_sim.vitals.stamina == py_sim.vitals.stamina
    assert gd_sim.player.dash_cooldown == py_sim.player.dash_cooldown
    assert gd_sim.player.pos.x == py_sim.player.pos.x


# -- combat ------------------------------------------------------------------


def _combat_pair(gd: dict[str, object], profile: str, offset: int, body_id: int):
    """A sim with one enemy `offset` milli-units to the right of the player."""
    gd_sim, py_sim = _pair(gd)
    gd_sim.place_player_at_tile(9, 5)
    py_sim.place_player_at_tile(9, 5)
    gd_sim.player.facing = gd["Vector2i"](1, 0)
    py_sim.player.facing = PyVec(1, 0)
    gd_enemy = gd["Enemy"].spawn(
        profile, gd["Vector2i"](gd_sim.player.pos.x + offset, gd_sim.player.pos.y), body_id
    )
    py_enemy = py_spawn(profile, PyVec(py_sim.player.pos.x + offset, py_sim.player.pos.y),
                        body_id)
    gd_sim.enemies = gd["_GdArray"]([gd_enemy])
    py_sim.enemies = [py_enemy]
    return gd_sim, py_sim, gd_enemy, py_enemy


def test_a_swing_hits_the_enemy_on_the_same_tick(gd: dict[str, object]) -> None:
    """The windup/active/recovery timeline, observed through the sim."""
    gd_sim, py_sim, gd_enemy, py_enemy = _combat_pair(gd, "slime", 12_000, 2)
    hit_ticks: list[int] = []
    for n in range(60):
        gd_events, py_events = _step_both(gd, gd_sim, py_sim, 0, 0, ("attack",))
        assert list(gd_events) == py_events, f"events differ at tick {n}"
        assert gd_sim.snapshot() == py_sim.snapshot(), f"state differs at tick {n}"
        if "hit_slime" in gd_events:
            hit_ticks.append(n)
    assert hit_ticks, "the swing never landed"
    assert gd_enemy.vitals.health == py_enemy.body.vitals.health


def test_a_slime_that_dies_leaves_the_same_corpse(gd: dict[str, object]) -> None:
    """Death bookkeeping, the corpse record and the `corpse_` event, all at once.

    The enemy starts on 5 health so one swing kills it. Loot is off in both sims, which is
    what makes this comparable at all: the Python sim refuses to kill an enemy silently
    when it has no item table, and the ported one has no item table to refuse with.
    """
    gd_sim, py_sim, gd_enemy, py_enemy = _combat_pair(gd, "slime", 12_000, 2)
    gd_enemy.vitals.health = 5
    gd_enemy.vitals.max_health = 5
    py_enemy.body.vitals.health = 5
    py_enemy.body.vitals.max_health = 5

    seen: list[str] = []
    for n in range(160):
        gd_events, py_events = _step_both(gd, gd_sim, py_sim, 0, 0, ("attack",))
        assert list(gd_events) == py_events, f"events differ at tick {n}"
        seen.extend(gd_events)
        assert gd_sim.snapshot() == py_sim.snapshot(), f"state differs at tick {n}"

    assert "enemy_died" in seen
    assert "corpse_slime" in seen
    assert len(gd_sim.corpses) == len(py_sim.corpses) == 1
    gd_corpse = gd_sim.corpses[0]
    py_corpse = py_sim.corpses[0]
    assert tuple(gd_corpse) == py_corpse, f"{gd_corpse} != {py_corpse}"
    assert str(gd_sim.trace_hash()) == py_sim.trace_hash()


def test_a_dead_enemy_is_announced_exactly_once(gd: dict[str, object]) -> None:
    """The corpse file's central rule, checked on the port rather than assumed."""
    gd_sim, py_sim, gd_enemy, py_enemy = _combat_pair(gd, "slime", 12_000, 2)
    gd_enemy.vitals.take_damage(10_000)
    py_enemy.body.vitals.take_damage(10_000)
    gd_died = 0
    for _ in range(30):
        gd_events, py_events = _step_both(gd, gd_sim, py_sim)
        assert list(gd_events) == py_events
        gd_died += list(gd_events).count("enemy_died")
    assert gd_died == 1
    assert len(gd_sim.corpses) == 1


def test_a_treant_can_kill_the_player(gd: dict[str, object]) -> None:
    """The other direction of combat: the player's own death path.

    `player_died` fires once as a transition; every later tick says `player_dead` and does
    nothing else. Two vocabularies in one project was a real bug (P4-06), so the port
    repeats the contract and this test pins it.
    """
    gd_sim, py_sim, _, _ = _combat_pair(gd, "treant", 8_000, 3)
    gd_sim.vitals.health = 20
    py_sim.vitals.health = 20
    deaths = 0
    dead_ticks = 0
    for n in range(200):
        gd_events, py_events = _step_both(gd, gd_sim, py_sim)
        assert list(gd_events) == py_events, f"events differ at tick {n}"
        assert gd_sim.snapshot() == py_sim.snapshot(), f"state differs at tick {n}"
        deaths += list(gd_events).count("player_died")
        dead_ticks += list(gd_events).count("player_dead")
    assert not gd_sim.vitals.alive, "the treant never finished the job"
    assert deaths == 1
    assert dead_ticks >= 1
    assert str(gd_sim.trace_hash()) == py_sim.trace_hash()


@pytest.mark.parametrize(
    "label, stamina, actions",
    [
        ("out of stamina", 100, ("dash",)),
        ("sprint with none", 0, ("sprint",)),
        ("dash then sprint", 1000, ("dash", "sprint")),
    ],
)
def test_refusals_are_reported_identically(
    gd: dict[str, object], label: str, stamina: int, actions: tuple[str, ...]
) -> None:
    """Every refusal path, because each one needs a different HUD reaction."""
    gd_sim, py_sim = _pair(gd)
    gd_sim.place_player_at_tile(2, 9)
    py_sim.place_player_at_tile(2, 9)
    gd_sim.vitals.stamina = stamina
    py_sim.vitals.stamina = stamina
    refusals: list[str] = []
    for _ in range(10):
        gd_events, py_events = _step_both(gd, gd_sim, py_sim, 1, 0, actions)
        assert list(gd_events) == py_events, label
        refusals.extend(e for e in gd_events if "refused" in e)
    assert refusals, f"{label}: no refusal was reported at all"


def test_interact_without_an_npc_roster_says_so(gd: dict[str, object]) -> None:
    """A button that does nothing must still report that it was pressed."""
    gd_sim, py_sim = _pair(gd)
    gd_sim.place_player_at_tile(2, 9)
    py_sim.place_player_at_tile(2, 9)
    gd_events, py_events = _step_both(gd, gd_sim, py_sim, 0, 0, ("interact",))
    assert "interacted" in gd_events
    assert list(gd_events) == py_events


# -- determinism -------------------------------------------------------------


def test_the_same_script_twice_gives_the_same_hash(gd: dict[str, object]) -> None:
    """C0: no wall-clock, no RNG, no input device - replaying must be idempotent."""
    hashes: list[str] = []
    for _ in range(2):
        gd_sim, py_sim = _pair(gd)
        gd_sim.place_player_at_tile(2, 9)
        py_sim.place_player_at_tile(2, 9)
        for _ in range(30):
            _step_both(gd, gd_sim, py_sim, 1, 0, ("sprint",))
        for _ in range(30):
            _step_both(gd, gd_sim, py_sim, 0, 1, ("attack",))
        assert str(gd_sim.trace_hash()) == py_sim.trace_hash()
        hashes.append(str(gd_sim.trace_hash()))
    assert hashes[0] == hashes[1]


def test_a_different_script_gives_a_different_hash(gd: dict[str, object]) -> None:
    """The guard on the guard: a hash that never changes would pass every test above."""
    first, _ = _pair(gd)
    second, _ = _pair(gd)
    first.place_player_at_tile(2, 9)
    second.place_player_at_tile(2, 9)
    for _ in range(10):
        first.step(_gd_intent(gd, 1, 0))
    for _ in range(10):
        second.step(_gd_intent(gd, 0, 1))
    assert str(first.trace_hash()) != str(second.trace_hash())


def test_the_snapshot_shape_matches_the_python_one(gd: dict[str, object]) -> None:
    """Key set, not just values: a missing key would make the hash incomparable."""
    gd_sim, py_sim = _pair(gd)
    gd_state, py_state = gd_sim.snapshot(), py_sim.snapshot()
    assert set(gd_state) == set(py_state)
    # The two that core scope cannot fill are constants, and they say so.
    assert gd_state["pickups_on_ground"] == py_state["pickups_on_ground"] == 0
    assert gd_state["boss_defeated"] is py_state["boss_defeated"] is False


def test_the_engine_api_is_a_real_one(gd: dict[str, object]) -> None:
    """`JSON.stringify(..., "", true)` must emit the same bytes as Python's `json.dumps`.

    This is the premise the hash comparison rests on. If the runtime stub and the engine
    ever disagreed, every hash test above would be comparing two different formats and
    would pass or fail for the wrong reason.
    """
    payload = gd["JSON"].stringify({"b": 1, "a": [True, "x"]}, "", True)
    assert str(payload) == '{"a":[true,"x"],"b":1}'


# -- gaps found by mutation testing ------------------------------------------
#
# The first mutation run caught 5 of 12 and left four real holes, each a behaviour the
# port could get wrong while every test still passed. They are pinned here.


def test_a_sprint_that_is_standing_still_is_refused(gd: dict[str, object]) -> None:
    """Mutating the two-axis guard to one axis went unnoticed: no test sprinted in place.

    Standing still with the sprint key held must be refused - there is nothing to sprint
    into - and the refusal must be *reported*, because the HUD flashes the bar on it.
    """
    gd_sim, py_sim = _pair(gd)
    gd_sim.place_player_at_tile(2, 9)
    py_sim.place_player_at_tile(2, 9)
    gd_events, py_events = _step_both(gd, gd_sim, py_sim, 0, 0, ("sprint",))
    assert "sprint_refused_standing_still" in gd_events
    assert list(gd_events) == py_events


def test_sprinting_in_place_never_drains_stamina(gd: dict[str, object]) -> None:
    """The consequence of the guard above, checked as state rather than as an event."""
    gd_sim, py_sim = _pair(gd)
    gd_sim.place_player_at_tile(2, 9)
    py_sim.place_player_at_tile(2, 9)
    before = gd_sim.vitals.stamina
    for _ in range(20):
        _step_both(gd, gd_sim, py_sim, 0, 0, ("sprint",))
    # Nothing drains while standing still; the idle regen keeps it at the maximum.
    assert gd_sim.vitals.stamina >= before
    assert gd_sim.vitals.stamina == py_sim.vitals.stamina


def test_elapsed_seconds_is_whole_ticks_over_sixty(gd: dict[str, object]) -> None:
    """The divisor had no test: `tick / 61` passed every other assertion."""
    gd_sim, _ = _pair(gd)
    gd_sim.place_player_at_tile(2, 9)
    assert gd_sim.elapsed_seconds() == 0
    for _ in range(60):
        gd_sim.step(_gd_intent(gd, 1, 0))
    assert gd_sim.tick == 60
    assert gd_sim.elapsed_seconds() == 1
    for _ in range(60):
        gd_sim.step(_gd_intent(gd, 0, 1))
    assert gd_sim.elapsed_seconds() == 2


def test_a_dash_with_no_stamina_does_not_take_the_stamina(gd: dict[str, object]) -> None:
    """Short-circuiting the refusal to `return` still leaves an event, so the event list
    alone could not see it; the *state* is what must not change."""
    gd_sim, py_sim = _pair(gd)
    gd_sim.place_player_at_tile(2, 9)
    py_sim.place_player_at_tile(2, 9)
    gd_sim.vitals.stamina = 10
    py_sim.vitals.stamina = 10
    gd_events, py_events = _step_both(gd, gd_sim, py_sim, 1, 0, ("dash",))
    assert "dash_refused_stamina" in gd_events
    # The refused dash must not *spend* anything. The tick still regenerates stamina, so
    # the check is that the cost never came off: 10 + regen, identically on both sides.
    assert gd_sim.vitals.stamina == py_sim.vitals.stamina
    assert gd_sim.vitals.stamina == 10 + Vitals_regen_after(1)
    assert not gd_sim.player.is_dashing()
    assert list(gd_events) == py_events


def Vitals_regen_after(ticks: int) -> int:
    """Stamina regained over `ticks` idle ticks, from the Python reference."""
    from tools.aether_sim.vitals import STAMINA_REGEN_PER_TICK

    return STAMINA_REGEN_PER_TICK * ticks


def test_an_unknown_action_is_rejected_by_the_port(gd: dict[str, object]) -> None:
    """`KNOWN_ACTIONS.has(...)` replaced by `false` was invisible: nothing built a bad one.

    Godot has no exceptions, so the refusal is a flag plus a logged error. The flag is
    what a caller checks, and it must be false.
    """
    gd_subset.clear_errors()
    intent = gd["Intent"].new(0, 0, gd["_GdArray"](["teleport"]))
    assert not intent.is_valid()
    assert any("unknown action" in e for e in gd_subset.errors()), gd_subset.errors()
    # And a legal one must stay valid, or the assertion above would pass for the wrong
    # reason.
    gd_subset.clear_errors()
    assert gd["Intent"].new(0, 0, gd["_GdArray"](["dash"])).is_valid()


def test_a_swing_refused_by_iframes_stays_able_to_hit_later(gd: dict[str, object]) -> None:
    """`already_hit` must record only hits that drew blood.

    Recording a refused hit locks the target out for the rest of the swing: a body in its
    i-frame window would absorb the whole active period instead of the one tick it is
    entitled to. The enemy's own `Vitals` grants those i-frames, so this happens in
    ordinary play, not in a contrived state.
    """
    gd_sim, py_sim, gd_enemy, py_enemy = _combat_pair(gd, "slime", 12_000, 2)
    # Put the slime inside its i-frame window before the swing reaches it.
    gd_enemy.vitals.invulnerable_ticks = 3
    py_enemy.body.vitals.invulnerable_ticks = 3

    hits: list[str] = []
    for n in range(40):
        gd_events, py_events = _step_both(gd, gd_sim, py_sim, 0, 0, ("attack",))
        assert list(gd_events) == py_events, f"events differ at tick {n}"
        assert gd_sim.snapshot() == py_sim.snapshot(), f"state differs at tick {n}"
        hits.extend(e for e in gd_events if e.startswith("hit_"))
    assert hits, "the swing never landed after the i-frame window expired"
    assert gd_enemy.vitals.health == py_enemy.body.vitals.health
