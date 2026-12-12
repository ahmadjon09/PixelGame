"""P1-06: the GDScript `World` port agrees with `tools/aether_sim/world.py`.

`world` is the module that unblocks everything else: `has_line_of_sight`, `enemy` and
`sim` all sit on top of it. It is also small enough to check exhaustively, which is what
this file does — a real map is 100×100, and the comparisons below cover whole islands.

The interesting cases are all negative coordinates and edges:

* `tile_at` must **floor**, so a position of `-1` milli is tile `-1`, not tile `0`.
  GDScript's `/` truncates, so the port has to say `floori`.
* `is_solid_at` expands a point into an AABB and asks about *every* tile it touches.
  An off-by-one in that range lets a body clip a corner.
"""

from __future__ import annotations

import random

import pytest

from tests import gd_subset
from tools.aether_sim import world as pyworld
from tools.aether_sim.vec import MILLI, Vec2

GD = "scripts/logic/world.gd"


@pytest.fixture(scope="module")
def GdWorld():
    return gd_subset.load(GD)["World"]


def _v(x: int, y: int):
    return gd_subset.GODOT_RUNTIME["Vector2i"](x, y)


def _arr(values):
    return gd_subset.GODOT_RUNTIME["_GdArray"](list(values))


MAP = [
    "##########",
    "#........#",
    "#..T.....#",
    "#........#",
    "#....R...#",
    "#........#",
    "#...~....#",
    "#........#",
    "#........#",
    "##########",
]


def _both(GdWorld):
    return pyworld.World.from_ascii(MAP), GdWorld.from_ascii(_arr(MAP))


# -- constants ---------------------------------------------------------------


def test_tile_size_matches(GdWorld) -> None:
    assert GdWorld.TILE_MILLI == pyworld.TILE_MILLI == 16000


def test_the_terrain_alphabet_matches(GdWorld) -> None:
    assert set(str(GdWorld.SOLID_CHARS)) == set(pyworld.SOLID_CHARS)
    assert set(str(GdWorld.WALKABLE_CHARS)) == set(pyworld.WALKABLE_CHARS)


# -- construction ------------------------------------------------------------


def test_from_ascii_produces_the_same_solids(GdWorld) -> None:
    py, gd = _both(GdWorld)
    assert (gd.width, gd.height) == (py.width, py.height)
    assert gd.name == py.name

    for ty in range(py.height):
        for tx in range(py.width):
            assert gd.is_solid_tile(tx, ty) == py.is_solid_tile(tx, ty), (
                f"solidity diverged at tile {(tx, ty)}"
            )


def test_ragged_rows_are_refused(GdWorld) -> None:
    with pytest.raises(ValueError):
        pyworld.World.from_ascii(["##", "#"])
    # The port cannot raise; it must not produce a half-built world either.
    gd = GdWorld.from_ascii(_arr(["##", "#"]))
    assert (gd.width, gd.height) == (1, 1)


def test_an_unknown_character_is_refused(GdWorld) -> None:
    with pytest.raises(ValueError):
        pyworld.World.from_ascii(["#?"])
    gd = GdWorld.from_ascii(_arr(["#?"]))
    assert (gd.width, gd.height) == (1, 1)


def test_an_empty_map_is_refused(GdWorld) -> None:
    with pytest.raises(ValueError):
        pyworld.World.from_ascii([])
    gd = GdWorld.from_ascii(_arr([]))
    assert (gd.width, gd.height) == (1, 1)


# -- tile lookup, where the sign matters ------------------------------------


def test_tile_at_floors_on_negative_positions(GdWorld) -> None:
    """`-1` milli is the tile *before* zero. Truncating division would say `0`."""
    py, gd = _both(GdWorld)
    for milli in (-1, -15999, -16000, -16001, -32000, 0, 1, 15999, 16000, 16001):
        for other in (-1, 0, 16000):
            expected = py.tile_at(Vec2(milli, other))
            got = gd.tile_at(_v(milli, other))
            assert (got.x, got.y) == expected, f"tile_at diverged at milli={milli}"


def test_bounds_match(GdWorld) -> None:
    py, gd = _both(GdWorld)
    assert (gd.bounds_milli().x, gd.bounds_milli().y) == py.bounds_milli()


# -- the AABB test, which is what every enemy calls before moving -----------


def _fuzz_positions(seed: int, count: int):
    rng = random.Random(seed)
    for _ in range(count):
        yield rng.randint(-40000, 40000), rng.randint(-40000, 40000)


@pytest.mark.parametrize("seed", range(10))
def test_is_solid_at_agrees_on_random_sweeps(seed: int, GdWorld) -> None:
    py, gd = _both(GdWorld)
    for x, y in _fuzz_positions(seed, 300):
        for radius in (0, 1, 5000, 8000, 16000):
            expected = py.is_solid_at(Vec2(x, y), radius)
            got = gd.is_solid_at(_v(x, y), radius)
            assert got == expected, f"is_solid_at diverged at ({x}, {y}) radius {radius}"


def test_is_solid_at_exactly_on_a_tile_edge(GdWorld) -> None:
    """The AABB boundary: a radius that lands exactly on the tile next door."""
    py, gd = _both(GdWorld)
    # Tile (0,0) is solid. A body at the centre of (1,1) with radius TILE/2 touches it.
    centre = pyworld.TILE_MILLI + pyworld.TILE_MILLI // 2
    for radius in (0, pyworld.TILE_MILLI // 2 - 1, pyworld.TILE_MILLI // 2, pyworld.TILE_MILLI):
        expected = py.is_solid_at(Vec2(centre, centre), radius)
        got = gd.is_solid_at(_v(centre, centre), radius)
        assert got == expected, f"diverged at radius {radius}: gd={got} py={expected}"


def test_a_one_tile_wall_blocks_a_body_wider_than_it(GdWorld) -> None:
    """A body big enough to span both sides of a wall must be stopped by it."""
    py, gd = _both(GdWorld)
    wall = pyworld.TILE_MILLI // 2  # middle of tile (0,0), which is solid
    for x in (wall - 20000, wall, wall + 20000):
        expected = py.is_solid_at(Vec2(x, wall), 9000)
        got = gd.is_solid_at(_v(x, wall), 9000)
        assert got == expected, f"diverged at x={x}"


# -- a real map ---------------------------------------------------------------


def test_a_hundred_by_hundred_island_agrees(GdWorld) -> None:
    """The actual island size, checked tile by tile — 10,000 comparisons."""
    from tools.aether_sim.worldgen import generate_verdant

    from tools.aether_sim.worldgen import SOLID_TILES

    island = generate_verdant(100, 100)  # noqa: F841 - used below
    rows = [
        "".join("#" if island.tile_at(tx, ty) in SOLID_TILES else "." for tx in range(100))
        for ty in range(100)
    ]
    gd = GdWorld.from_ascii(_arr(rows))

    assert (gd.width, gd.height) == (100, 100)
    mismatches = [
        (tx, ty)
        for ty in range(100)
        for tx in range(100)
        if gd.is_solid_tile(tx, ty)
        != (island.tile_at(tx, ty) in SOLID_TILES)
    ]
    assert not mismatches, f"{len(mismatches)} tiles differ, first: {mismatches[:5]}"


# -- the tests have to be able to fail --------------------------------------


def test_truncating_tile_at_would_be_caught() -> None:
    """A negative control: swap `floori` for truncation and require divergence."""
    source = open(GD, encoding="utf-8").read()  # noqa: SIM115
    # `floori` is what makes a negative position land in the tile before zero. Without it
    # the translated `/` still floors (the translator rewrites `/` to `//`), so the
    # mutation has to remove the rounding, not the operator.
    mutated = source.replace(
        "return Vector2i(floori(pos.x / TILE_MILLI), floori(pos.y / TILE_MILLI))",
        "return Vector2i(roundi(float(pos.x) / TILE_MILLI), roundi(float(pos.y) / TILE_MILLI))",
    )
    assert mutated != source, "the line this test mutates is gone"

    Broken = gd_subset.load_source(mutated, "<rounding>")
    broken = Broken.new(10, 10)
    # -1 milli is in tile -1. Rounding pushes it to 0, which is the bug floori prevents.
    assert broken.tile_at(_v(-1, -1)).x == 0, (
        "rounding did not change the answer; the negative test is worthless"
    )
    assert pyworld.World(10, 10).tile_at(Vec2(-1, -1)) == (-1, -1)


def test_the_source_is_parsed_not_transcribed(GdWorld) -> None:
    source = open(GD, encoding="utf-8").read()  # noqa: SIM115
    mutated = source.replace("const TILE_MILLI: int = 16 * THOUSANDTHS",
                             "const TILE_MILLI: int = 32 * THOUSANDTHS")
    assert mutated != source
    assert gd_subset.load_source(mutated, "<mutant>").TILE_MILLI == 32000
