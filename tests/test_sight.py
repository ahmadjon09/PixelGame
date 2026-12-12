"""Line of sight and separation steering."""

from __future__ import annotations

from tools.aether_sim.sight import has_line_of_sight, separate
from tools.aether_sim.vec import MILLI, Vec2
from tools.aether_sim.world import TILE_MILLI, World


def _centre(tx: int, ty: int) -> Vec2:
    return Vec2(tx * TILE_MILLI + TILE_MILLI // 2, ty * TILE_MILLI + TILE_MILLI // 2)


def test_open_room_has_line_of_sight() -> None:
    world = World.from_ascii([".....", ".....", "....."], name="open")
    assert has_line_of_sight(world, _centre(0, 0), _centre(4, 2))


def test_wall_blocks_line_of_sight() -> None:
    world = World.from_ascii(["..#..", "..#..", "..#.."], name="wall")
    assert not has_line_of_sight(world, _centre(0, 1), _centre(4, 1))


def test_horizontal_sight_through_a_gap() -> None:
    """A wall with a hole in the middle row must not block a straight sight line."""
    world = World.from_ascii(
        [
            "...#...",
            "...#...",
            ".......",
            "...#...",
            "...#...",
        ],
        name="gap",
    )
    assert has_line_of_sight(world, _centre(0, 2), _centre(6, 2))


def test_gap_does_not_reveal_across_a_wall_row() -> None:
    """Looking from a different row must still be blocked by the wall."""
    world = World.from_ascii(
        [
            "...#...",
            "...#...",
            ".......",
            "...#...",
            "...#...",
        ],
        name="gap",
    )
    assert not has_line_of_sight(world, _centre(0, 0), _centre(6, 0))


def test_adjacent_tiles_always_see_each_other() -> None:
    world = World.from_ascii(["..", ".."], name="tiny")
    assert has_line_of_sight(world, _centre(0, 0), _centre(0, 0))


def test_separation_ignores_distant_neighbours() -> None:
    result = separate(Vec2(0, 0), [Vec2(100 * MILLI, 0)], radius_milli=5 * MILLI)
    assert result.crowded is False
    assert result.offset.is_zero()


def test_separation_pushes_apart_overlapping_bodies() -> None:
    result = separate(Vec2(0, 0), [Vec2(MILLI, 0)], radius_milli=5 * MILLI)
    assert result.crowded is True
    assert result.offset.x < 0, "a neighbour to the right must push us left"


def test_exactly_stacked_bodies_pick_a_deterministic_direction() -> None:
    first = separate(Vec2(0, 0), [Vec2(0, 0)], radius_milli=5 * MILLI)
    second = separate(Vec2(0, 0), [Vec2(0, 0)], radius_milli=5 * MILLI)
    assert first.crowded is True
    assert first.offset == second.offset, "never random: replay must be identical"


def test_separation_is_clamped_in_a_crowd() -> None:
    crowd = [Vec2(0, 0) for _ in range(20)]
    result = separate(Vec2(0, 0), crowd, radius_milli=5 * MILLI, push_milli=250)
    assert abs(result.offset.x) <= 500
    assert abs(result.offset.y) <= 500


def test_bad_parameters_are_rejected() -> None:
    import pytest

    with pytest.raises(ValueError, match="positive"):
        separate(Vec2(0, 0), [], radius_milli=0)
    with pytest.raises(ValueError, match="negative"):
        separate(Vec2(0, 0), [], radius_milli=5, push_milli=-1)
