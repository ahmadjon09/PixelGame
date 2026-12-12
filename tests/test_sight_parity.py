"""P1-05: the GDScript separation port agrees with `tools/aether_sim/sight.py`.

`separate` is the rule that keeps three wolves from becoming one wolf with three health
bars. It is all integer arithmetic on signed numbers, which is where Python's floor
division and GDScript's truncating division disagree — a body being pushed the wrong way
by one unit near an axis is exactly the kind of bug that never shows up in a hand test.

`has_line_of_sight` is **not** ported: it needs `World`, which is still Python-only. The
port says so in its header instead of quietly shipping half the module.
"""

from __future__ import annotations

import random

import pytest

from tests import gd_subset
from tools.aether_sim import sight as pysight
from tools.aether_sim.vec import MILLI, Vec2

GD = "scripts/logic/sight.gd"


@pytest.fixture(scope="module")
def GdSight():
    return gd_subset.load(GD)["Sight"]


def _v(x: int, y: int):
    return gd_subset.GODOT_RUNTIME["Vector2i"](x, y)


def _arr(points: list[tuple[int, int]]):
    return gd_subset.GODOT_RUNTIME["_GdArray"]([_v(x, y) for x, y in points])


# -- the rules ---------------------------------------------------------------


def test_two_stacked_bodies_get_one_deterministic_nudge(GdSight) -> None:
    """Exactly stacked: one push, never a random direction (a replay must be repeatable)."""
    py = pysight.separate(Vec2(0, 0), [Vec2(0, 0)], 5000)
    gd = GdSight.separate(_v(0, 0), _arr([(0, 0)]), 5000)
    assert (gd["offset"].x, gd["offset"].y) == (py.offset.x, py.offset.y)
    assert gd["crowded"] == py.crowded is True


def test_non_overlapping_bodies_are_not_pushed(GdSight) -> None:
    """Comfortable distance produces no force, so patrol paths stay stable."""
    py = pysight.separate(Vec2(0, 0), [Vec2(20 * MILLI, 0)], 5000)
    gd = GdSight.separate(_v(0, 0), _arr([(20 * MILLI, 0)]), 5000)
    assert (py.offset.x, py.offset.y, py.crowded) == (0, 0, False)
    assert (gd["offset"].x, gd["offset"].y, gd["crowded"]) == (0, 0, False)


def test_a_body_exactly_at_twice_the_radius_is_not_pushed(GdSight) -> None:
    """The boundary of the overlap test, which `>=` and `>` disagree on.

    "Only overlapping bodies push" means a body at *exactly* `2 * radius` is already out
    of range. The fuzz never hit this because it needs `distance_sq` to equal
    `min_distance**2` on the nose; the random sweep draws coordinates that miss it. These
    are the real Pythagorean points on that circle for the shipped radii.
    """
    for radius, neighbours in [
        (2000, [(4000, 0), (-4000, 0), (0, 4000), (3840, 1120), (-3840, 1120)]),
        (3000, [(6000, 0), (-6000, 0), (5760, 1680), (-5760, -1680)]),
        (5000, [(10000, 0), (0, -10000), (9600, 2800), (-9600, -2800), (2800, 9600)]),
    ]:
        for x, y in neighbours:
            assert x * x + y * y == (radius * 2) ** 2, f"({x}, {y}) is not on the boundary"

            py = pysight.separate(Vec2(0, 0), [Vec2(x, y)], radius)
            gd = GdSight.separate(_v(0, 0), _arr([(x, y)]), radius)
            assert (py.offset.x, py.offset.y, py.crowded) == (0, 0, False), (
                f"python pushed a body at exactly 2r: radius={radius} at ({x}, {y})"
            )
            assert (gd["offset"].x, gd["offset"].y, gd["crowded"]) == (0, 0, False), (
                f"the port pushed a body at exactly 2r: radius={radius} at ({x}, {y})"
            )


def test_a_body_one_unit_inside_the_boundary_is_pushed(GdSight) -> None:
    """The other side of that boundary: 2r - 1 must push, so the test above is sharp."""
    radius = 5000
    py = pysight.separate(Vec2(0, 0), [Vec2(2 * radius - 1, 0)], radius)
    gd = GdSight.separate(_v(0, 0), _arr([(2 * radius - 1, 0)]), radius)
    assert py.crowded is True, "2r - 1 should already count as overlapping"
    assert (gd["offset"].x, gd["offset"].y) == (py.offset.x, py.offset.y)


def test_the_total_push_is_clamped(GdSight) -> None:
    """A crowd must not launch a body across the map."""
    neighbours = [(5000, 0)] * 20
    py = pysight.separate(Vec2(0, 0), [Vec2(x, y) for x, y in neighbours], 5000, 250)
    gd = GdSight.separate(_v(0, 0), _arr(neighbours), 5000, 250)
    assert (gd["offset"].x, gd["offset"].y) == (py.offset.x, py.offset.y)
    assert abs(gd["offset"].x) <= 500


def test_a_bad_radius_is_refused(GdSight) -> None:
    with pytest.raises(ValueError):
        pysight.separate(Vec2(0, 0), [], 0)
    result = GdSight.separate(_v(0, 0), _arr([]), 0)
    assert result["refused"] is True
    assert (result["offset"].x, result["offset"].y) == (0, 0)


def test_a_negative_push_is_refused(GdSight) -> None:
    with pytest.raises(ValueError):
        pysight.separate(Vec2(0, 0), [], 5000, -1)
    assert GdSight.separate(_v(0, 0), _arr([]), 5000, -1)["refused"] is True


# -- differential fuzz -------------------------------------------------------


@pytest.mark.parametrize("seed", range(30))
def test_random_crowds_agree(seed: int, GdSight) -> None:
    rng = random.Random(seed)

    for _ in range(40):
        pos = (rng.randint(-5000, 5000), rng.randint(-5000, 5000))
        radius = rng.choice([1, 5000, 8000])
        push = rng.choice([0, 1, 250, 500])
        # Neighbours cluster near the body so overlaps actually happen.
        neighbours = [
            (pos[0] + rng.randint(-12000, 12000), pos[1] + rng.randint(-12000, 12000))
            for _ in range(rng.randint(0, 4))
        ]

        py = pysight.separate(
            Vec2(*pos), [Vec2(x, y) for x, y in neighbours], radius, push
        )
        gd = GdSight.separate(_v(*pos), _arr(neighbours), radius, push)

        assert (gd["offset"].x, gd["offset"].y) == (py.offset.x, py.offset.y), (
            f"offset diverged at pos={pos} radius={radius} push={push} "
            f"neighbours={neighbours}"
        )
        assert gd["crowded"] == py.crowded, f"crowded diverged at {pos}"


def test_negative_components_are_floored_not_truncated(GdSight) -> None:
    """The one arithmetic difference that matters here.

    Python's `//` floors toward -inf; GDScript's `/` truncates toward zero. For a body
    pushed down-left, every component is negative, so a port using `/` would round each
    push toward zero and the body would drift. These cases are the ones where the two
    differ: a numerator that is not a multiple of the denominator.
    """
    rng = random.Random(99)
    checked = 0

    for _ in range(400):
        x = -rng.randint(1, 4000)
        y = -rng.randint(1, 4000)
        radius = rng.choice([2000, 3000, 5000])
        py = pysight.separate(Vec2(0, 0), [Vec2(x, y)], radius, 250)
        gd = GdSight.separate(_v(0, 0), _arr([(x, y)]), radius, 250)
        assert (gd["offset"].x, gd["offset"].y) == (py.offset.x, py.offset.y), (
            f"diverged at neighbour=({x}, {y}) radius={radius}"
        )
        checked += 1

    assert checked == 400


def test_isqrt_matches(GdSight) -> None:
    rng = random.Random(5)
    for value in [0, 1, 2, 3, 4, 15, 16, 17, 10**6] + [
        rng.randint(0, 10**8) for _ in range(150)
    ]:
        assert GdSight.isqrt_i(value) == pysight._isqrt(value), f"isqrt diverged at {value}"


def test_idiv_is_floor_division(GdSight) -> None:
    for numerator in range(-40, 41):
        for denominator in (1, 2, 3, 7):
            assert GdSight.idiv(numerator, denominator) == numerator // denominator, (
                f"idiv diverged at {numerator}//{denominator}"
            )


# -- the tests have to be able to fail --------------------------------------


def test_truncating_division_would_be_caught() -> None:
    """A negative control: swap `idiv` for truncation in a copy and require divergence."""
    source = open(GD, encoding="utf-8").read()  # noqa: SIM115
    mutated = source.replace(
        "\treturn -((-numerator + denominator - 1) / denominator)",
        "\treturn -((-numerator) / denominator)",
    )
    assert mutated != source, "the line this test mutates is gone"

    Broken = gd_subset.load_source(mutated, "<truncating>")
    diverged = [
        n for n in range(-40, 0) if Broken.idiv(n, 7) != n // 7
    ]
    assert diverged, "the truncating mutant computes the same floors: the test is worthless"


def test_the_source_is_parsed_not_transcribed() -> None:
    source = open(GD, encoding="utf-8").read()  # noqa: SIM115
    mutated = source.replace(
        "const DEFAULT_PUSH_MILLI: int = 250", "const DEFAULT_PUSH_MILLI: int = 260"
    )
    assert mutated != source
    assert gd_subset.load_source(mutated, "<mutant>").DEFAULT_PUSH_MILLI == 260


def test_the_unported_half_is_declared() -> None:
    """The header must say `has_line_of_sight` is missing, not imply the module is done."""
    source = open(GD, encoding="utf-8").read()  # noqa: SIM115
    assert "has_line_of_sight" in source
    assert "B-01" in source
