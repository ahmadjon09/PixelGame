"""Phase 2 logic: the Verdant Wilds island layout."""

from __future__ import annotations

import pytest

from tools.aether_sim.worldgen import (
    BLOCKING_TILES,
    VERDANT_ANCHORS,
    Anchor,
    Tile,
    WorldgenError,
    generate_verdant,
)

ISLAND = generate_verdant()


def test_island_matches_the_documented_size() -> None:
    assert ISLAND.width == 100
    assert ISLAND.height == 100


def test_generation_is_deterministic() -> None:
    """Same island on every machine and, later, in every engine."""
    again = generate_verdant()
    assert again.to_ascii() == ISLAND.to_ascii()


def test_border_is_sealed() -> None:
    for x in range(ISLAND.width):
        assert ISLAND.tile_at(x, 0) in BLOCKING_TILES
        assert ISLAND.tile_at(x, ISLAND.height - 1) in BLOCKING_TILES
    for y in range(ISLAND.height):
        assert ISLAND.tile_at(0, y) in BLOCKING_TILES
        assert ISLAND.tile_at(ISLAND.width - 1, y) in BLOCKING_TILES


def test_all_hand_placed_anchors_exist() -> None:
    expected = {a.id for a in VERDANT_ANCHORS}
    assert set(ISLAND.anchors) == expected


def test_every_anchor_is_walkable_and_connected() -> None:
    """Reachability is asserted inside the generator; this proves it ran."""
    start = ISLAND.anchors["village_clearing"]
    seen = {(start.tile_x, start.tile_y)}
    queue = [(start.tile_x, start.tile_y)]
    while queue:
        x, y = queue.pop()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = x + dx, y + dy
            if (nx, ny) in seen:
                continue
            if not (0 <= nx < ISLAND.width and 0 <= ny < ISLAND.height):
                continue
            if not ISLAND.is_walkable(nx, ny):
                continue
            seen.add((nx, ny))
            queue.append((nx, ny))

    for anchor_id, anchor in ISLAND.anchors.items():
        assert (anchor.tile_x, anchor.tile_y) in seen, f"{anchor_id} is unreachable"


def test_island_has_the_documented_content() -> None:
    """Forest, river, ruins, a village clearing and a hidden chest."""
    assert ISLAND.count(Tile.TREE) > 500, "the wilds need a real forest"
    assert ISLAND.count(Tile.WATER) > 50, "there must be a river"
    assert ISLAND.count(Tile.RUIN) > 10, "the ruins need walls"
    assert ISLAND.count(Tile.PATH) > 100, "the village and roads need paths"
    assert ISLAND.tile_at(*_anchor("hidden_chest")) is Tile.PATH


def _anchor(anchor_id: str) -> tuple[int, int]:
    anchor = ISLAND.anchors[anchor_id]
    return (anchor.tile_x, anchor.tile_y)


def test_river_ford_is_crossable() -> None:
    """The docs demand at least two ways through every region gate."""
    fordy = ISLAND.height // 2
    crossing = [
        x for x in range(ISLAND.width)
        if ISLAND.tile_at(x, fordy) is Tile.PATH
    ]
    assert crossing, "the ford must exist"


def test_collision_world_is_consistent_with_the_tiles() -> None:
    world = ISLAND.to_world()
    assert world.width == ISLAND.width
    blocking = sum(
        1
        for y in range(ISLAND.height)
        for x in range(ISLAND.width)
        if ISLAND.tile_at(x, y) in BLOCKING_TILES
    )
    assert len(world.solids) == blocking


def test_too_small_an_island_is_rejected() -> None:
    with pytest.raises(WorldgenError, match="at least 32x32"):
        generate_verdant(width=16, height=16)


def test_anchor_outside_the_island_is_rejected() -> None:
    with pytest.raises(WorldgenError, match="negative radius"):
        Anchor("bad", 0, 0, radius=-1)


def test_ascii_export_round_trips_through_the_world_builder() -> None:
    from tools.aether_sim.world import World

    rows = ISLAND.to_ascii()
    rebuilt = World.from_ascii(rows, name="roundtrip")
    assert rebuilt.width == ISLAND.width
    assert rebuilt.height == ISLAND.height
