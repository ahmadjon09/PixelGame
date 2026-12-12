"""P1-04: the GDScript `MeleeAttack` port agrees with `tools/aether_sim/combat.py`.

Combat is the first port where the *geometry* is the logic. A swing hits or misses based
on an integer square root, a fixed cosine table and two squared comparisons; get any of
those subtly wrong and the game plays differently on the engine than in the harness,
which is exactly the drift the parity suite exists to catch.

The port is checked the only way it can be checked here: `tests/gd_subset.py` translates
the **text of `scripts/logic/combat.gd`** into Python and runs it beside the original.

Covered: the windup→active→recovery timeline, reach, the arc test at every angle the
table defines, the "one hit per body per swing" rule, and the affordability rule.
Not covered: `resolve_melee` and `Combatant` themselves, which live in `sim.py`.
"""

from __future__ import annotations

import random

import pytest

from tests import gd_subset
from tools.aether_sim import combat as pycombat
from tools.aether_sim.vec import MILLI, Vec2

GD = "scripts/logic/combat.gd"


@pytest.fixture(scope="module")
def GdCombat():
    return gd_subset.load(GD)["MeleeAttack"]


def _v(x: int, y: int):
    """A Godot `Vector2i` as the port sees it."""
    return gd_subset.GODOT_RUNTIME["Vector2i"](x, y)


# -- constants ---------------------------------------------------------------


@pytest.mark.parametrize(
    "name",
    [
        "MELEE_WINDUP_TICKS",
        "MELEE_ACTIVE_TICKS",
        "MELEE_RECOVERY_TICKS",
        "MELEE_RANGE_MILLI",
        "MELEE_ARC_DEGREES",
        "MELEE_DAMAGE",
    ],
)
def test_every_combat_constant_matches(GdCombat, name: str) -> None:
    assert getattr(GdCombat, name) == getattr(pycombat, name), (
        f"{name} drifted between combat.py and combat.gd"
    )


def test_the_constant_set_is_complete() -> None:
    py_consts = {
        n for n in dir(pycombat) if n.startswith("MELEE_") and isinstance(getattr(pycombat, n), int)
    }
    gd_source = open(GD, encoding="utf-8").read()  # noqa: SIM115
    missing = {n for n in py_consts if f"const {n}" not in gd_source}
    assert not missing, f"constants in combat.py absent from the port: {sorted(missing)}"


# -- the timeline ------------------------------------------------------------


def test_the_timeline_matches_tick_for_tick(GdCombat) -> None:
    """Windup -> active -> recovery, compared at every tick of two full swings."""
    py = pycombat.MeleeAttack(facing=Vec2(MILLI, 0))
    gd = GdCombat(_v(MILLI, 0))

    for tick in range(40):
        assert gd.is_active() == py.is_active, f"is_active diverged at tick {tick}"
        assert gd.ticks_in_phase == py.ticks_in_phase, f"ticks diverged at tick {tick}"
        # Python stores the enum's *value* ("windup"); the port stores an ordinal, because
        # GDScript enums are integers. Compare the names, which is what the code means.
        assert gd.PHASE_NAMES[gd.phase] == py.phase.name.lower(), (
            f"phase diverged at tick {tick}"
        )
        assert gd.is_finished() == py.is_finished, f"is_finished diverged at tick {tick}"
        py.tick()
        gd.tick()

    assert gd.is_finished(), "a swing that ran for 40 ticks should be finished"


def test_windup_length_matches(GdCombat) -> None:
    py, gd = pycombat.MeleeAttack(facing=Vec2(MILLI, 0)), GdCombat(_v(MILLI, 0))
    assert not gd.is_active(), "a fresh swing must not be active"
    for _ in range(pycombat.MELEE_WINDUP_TICKS):
        py.tick()
        gd.tick()
    assert gd.is_active() == py.is_active is True


# -- geometry ----------------------------------------------------------------


@pytest.mark.parametrize("arc", [0, 10, 30, 45, 60, 90, 100, 120, 180])
def test_cos_table_matches_at_every_step(GdCombat, arc: int) -> None:
    for degrees in range(0, 181, 5):
        expected = pycombat._cos_thousandths(degrees)[0]
        assert GdCombat.cos_thousandths(degrees) == expected, (
            f"cos diverged at {degrees} degrees"
        )


def test_cos_table_clamps_above_ninety(GdCombat) -> None:
    """The Python table clamps at 90; half-arcs above 90 must land on the same value."""
    for degrees in (91, 120, 150, 180):
        assert GdCombat.cos_thousandths(degrees) == pycombat._cos_thousandths(degrees)[0] == 0


def test_cos_is_rounded_to_the_nearest_tabled_step(GdCombat) -> None:
    """The table is 5 degrees apart; GDScript picks the nearest key, not the lower one."""
    for degrees in range(0, 91):
        expected = pycombat._cos_thousandths(degrees)[0]
        assert GdCombat.cos_thousandths(degrees) == expected, f"nearest-key diverged at {degrees}"


def test_isqrt_matches(GdCombat) -> None:
    rng = random.Random(11)
    for value in [0, 1, 2, 3, 4, 8, 9, 15, 16, 10**6, 10**9] + [
        rng.randint(0, 10**8) for _ in range(200)
    ]:
        assert GdCombat.isqrt_i(value) == pycombat._safe_isqrt(value), (
            f"isqrt diverged at {value}"
        )


def test_hits_and_misses_agree_over_a_grid(GdCombat) -> None:
    """The whole geometry, over a grid of positions and facings.

    This is the test that would catch a wrong comparison in the arc test: the grid
    includes targets just inside and just outside both reach and the arc.
    """
    rng = random.Random(4242)
    checked = 0

    for _ in range(600):
        facing_x, facing_y = rng.choice([(1, 0), (0, 1), (-1, 0), (0, -1), (1, 1), (-1, 1)])
        py = pycombat.MeleeAttack(facing=Vec2(facing_x * MILLI, facing_y * MILLI))
        gd = GdCombat(_v(facing_x * MILLI, facing_y * MILLI))
        for _ in range(pycombat.MELEE_WINDUP_TICKS):
            py.tick()
            gd.tick()

        for _ in range(20):
            target = Vec2(rng.randint(-40, 40) * MILLI, rng.randint(-40, 40) * MILLI)
            radius = rng.choice([0, 5000, 8000])
            expected = py.can_hit(Vec2(0, 0), target, radius)
            actual = gd.can_hit(_v(0, 0), _v(target.x, target.y), radius)
            assert actual == expected, (
                f"can_hit diverged: facing={(facing_x, facing_y)} target={target} "
                f"radius={radius} -> gd={actual} py={expected}"
            )
            checked += 1

    assert checked == 12000


def test_a_target_inside_the_arc_edge_is_a_hit_and_one_past_it_is_not(GdCombat) -> None:
    """The boundary, measured on both implementations rather than assumed."""
    py = pycombat.MeleeAttack(facing=Vec2(MILLI, 0))
    gd = GdCombat(_v(MILLI, 0))
    for _ in range(pycombat.MELEE_WINDUP_TICKS):
        py.tick()
        gd.tick()

    # Half-arc is 50 degrees. At 30 degrees out and 10 px away it must hit; at 70 it must
    # not. Both are checked against Python so the numbers are not hand-guessed.
    for degrees in (0, 30, 50, 55, 60, 70, 90):
        import math

        target = Vec2(
            int(10 * MILLI * math.cos(math.radians(degrees))),
            int(10 * MILLI * math.sin(math.radians(degrees))),
        )
        expected = py.can_hit(Vec2(0, 0), target, 5000)
        actual = gd.can_hit(_v(0, 0), _v(target.x, target.y), 5000)
        assert actual == expected, f"diverged at {degrees} degrees: gd={actual} py={expected}"


def test_the_behind_facing_guard_is_dead_at_the_shipped_arc() -> None:
    """Measured, not assumed: `dot <= 0` cannot decide anything while the arc is 100.

    Flipping `>=` to `>` in the arc comparison and deleting the `dot <= 0` guard both
    left the 12,000-case grid green. That is not a hole in the grid; it is a fact about
    the numbers, and it deserves to be written down rather than papered over with an
    arbitrary "boundary" case that does not exist.

    * A target behind the player (negative dot) is already rejected by the cosine test for
      any half-arc below 90 degrees: `643/1000` at 50 degrees is positive, so
      `dot * 1000` cannot reach it.
    * `dot * cos_den == cos_num * |offset| * |facing|` has no integer solutions at this
      arc and reach, so `>=` and `>` agree on every position and radius reachable in play.

    The guard is kept because it is correct and because a designer widening the arc to
    180 degrees would need it — `test_the_behind_facing_guard_matters_for_a_wide_arc`
    shows exactly where it starts to matter.
    """
    from tools.aether_sim.combat import _cos_thousandths, _safe_isqrt

    arc = pycombat.MELEE_ARC_DEGREES
    cos_num = _cos_thousandths(arc // 2)[0]
    reach = pycombat.MELEE_RANGE_MILLI + 5000
    assert cos_num > 0, "this test is about a *narrow* arc"

    decided_by_guard = 0
    for x in range(-60, 61):
        for y in range(-60, 61):
            target = Vec2(x * MILLI, y * MILLI)
            distance_sq = target.length_sq()
            if distance_sq == 0 or distance_sq > reach * reach:
                continue
            dot = target.x * MILLI
            if dot > 0:
                continue
            offset_len = _safe_isqrt(distance_sq)
            if dot * 1000 >= cos_num * offset_len * MILLI:
                decided_by_guard += 1

    assert decided_by_guard == 0, (
        "the behind-facing guard now decides something; the grid must be extended to "
        "cover it rather than this test being deleted"
    )


def test_replacing_the_behind_facing_guard_with_a_stricter_one_changes_nothing(GdCombat) -> None:
    """The guard is *provably* undecided at this arc: `dot <= 0` -> `dot < 0` is a no-op.

    `dot == 0` is the only input the two versions disagree on, and at that point both
    return false anyway (the cosine comparison is `0 >= 643 * |offset| * |facing|`, never
    true). Running the real port against a mutated copy proves it for the shipped numbers
    instead of restating the argument.
    """
    source = open(GD, encoding="utf-8").read()  # noqa: SIM115
    mutated = source.replace("\tif dot <= 0:", "\tif dot < 0:")
    assert mutated != source, "the guard this test mutates is gone"
    Strict = gd_subset.load_source(mutated, "<strict>")

    py = pycombat.MeleeAttack(facing=Vec2(MILLI, 0))
    gd = GdCombat(_v(MILLI, 0))
    strict = Strict(_v(MILLI, 0))
    for _ in range(pycombat.MELEE_WINDUP_TICKS):
        py.tick()
        gd.tick()
        strict.tick()

    for x in range(-40, 41):
        for y in range(-40, 41):
            for radius in (0, 5000, 8000):
                expected = py.can_hit(Vec2(0, 0), Vec2(x * MILLI, y * MILLI), radius)
                assert gd.can_hit(_v(0, 0), _v(x * MILLI, y * MILLI), radius) == expected
                assert strict.can_hit(_v(0, 0), _v(x * MILLI, y * MILLI), radius) == expected, (
                    f"the stricter guard changed the answer at ({x}, {y}) radius {radius}"
                )


def test_the_behind_facing_guard_matters_for_a_wide_arc() -> None:
    """The same measurement at 180 degrees, where the guard is the only thing working."""
    from tools.aether_sim.combat import _cos_thousandths, _safe_isqrt

    cos_num = _cos_thousandths(90)[0]
    assert cos_num == 0, "a 180-degree arc has a zero cosine at its edge"

    decided_by_guard = 0
    for x in range(-60, 61):
        for y in range(-60, 61):
            target = Vec2(x * MILLI, y * MILLI)
            distance_sq = target.length_sq()
            if distance_sq == 0 or distance_sq > (pycombat.MELEE_RANGE_MILLI + 5000) ** 2:
                continue
            dot = target.x * MILLI
            if dot > 0:
                continue
            if dot * 1000 >= cos_num * _safe_isqrt(distance_sq) * MILLI:
                decided_by_guard += 1

    assert decided_by_guard > 0, (
        "at 180 degrees the cosine test accepts targets behind the player; if this "
        "reaches zero, the guard really is dead code and should be deleted"
    )


def test_one_hit_per_body_per_swing(GdCombat) -> None:
    py, gd = pycombat.MeleeAttack(facing=Vec2(MILLI, 0)), GdCombat(_v(MILLI, 0))
    for body in (3, 4, 3, 5, 4):
        assert gd.register_hit(body) == (body not in py.already_hit)
        py.already_hit.add(body)
    assert gd.already_hit_count() == len(py.already_hit) == 3


def test_zero_facing_is_refused_by_both(GdCombat) -> None:
    with pytest.raises(pycombat.CombatError):
        pycombat.MeleeAttack(facing=Vec2(0, 0))
    gd = GdCombat(_v(0, 0))
    assert gd.is_valid() is False, "a swing with no direction must be refused"


def test_affordability_rule_matches(GdCombat) -> None:
    for have in (0, 59, 60, 150, 1000):
        for cost in (0, 60, 150, 1001):
            assert GdCombat.spell_cost_check(have, cost) == pycombat.spell_cost_check(
                have, cost
            ), f"diverged at have={have} cost={cost}"


def test_negative_cost_is_refused_by_both(GdCombat) -> None:
    with pytest.raises(pycombat.CombatError):
        pycombat.spell_cost_check(100, -1)
    assert GdCombat.spell_cost_check(100, -1) is False


# -- the tests have to be able to fail --------------------------------------


def test_the_geometry_tests_depend_on_the_real_arc_constant(GdCombat) -> None:
    """A negative control: change the arc in a copy and the grid must disagree."""
    source = open(GD, encoding="utf-8").read()  # noqa: SIM115
    mutated = source.replace(
        "const MELEE_ARC_DEGREES: int = 100", "const MELEE_ARC_DEGREES: int = 20"
    )
    assert mutated != source, "the constant this test mutates is gone"

    Narrow = gd_subset.load_source(mutated, "<mutant>")
    py = pycombat.MeleeAttack(facing=Vec2(MILLI, 0))
    narrow = Narrow(_v(MILLI, 0))
    for _ in range(pycombat.MELEE_WINDUP_TICKS):
        py.tick()
        narrow.tick()

    target = Vec2(int(10 * MILLI), int(10 * MILLI))  # 45 degrees out
    assert py.can_hit(Vec2(0, 0), target, 5000) is True
    assert narrow.can_hit(_v(0, 0), _v(target.x, target.y), 5000) is False, (
        "narrowing the arc to 20 degrees did not change the 45-degree hit"
    )


def test_the_source_is_parsed_not_transcribed() -> None:
    source = open(GD, encoding="utf-8").read()  # noqa: SIM115
    mutated = source.replace("const MELEE_DAMAGE: int = 8", "const MELEE_DAMAGE: int = 9")
    assert mutated != source
    assert gd_subset.load_source(mutated, "<mutant>").MELEE_DAMAGE == 9


def test_the_limitations_are_written_down() -> None:
    source = open(GD, encoding="utf-8").read()  # noqa: SIM115
    assert "B-01" in source, "the port must say Godot has never run it"
    assert "assert" in source, "the port must explain why it avoids assert-only guards"
