"""C0 - determinism. Same seed and inputs must give identical state."""

from __future__ import annotations

from tools.aether_sim.intent import Intent
from tools.aether_sim.sim import Sim


SCRIPT: list[Intent] = [
    Intent(move_x=1),
    Intent(move_x=1, move_y=1),
    Intent(move_y=1),
    Intent(move_x=-1),
    Intent(move_x=-1, move_y=-1),
    Intent(move_y=-1),
]


def run(script: list[Intent]) -> tuple[int, int, str]:
    sim = Sim()
    for intent in script:
        sim.step(intent)
    return (sim.player.pos.x, sim.player.pos.y, sim.trace_hash())


def test_same_script_same_state() -> None:
    assert run(SCRIPT) == run(SCRIPT)


def test_simulation_has_no_wall_clock_dependency() -> None:
    """Two runs separated in real time must be identical (C0)."""
    import time

    first = run(SCRIPT)
    time.sleep(0.05)
    second = run(SCRIPT)
    assert first == second


def test_tick_count_matches_script_length() -> None:
    sim = Sim()
    for intent in SCRIPT:
        sim.step(intent)
    assert sim.tick == len(SCRIPT)
    assert sim.elapsed_seconds == 0


def test_diagonal_is_not_faster_than_axis() -> None:
    """C0/feel: a diagonal step must not travel sqrt(2) times an axis step."""
    axis = Sim()
    diag = Sim()
    axis.step(Intent(move_x=1))
    diag.step(Intent(move_x=1, move_y=1))

    axis_dist_sq = (axis.player.pos.x - 40_000) ** 2
    diag_dist_sq = (diag.player.pos.x - 40_000) ** 2 + (diag.player.pos.y - 40_000) ** 2
    # Allow 1 milli-unit of integer rounding per axis.
    assert diag_dist_sq <= axis_dist_sq + 2_000


def test_axis_input_does_not_move_the_other_axis() -> None:
    """A horizontal input must never change Y."""
    sim = Sim()
    start_y = sim.player.pos.y
    sim.step(Intent(move_x=-1, move_y=0))
    assert sim.player.pos.y == start_y
