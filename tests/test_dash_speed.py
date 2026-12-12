"""P4-04: dash, and the walk-speed unit bug it uncovered.

Two things are checked here.

1. **Dash existed only as an intent name.** `Intent` accepted `"dash"`, `Vitals`
   defined `DASH_COST = 150`, and nothing connected them: pressing dash moved the
   player nowhere and spent nothing.
2. **Walking was 100x too slow.** `BASE_SPEED_MILLI_PER_SEC` was `2 * MILLI`
   (2 px/s) because the comment said "2 world units" while one world unit is a
   pixel, not a tile. One 16 px tile took 8 seconds; the 1600 px island took 13
   minutes to cross.
"""

from __future__ import annotations

import pytest

from tools.aether_sim.intent import Intent
from tools.aether_sim.player import (
    BASE_SPEED_MILLI_PER_SEC,
    DASH_COOLDOWN_TICKS,
    DASH_I_FRAMES_TICKS,
    DASH_TICKS,
    Player,
    speed_per_tick,
)
from tools.aether_sim.sim import Sim
from tools.aether_sim.vitals import DASH_COST
from tools.aether_sim.world import TILE_MILLI


def _dash_intent(dx: int = 1, dy: int = 0) -> Intent:
    return Intent(move_x=dx, move_y=dy, actions=frozenset({"dash"}))


def _open_sim() -> Sim:
    """Bottom-left of the harness room: nothing to collide with for a few tiles."""
    sim = Sim()
    sim.place_player_at_tile(2, 9)
    return sim


# -- the speed bug ----------------------------------------------------------


def test_walk_speed_crosses_a_tile_in_a_readable_time() -> None:
    """A 16 px tile must take well under a second, not eight.

    Pinned as a range, not an exact number: the point of the bug was that the value
    was 100x outside any playable range, so a bound is the honest assertion.
    """
    px_per_second = BASE_SPEED_MILLI_PER_SEC / 1000
    seconds_per_tile = (TILE_MILLI / 1000) / px_per_second
    assert 0.05 < seconds_per_tile < 0.35, (
        f"crossing one tile takes {seconds_per_tile:.2f}s at {px_per_second} px/s"
    )


def test_the_island_is_crossable_in_a_reasonable_time() -> None:
    px_per_second = BASE_SPEED_MILLI_PER_SEC / 1000
    island_px = 100 * (TILE_MILLI / 1000)  # 100 tiles
    minutes = (island_px / px_per_second) / 60
    assert minutes < 1.0, f"crossing the 100x100 island takes {minutes:.1f} minutes"


def test_walking_actually_moves_every_tick() -> None:
    """The old speed rounded to 33 milli/tick, which is easy to break further."""
    assert speed_per_tick(BASE_SPEED_MILLI_PER_SEC) > 100


def test_player_moves_in_the_sim_at_walk_speed() -> None:
    sim = _open_sim()
    start = sim.player.pos.x
    for _ in range(60):  # one second
        sim.step(Intent(move_x=1))
    travelled_px = (sim.player.pos.x - start) / 1000
    assert 80 <= travelled_px <= 120, f"one second of walking covered {travelled_px} px"


# -- dash -------------------------------------------------------------------


def test_dash_moves_the_player_faster_than_walking() -> None:
    sim = _open_sim()
    start = sim.player.pos.x
    sim.step(_dash_intent())
    for _ in range(DASH_TICKS):  # the dash already moved on its first tick
        sim.step(Intent())
    dash_distance = sim.player.pos.x - start

    walk_sim = _open_sim()
    walk_start = walk_sim.player.pos.x
    for _ in range(DASH_TICKS + 1):
        walk_sim.step(Intent(move_x=1))
    walk_distance = walk_sim.player.pos.x - walk_start

    assert dash_distance > 0, "the dash never moved the player"

    assert dash_distance > walk_distance * 2, (
        f"dash {dash_distance} vs walk {walk_distance}: the dash is not a burst"
    )


def test_dash_costs_stamina() -> None:
    """Exactly DASH_COST, checked across the tick the dash starts.

    `Vitals.tick()` also runs on this tick, so regen and the dash cost land in the
    same step. The contract that matters is the net: -DASH_COST after one tick.
    """
    sim = _open_sim()
    before = sim.vitals.stamina
    sim.step(_dash_intent())
    assert "dashed" in sim.events
    net = sim.vitals.stamina - before
    # -150 cost plus at most one tick of regen (2 per tick).
    assert -DASH_COST <= net <= -DASH_COST + 2, f"stamina changed by {net}"


def test_dash_refused_when_out_of_stamina() -> None:
    sim = _open_sim()
    sim.vitals.stamina = DASH_COST - 1
    events = sim.step(_dash_intent())
    assert "dash_refused_stamina" in events
    # Regen still happens on the tick, but nothing was *spent*.
    assert sim.vitals.stamina >= DASH_COST - 1, "stamina was taken for a refused dash"
    assert not sim.player.is_dashing


def test_dash_has_a_cooldown() -> None:
    sim = _open_sim()
    sim.step(_dash_intent())
    for _ in range(DASH_TICKS + 1):
        sim.step(Intent())
    events = sim.step(_dash_intent())
    assert "dash_refused_cooldown" in events

    for _ in range(DASH_COOLDOWN_TICKS + 1):
        sim.step(Intent())
        sim.vitals.stamina = sim.vitals.max_stamina
    events = sim.step(_dash_intent())
    assert "dashed" in events, "the dash never became available again"


def test_dash_grants_invulnerability() -> None:
    """The window must exist after the dash tick, allowing for that tick's countdown."""
    sim = _open_sim()
    sim.step(_dash_intent())
    assert sim.vitals.invulnerable_ticks >= DASH_I_FRAMES_TICKS - 1
    assert sim.vitals.invulnerable_ticks > 0


def test_dash_i_frames_do_not_cancel_a_longer_existing_window() -> None:
    """Dashing must not shorten i-frames the player already has."""
    sim = _open_sim()
    sim.vitals.invulnerable_ticks = 40
    sim.step(_dash_intent())
    # 40 from before, minus the one tick that always counts down.
    assert sim.vitals.invulnerable_ticks == 39


def test_dash_into_a_wall_stops_at_the_wall() -> None:
    """A dash is fast, not a teleport through geometry."""
    sim = Sim()
    sim.place_player_at_tile(17, 9)  # one tile from the right wall
    for _ in range(DASH_TICKS + 2):
        sim.step(_dash_intent())
    assert not sim.world.is_solid_at(sim.player.pos, sim.player.radius)
    assert sim.player.pos.x < 19 * TILE_MILLI


def test_dash_without_direction_uses_facing() -> None:
    """Pressing dash while standing still must still dash, not refuse."""
    from tools.aether_sim.vec import Vec2

    sim = _open_sim()
    sim.player.facing = Vec2(0, -1)
    start_y = sim.player.pos.y
    events = sim.step(Intent(actions=frozenset({"dash"})))
    for _ in range(DASH_TICKS):
        sim.step(Intent())
    assert "dashed" in events
    assert sim.player.pos.y < start_y, "a standing dash did not move the player"


def test_a_busy_dash_reports_itself() -> None:
    sim = _open_sim()
    sim.step(_dash_intent())
    events = sim.step(_dash_intent())
    assert "dash_refused_already_dashing" in events


def test_dash_is_deterministic() -> None:
    def run() -> tuple[int, int]:
        sim = _open_sim()
        sim.step(_dash_intent())
        for _ in range(20):
            sim.step(Intent())
        return (sim.player.pos.x, sim.player.pos.y)

    assert run() == run()
