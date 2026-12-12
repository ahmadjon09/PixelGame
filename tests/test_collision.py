"""Movement and collision rules against real geometry."""

from __future__ import annotations

from tools.aether_sim.intent import Intent
from tools.aether_sim.sim import Sim
from tools.aether_sim.vec import MILLI, Vec2
from tools.aether_sim.world import TILE_MILLI, World


def _sim_at(tile_x: int, tile_y: int, world: World | None = None) -> Sim:
    sim = Sim(world=world) if world else Sim()
    sim.player.pos = Vec2(tile_x * TILE_MILLI + TILE_MILLI // 2, tile_y * TILE_MILLI + TILE_MILLI // 2)
    return sim


def test_wall_blocks_and_reports_event() -> None:
    world = World.from_ascii(["#.#"], name="corridor")
    # tile (0,0) solid, (1,0) free, (2,0) solid
    sim = Sim(world=world)
    sim.player.pos = Vec2(TILE_MILLI + TILE_MILLI // 2, TILE_MILLI // 2)
    sim.player.radius = 2 * MILLI

    events: list[str] = []
    for _ in range(200):
        events.extend(sim.step(Intent(move_x=1)))

    assert "blocked_x" in events, "the right wall must block horizontal movement"
    assert sim.player.pos.x < 2 * TILE_MILLI, "player must never enter the solid tile"


def test_slide_along_wall_keeps_the_free_axis() -> None:
    world = World.from_ascii(
        [
            "###",
            "...",
            "###",
        ],
        name="tunnel",
    )
    sim = _sim_at(0, 1, world)
    sim.player.radius = 2 * MILLI
    start_x = sim.player.pos.x

    # Push diagonally into the bottom wall: X must still advance.
    for _ in range(20):
        sim.step(Intent(move_x=1, move_y=1))

    assert sim.player.pos.x > start_x, "horizontal movement must survive a vertical block"
    assert sim.player.pos.y < 2 * TILE_MILLI, "player must not fall through the wall"


def test_world_bounds_are_enforced() -> None:
    world = World.from_ascii(["..", ".."], name="open")
    sim = _sim_at(0, 0, world)
    sim.player.radius = 2 * MILLI
    for _ in range(300):
        sim.step(Intent(move_x=-1, move_y=-1))
    assert sim.player.pos.x >= sim.player.radius
    assert sim.player.pos.y >= sim.player.radius


def test_player_cannot_tunnel_through_a_thin_wall() -> None:
    """A one-tile wall must stop a max-speed step; no teleporting."""
    world = World.from_ascii(["...#..."], name="thin")
    sim = _sim_at(2, 0, world)
    sim.player.radius = 1 * MILLI
    for _ in range(100):
        sim.step(Intent(move_x=1))
    solid_left_edge = 3 * TILE_MILLI
    assert sim.player.pos.x <= solid_left_edge, "player tunnelled through a solid tile"


def test_spawn_helper_refuses_solid_tiles() -> None:
    """Regression: the first headless run spawned the player inside a wall.

    Nothing failed loudly; the walk simply crossed the map and the smoke test
    reported a false negative. Spawning inside geometry is now an error.
    """
    import pytest

    sim = Sim()
    with pytest.raises(ValueError, match="solid tile"):
        sim.place_player_at_tile(0, 0)


def test_spawn_helper_centres_on_a_free_tile() -> None:
    sim = Sim()
    sim.place_player_at_tile(5, 5)
    assert sim.player.pos == Vec2(5 * TILE_MILLI + TILE_MILLI // 2, 5 * TILE_MILLI + TILE_MILLI // 2)
