"""P4-05: sprint is a held movement mode that costs stamina.

`Vitals.tick(sprinting=True)`, `Vitals.can_sprint`, `SPRINT_SPEED_MILLI_PER_SEC` and
`SPRINT_DRAIN_PER_TICK` all existed. `Sim` never passed `sprinting=True`, so the
parameter was dead: the stamina bar only ever moved when the player dashed.

A sprint is different from a dash on purpose: the dash is a burst with a cooldown,
the sprint is a sustained mode that costs a little every tick.
"""

from __future__ import annotations

import pytest

from tools.aether_sim.intent import Intent
from tools.aether_sim.player import (
    BASE_SPEED_MILLI_PER_SEC,
    SPRINT_SPEED_MILLI_PER_SEC,
    speed_per_tick,
)
from tools.aether_sim.sim import Sim
from tools.aether_sim.vitals import SPRINT_DRAIN_PER_TICK, Vitals
from tools.aether_sim.world import TILE_MILLI


def _sprint(dx: int = 1) -> Intent:
    return Intent(move_x=dx, actions=frozenset({"sprint"}))


def _open_sim() -> Sim:
    sim = Sim()
    sim.place_player_at_tile(2, 9)
    return sim


def test_sprint_is_a_known_action() -> None:
    """Unknown actions are a data error, so this would have raised before."""
    assert "sprint" in Intent(actions=frozenset({"sprint"})).actions


def test_sprint_covers_more_ground_than_walking() -> None:
    sprint_sim = _open_sim()
    sprint_start = sprint_sim.player.pos.x
    for _ in range(30):
        sprint_sim.step(_sprint())
    sprinted = sprint_sim.player.pos.x - sprint_start

    walk_sim = _open_sim()
    walk_start = walk_sim.player.pos.x
    for _ in range(30):
        walk_sim.step(Intent(move_x=1))
    walked = walk_sim.player.pos.x - walk_start

    assert sprinted > walked, f"sprint {sprinted} did not beat walk {walked}"
    # 150% target speed; allow rounding slack but not a different multiplier.
    ratio = sprinted / walked
    assert 1.3 <= ratio <= 1.7, f"sprint speed ratio was {ratio:.2f}, expected ~1.5"


def test_sprint_drains_stamina_every_tick() -> None:
    sim = _open_sim()
    before = sim.vitals.stamina
    for _ in range(20):
        sim.step(_sprint())
    spent = before - sim.vitals.stamina
    assert spent >= 20 * SPRINT_DRAIN_PER_TICK, f"only {spent} stamina for 20 sprint ticks"


def test_walking_does_not_drain_stamina() -> None:
    sim = _open_sim()
    before = sim.vitals.stamina
    for _ in range(20):
        sim.step(Intent(move_x=1))
    assert sim.vitals.stamina == before


def test_sprint_refused_when_standing_still() -> None:
    """Sprinting on the spot would drain stamina for nothing."""
    sim = _open_sim()
    before = sim.vitals.stamina
    events = sim.step(Intent(actions=frozenset({"sprint"})))
    assert "sprint_refused_standing_still" in events
    assert sim.vitals.stamina == before
    assert not sim.player.is_sprinting


def test_sprint_refused_without_stamina() -> None:
    sim = _open_sim()
    sim.vitals.stamina = 0
    events = sim.step(_sprint())
    assert "sprint_refused_stamina" in events
    assert not sim.player.is_sprinting


def test_sprint_refused_while_dashing() -> None:
    """A dash is already faster; stacking them would be a free speed exploit."""
    sim = _open_sim()
    sim.step(Intent(move_x=1, actions=frozenset({"dash"})))
    events = sim.step(_sprint())
    assert "sprint_refused_dashing" in events


def test_stamina_regenerates_when_not_sprinting() -> None:
    sim = _open_sim()
    sim.vitals.stamina = 500
    for _ in range(50):
        sim.step(Intent())
    assert sim.vitals.stamina > 500, "stamina never regenerated in an empty room"


def test_stamina_regen_works_with_no_enemies_present() -> None:
    """Vitals used to tick only inside the enemy loop, freezing the bar in a safe room."""
    sim = Sim()  # no enemies at all
    sim.vitals.stamina = 400
    sim.step(Intent())
    assert sim.vitals.stamina > 400


def test_player_cannot_sprint_forever() -> None:
    sim = _open_sim()
    sim.vitals.max_stamina = 100
    sim.vitals.stamina = 100
    for _ in range(300):
        sim.step(_sprint())
    assert sim.vitals.stamina < 100, "unlimited sprint makes stamina decorative"


def test_sprint_state_clears_when_the_key_is_released() -> None:
    sim = _open_sim()
    sim.step(_sprint())
    assert sim.player.is_sprinting
    sim.step(Intent(move_x=1))
    assert not sim.player.is_sprinting


def test_sprint_is_deterministic() -> None:
    def run() -> tuple[int, int, int]:
        sim = _open_sim()
        for _ in range(40):
            sim.step(_sprint())
        return (sim.player.pos.x, sim.vitals.stamina, sim.tick)

    assert run() == run()


def test_sprint_speed_constant_matches_the_target() -> None:
    assert SPRINT_SPEED_MILLI_PER_SEC > BASE_SPEED_MILLI_PER_SEC
    assert speed_per_tick(SPRINT_SPEED_MILLI_PER_SEC) > speed_per_tick(BASE_SPEED_MILLI_PER_SEC)
