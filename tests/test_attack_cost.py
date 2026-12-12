"""P4-08: a swing costs time and stamina.

Attacking was free and unlimited. The only brake was the 13-tick swing animation,
and holding the button produced **5 swings per second** — one more than the 13-tick
timeline allows, because a new swing could start on the tick another finished.
Stamina was a movement-only resource, which turns every fight into "hold attack and
walk forward".
"""

from __future__ import annotations

from collections import Counter

from tools.aether_sim.intent import Intent
from tools.aether_sim.player import TICK_RATE
from tools.aether_sim.sim import Sim
from tools.aether_sim.vitals import (
    ATTACK_COOLDOWN_TICKS,
    ATTACK_COST,
    DASH_COST,
    STAMINA_REGEN_PER_TICK,
    Vitals,
)

ATTACK = Intent(actions=frozenset({"attack"}))


def _sim() -> Sim:
    sim = Sim()
    sim.place_player_at_tile(9, 5)
    return sim


def _swings_in(sim: Sim, ticks: int) -> tuple[int, Counter]:
    starts = 0
    refusals: Counter = Counter()
    for _ in range(ticks):
        events = sim.step(ATTACK)
        if "attacked" in events:
            starts += 1
        refusals.update(e for e in events if e.startswith("attack_refused"))
    return starts, refusals


# -- constants --------------------------------------------------------------


def test_attack_cost_is_cheap_enough_to_fight_and_dear_enough_to_matter() -> None:
    """A player must be able to fight several swings and still be able to dash."""
    swings = Vitals().max_stamina // ATTACK_COST
    assert swings >= 8, f"only {swings} swings on a full bar: stamina is too expensive"
    assert ATTACK_COST < DASH_COST, "a swing should cost less than a dash"


def test_attacking_costs_more_than_the_regen_during_its_cycle() -> None:
    """Otherwise stamina never runs out from attacking, and the cost is decoration."""
    from tools.aether_sim.combat import (
        MELEE_ACTIVE_TICKS,
        MELEE_RECOVERY_TICKS,
        MELEE_WINDUP_TICKS,
    )

    cycle = MELEE_WINDUP_TICKS + MELEE_ACTIVE_TICKS + MELEE_RECOVERY_TICKS + ATTACK_COOLDOWN_TICKS
    regen = cycle * STAMINA_REGEN_PER_TICK
    assert ATTACK_COST > regen, (
        f"a swing costs {ATTACK_COST} but regenerates {regen} during its {cycle}-tick cycle"
    )


# -- behaviour --------------------------------------------------------------


def test_holding_attack_settles_at_three_swings_per_second() -> None:
    """The measured bug: 5 swings per second, and it was unbounded over time.

    The cycle is swing (13) + cooldown (8) = 21 ticks, which is 2.86 swings per
    second; the player fits one more because the first swing starts on tick 0.
    Measured over 1, 2, 5 and 10 seconds: 3.00, 3.00, 3.00, 2.90 per second.

    A *rate* assertion, not a timing one - meant to catch "idle attacking got faster
    again", not to pin individual ticks.
    """
    sim = _sim()
    starts, _ = _swings_in(sim, TICK_RATE)

    assert starts == 3, f"{starts} swings in the first second; expected 3"
    assert starts < 5, "the pre-cooldown behaviour is back"


def test_the_attack_rate_does_not_grow_over_time() -> None:
    """The real defect was that there was no rate limit at all."""
    short = _sim()
    long = _sim()

    one_second, _ = _swings_in(short, TICK_RATE)
    ten_seconds, _ = _swings_in(long, TICK_RATE * 10)

    assert ten_seconds <= one_second * 10, "the rate is not bounded"


def test_a_swing_spends_stamina() -> None:
    sim = _sim()
    before = sim.vitals.stamina

    sim.step(ATTACK)

    # One tick of regen happens in the same step, so compare against the net change.
    spent = before - sim.vitals.stamina
    assert spent >= ATTACK_COST - STAMINA_REGEN_PER_TICK, f"a swing cost {spent} stamina"


def test_attacking_with_no_stamina_is_refused_with_a_reason() -> None:
    """Silence is the worst refusal: the player presses a button and nothing happens."""
    sim = _sim()
    sim.vitals.stamina = 0

    events = sim.step(ATTACK)

    assert "attacked" not in events
    assert "attack_refused_stamina" in events


def test_the_mid_swing_refusal_wins_over_the_cooldown_refusal() -> None:
    """The most specific reason should be the one reported."""
    sim = _sim()
    sim.step(ATTACK)  # start a swing

    events = sim.step(ATTACK)

    assert "attack_refused_busy" in events
    assert "attack_refused_cooldown" not in events


def test_the_cooldown_starts_when_the_swing_ends() -> None:
    from tools.aether_sim.combat import (
        MELEE_ACTIVE_TICKS,
        MELEE_RECOVERY_TICKS,
        MELEE_WINDUP_TICKS,
    )

    sim = _sim()
    sim.step(ATTACK)
    swing_ticks = MELEE_WINDUP_TICKS + MELEE_ACTIVE_TICKS + MELEE_RECOVERY_TICKS
    for _ in range(swing_ticks + 1):
        sim.step(Intent())

    assert sim.attack_cooldown > 0, "the swing ended without starting a recovery clock"
    assert sim.attack_cooldown <= ATTACK_COOLDOWN_TICKS


def test_the_player_can_fight_again_after_the_cooldown() -> None:
    sim = _sim()
    sim.step(ATTACK)
    for _ in range(80):
        sim.step(Intent())

    starts, _ = _swings_in(sim, 1)

    assert starts == 1, "the player could not attack again after waiting"


def test_sustained_attacking_drains_stamina() -> None:
    """Repeated swinging must trend downward, not settle at full."""
    sim = _sim()
    _swings_in(sim, TICK_RATE * 5)

    assert sim.vitals.stamina < sim.vitals.max_stamina, "attacking costs nothing over time"


def test_a_refused_swing_costs_nothing() -> None:
    """A refusal that still spent stamina would be the worst of both."""
    sim = _sim()
    sim.vitals.stamina = 0
    before = sim.vitals.stamina

    sim.step(ATTACK)

    assert sim.vitals.stamina >= before, "a refused swing drained the bar"
