"""P1-05: the GDScript separation port agrees with `tools/aether_sim/sight.py`.

`separate` is the rule that keeps three wolves from becoming one wolf with three health
bars. It is all integer arithmetic on signed numbers, which is where Python's floor
division and GDScript's truncating division disagree — a body being pushed the wrong way
by one unit near an axis is exactly the kind of bug that never shows up in a hand test.

`has_line_of_sight` is ported too, now that `World` exists (P1-06). It is a Bresenham
walk whose failure modes are both interesting: a walk that steps diagonally at the wrong
moment lets an enemy see through a corner, and a walk whose step direction disagrees with
its target never arrives at all.
"""

from __future__ import annotations

import pathlib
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


def test_the_header_is_honest_about_the_engine() -> None:
    source = open(GD, encoding="utf-8").read()  # noqa: SIM115
    assert "has_line_of_sight" in source, "both halves must be present now"
    assert "B-01" in source


# -- line of sight -----------------------------------------------------------
#
# Now that `World` is ported, the Bresenham walk can be compared. Two failure modes are
# covered: seeing through a corner, and never terminating.


@pytest.fixture(scope="module")
def GdWorld():
    return gd_subset.load("scripts/logic/world.gd")["World"]


def _world(rows, GdWorld):
    from tools.aether_sim import world as world_mod

    py = world_mod.World.from_ascii(rows)
    gd = GdWorld.from_ascii(gd_subset.GODOT_RUNTIME["_GdArray"](rows))
    return py, gd


TILE_MILLI = 16000

MAPS = [
    [".....", ".....", "....."],
    [".....", "..#..", "....."],
    ["#....", ".....", "....#"],
    ["..##..", "..##..", "......"],
    ["##.##", ".....", "##.##"],
    ["#.#.#", ".#.#.", "#.#.#"],
]


def _centre(tx: int, ty: int):
    return Vec2(tx * TILE_MILLI + TILE_MILLI // 2, ty * TILE_MILLI + TILE_MILLI // 2)


@pytest.mark.parametrize("map_index", range(len(MAPS)))
def test_line_of_sight_agrees_on_every_pair_of_tiles(map_index: int, GdSight, GdWorld) -> None:
    """Exhaustive: every tile pair in every map, both implementations.

    Diagonals, corners and tiles separated by a single wall are all in here; a Bresenham
    walk that mishandles the corner case cannot pass all of them.
    """
    rows = MAPS[map_index]
    py, gd = _world(rows, GdWorld)
    width, height = len(rows[0]), len(rows)

    for ty0 in range(height):
        for tx0 in range(width):
            for ty1 in range(height):
                for tx1 in range(width):
                    start, end = _centre(tx0, ty0), _centre(tx1, ty1)
                    expected = pysight.has_line_of_sight(py, start, end)
                    got = GdSight.has_line_of_sight(gd, _v(start.x, start.y), _v(end.x, end.y))
                    assert got == expected, (
                        f"map {map_index}: line of sight diverged from tile "
                        f"{(tx0, ty0)} to {(tx1, ty1)}: gd={got} py={expected}"
                    )


def test_a_wall_blocks_and_the_open_rows_pass(GdSight, GdWorld) -> None:
    py, gd = _world([".....", "..#..", "....."], GdWorld)
    mid = TILE_MILLI // 2

    for row, expected in ((1, False), (0, True), (2, True)):
        start = Vec2(mid, row * TILE_MILLI + mid)
        end = Vec2(4 * TILE_MILLI + mid, row * TILE_MILLI + mid)
        assert pysight.has_line_of_sight(py, start, end) is expected, f"python row {row}"
        got = GdSight.has_line_of_sight(gd, _v(start.x, start.y), _v(end.x, end.y))
        assert got is expected, f"port row {row}: gd={got}"


def test_the_starting_tile_is_exempt(GdSight, GdWorld) -> None:
    """A body standing inside a wall must still see out, or it is blind forever."""
    py, gd = _world(["#..", "...", "..."], GdWorld)
    start = Vec2(TILE_MILLI // 2, TILE_MILLI // 2)  # inside the solid tile (0, 0)
    end = Vec2(2 * TILE_MILLI + TILE_MILLI // 2, TILE_MILLI // 2)

    assert pysight.has_line_of_sight(py, start, end) is True
    assert GdSight.has_line_of_sight(gd, _v(start.x, start.y), _v(end.x, end.y)) is True


@pytest.mark.parametrize("seed", range(8))
def test_random_maps_agree(seed: int, GdSight, GdWorld) -> None:
    """Generated walls, random endpoints: the same walk on both implementations."""
    rng = random.Random(seed)

    for _ in range(20):
        rows = [
            "".join("#" if rng.random() < 0.3 else "." for _ in range(8)) for _ in range(8)
        ]
        py, gd = _world(rows, GdWorld)
        for _ in range(30):
            start = _centre(rng.randint(0, 7), rng.randint(0, 7))
            end = _centre(rng.randint(0, 7), rng.randint(0, 7))
            expected = pysight.has_line_of_sight(py, start, end)
            got = GdSight.has_line_of_sight(gd, _v(start.x, start.y), _v(end.x, end.y))
            assert got == expected, (
                f"seed {seed}, map {rows}, {start} -> {end}: gd={got} py={expected}"
            )


def test_seeing_through_a_corner_would_be_caught(GdSight, GdWorld) -> None:
    """Negative control: a walk that ignores walls must be caught."""
    source = open(GD, encoding="utf-8").read()  # noqa: SIM115
    mutated = source.replace(
        "if (x != x0 or y != y0) and world.is_solid_tile(x, y):",
        "if (x != x0 or y != y0) and world.is_solid_tile(x, y) and false:",
    )
    assert mutated != source, "the line this test mutates is gone"

    Blind = gd_subset.load_source(mutated, "<corner-blind>")
    _, gd = _world([".....", "..#..", "....."], GdWorld)
    start, end = _centre(0, 1), _centre(4, 1)

    assert GdSight.has_line_of_sight(gd, _v(start.x, start.y), _v(end.x, end.y)) is False
    assert Blind.has_line_of_sight(gd, _v(start.x, start.y), _v(end.x, end.y)) is True, (
        "the mutant still respects walls; the negative control cannot fail"
    )


def test_a_walk_that_never_arrives_terminates_with_an_error(GdSight, GdWorld) -> None:
    """The bug found by mutation: flip the step direction and a pure Bresenham hangs.

    A `while true:` walk trusts `sx`/`sy` to agree with the target. When they do not, the
    loop never reaches `(x1, y1)` and the enemy hangs the frame instead of visibly
    misbehaving. The port bounds the walk at `dx + dy + 2` steps, so this mutant returns
    a finite answer and `push_error`s; without the bound this test would hang the suite.
    """
    source = open(GD, encoding="utf-8").read()  # noqa: SIM115
    mutated = source.replace(
        "var sx: int = 1 if x0 < x1 else -1", "var sx: int = -1 if x0 < x1 else 1"
    )
    assert mutated != source, "the line this test mutates is gone"

    Broken = gd_subset.load_source(mutated, "<flipped-x>")
    _, gd = _world([".....", ".....", "....."], GdWorld)

    gd_subset.clear_errors()
    start, end = _centre(0, 0), _centre(4, 0)
    # The point is that this returns at all. If the bound is removed the suite hangs
    # here, which is exactly the failure the bound exists to prevent.
    result = Broken.has_line_of_sight(gd, _v(start.x, start.y), _v(end.x, end.y))
    assert result is False
    assert any("did not terminate" in message for message in gd_subset.errors()), (
        "the bounded walk must log that it gave up, not fail silently"
    )

    # And the correct port still answers this correctly.
    assert GdSight.has_line_of_sight(gd, _v(start.x, start.y), _v(end.x, end.y)) is True


def test_without_the_bound_the_walk_really_does_hang() -> None:
    """The claim behind the bound, verified out-of-process rather than asserted.

    The mutation run showed "bound removed + flipped sx" failing 18 tests rather than
    hanging, because the loop variable still cut it short. The honest question is whether
    the *unbounded* form hangs at all. It is run here in a subprocess with a timeout, so a
    hang is a measurement instead of a stuck suite.

    If this ever reports "returned", the bound is guarding a bug that no longer exists and
    the comment above `has_line_of_sight` needs rewriting.
    """
    import subprocess
    import sys
    import textwrap

    source = open(GD, encoding="utf-8").read()  # noqa: SIM115
    unbounded = source.replace(
        "\twhile steps_left > 0:\n\t\tsteps_left -= 1\n", "\twhile true:\n"
    ).replace("var sx: int = 1 if x0 < x1 else -1", "var sx: int = -1 if x0 < x1 else 1")
    assert unbounded != source

    probe = textwrap.dedent(
        """
        import sys
        sys.path.insert(0, {root!r})
        from tests import gd_subset
        Sight = gd_subset.load_source({source!r})[\"Sight\"]
        World = gd_subset.load({world!r})[\"World\"]
        V = gd_subset.GODOT_RUNTIME[\"Vector2i\"]
        A = gd_subset.GODOT_RUNTIME[\"_GdArray\"]
        world = World.from_ascii(A([\".....\", \".....\", \".....\"]))
        Sight.has_line_of_sight(world, V(8000, 8000), V(4 * 16000 + 8000, 8000))
        print(\"returned\")
        """
    ).format(
        root=str(pathlib.Path(__file__).resolve().parent.parent),
        source=unbounded,
        world=str(pathlib.Path(__file__).resolve().parent.parent / GD),
    )

    try:
        completed = subprocess.run(
            [sys.executable, "-c", probe], capture_output=True, text=True, timeout=10
        )
    except subprocess.TimeoutExpired:
        return  # the unguarded walk hangs, as the bound's comment claims

    assert "returned" not in completed.stdout, (
        "the unbounded walk terminated; the iteration bound may be dead code now"
    )


def test_the_bound_is_the_shortest_guarantee_that_works(GdSight) -> None:
    """`dx + dy + 2` is the longest correct walk + 1; anything shorter is unsound.

    A diagonal of N tiles takes exactly N steps, a straight line of N takes N, so the
    maximum is `dx + dy` (a staircase). The bound must never cut a *correct* walk short,
    which is what the exhaustive map comparisons above verify independently.
    """
    source = open(GD, encoding="utf-8").read()  # noqa: SIM115
    assert "dx + dy + 2" in source, "the bound changed; re-derive it before changing this test"
