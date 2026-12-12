"""Animation state decisions are testable without drawing anything."""

from __future__ import annotations

import pytest

from tools.aether_sim.animation import (
    CLIPS,
    AnimState,
    AnimationError,
    direction_from_facing,
)
from tools.aether_sim.vec import Vec2


@pytest.mark.parametrize(
    ("facing", "expected"),
    [
        (Vec2(0, 1), "down"),
        (Vec2(1, 0), "right"),
        (Vec2(-1, 0), "left"),
        (Vec2(0, -1), "up"),
        (Vec2(1, 1), "right"),   # diagonals prefer the horizontal row
        (Vec2(-1, -1), "left"),
        (Vec2(0, 0), "down"),    # no facing defaults to down, never to None
    ],
)
def test_direction_selection(facing: Vec2, expected: str) -> None:
    assert direction_from_facing(facing) == expected


def test_every_direction_has_idle_and_walk_clips() -> None:
    for direction in ("down", "left", "right", "up"):
        assert f"idle_{direction}" in CLIPS
        assert f"walk_{direction}" in CLIPS


def test_unknown_clip_is_rejected() -> None:
    with pytest.raises(AnimationError, match="unknown clip"):
        AnimState().play("fly_up")


def test_zero_dt_is_rejected() -> None:
    """A zero delta means someone used frame counting instead of time."""
    with pytest.raises(AnimationError, match="dt must be positive"):
        AnimState().update(0.0, moving=True, facing=Vec2(1, 0))


def test_walking_starts_the_walk_clip_and_cycles_frames() -> None:
    state = AnimState()
    frames: set[int] = set()
    for _ in range(40):
        state.update(1.0 / 60.0, moving=True, facing=Vec2(1, 0))
        frames.add(state.frame)
    assert state.clip == "walk_right"
    assert frames == {0, 1, 2, 3}, f"walk cycle must reach all four frames, saw {frames}"


def test_stopping_returns_to_idle_and_resets_frame() -> None:
    state = AnimState()
    for _ in range(20):
        state.update(1.0 / 60.0, moving=True, facing=Vec2(0, -1))
    state.update(1.0 / 60.0, moving=False, facing=Vec2(0, -1))
    assert state.clip == "idle_up"
    assert state.frame == 0


def test_changing_direction_restarts_the_cycle() -> None:
    state = AnimState()
    for _ in range(20):
        state.update(1.0 / 60.0, moving=True, facing=Vec2(1, 0))
    state.update(1.0 / 60.0, moving=True, facing=Vec2(0, 1))
    assert state.clip == "walk_down"
    assert state.frame == 0


def test_simulation_reports_animation_state() -> None:
    """The view layer reads animation from the snapshot, it does not decide it."""
    from tools.aether_sim.intent import Intent
    from tools.aether_sim.sim import Sim

    sim = Sim()
    for _ in range(10):
        sim.step(Intent(move_x=1))
    snapshot = sim.snapshot()
    assert snapshot["anim"]["clip"] == "walk_right"

    for _ in range(2):
        sim.step(Intent())
    assert sim.snapshot()["anim"]["clip"] == "idle_right"
