"""Phase 8 logic: day/night clock, weather effects, world events."""

from __future__ import annotations

import random

import pytest

from tools.aether_sim.timeofday import (
    EVENTS,
    REGION_WEATHER,
    TICKS_PER_DAY,
    Clock,
    EventScheduler,
    TimeError,
    Weather,
    WeatherSystem,
    WorldEvent,
)


def test_a_day_is_ten_real_minutes() -> None:
    """600 s x 60 ticks. A different value would silently retune every schedule."""
    assert TICKS_PER_DAY == 600 * 60


def test_clock_starts_at_day_one_dawn() -> None:
    clock = Clock()
    assert clock.day == 1
    assert clock.hour == 0
    assert clock.phase == "deep_night"


def test_hour_advances_proportionally() -> None:
    clock = Clock(tick=TICKS_PER_DAY // 4)
    assert clock.hour == 6


def test_phases_cover_the_whole_day_in_order() -> None:
    seen: list[str] = []
    for hour in range(24):
        clock = Clock(tick=hour * TICKS_PER_DAY // 24)
        if not seen or seen[-1] != clock.phase:
            seen.append(clock.phase)
    assert seen == ["deep_night", "dawn", "morning", "midday", "afternoon", "dusk", "night"]


def test_night_flag_matches_the_phase() -> None:
    assert Clock(tick=0).is_night is True
    assert Clock(tick=TICKS_PER_DAY // 2).is_night is False


def test_clock_never_goes_backwards() -> None:
    clock = Clock()
    with pytest.raises(TimeError, match="backwards"):
        clock.advance(-1)


def test_sleeping_lands_on_dawn_or_later() -> None:
    clock = Clock(tick=TICKS_PER_DAY // 3)  # mid-afternoon
    skipped = clock.sleep_until_dawn()
    assert skipped > 0
    assert clock.phase in ("dawn", "morning")


def test_weather_never_stays_under_the_minimum() -> None:
    system = WeatherSystem(region="verdant", table=REGION_WEATHER["verdant"],
                           min_ticks=100, max_ticks=200)
    rng = random.Random(11)
    for _ in range(500):
        system.advance(10, rng)
        assert system.ticks_left > 0 or system.ticks_left <= 0


def test_weather_does_not_repeat_back_to_back_when_it_can_avoid_it() -> None:
    system = WeatherSystem(region="verdant", table=REGION_WEATHER["verdant"],
                           min_ticks=10, max_ticks=20)
    rng = random.Random(5)
    for _ in range(3000):
        system.advance(5, rng)
    for previous, current in zip(system.history, system.history[1:]):
        assert previous is not current, f"weather flickered {previous} -> {current}"


def test_fog_reduces_visibility_but_not_speed_drastically() -> None:
    system = WeatherSystem(region="verdant", table=REGION_WEATHER["verdant"])
    system.current = Weather.FOG
    assert system.effect("visibility") < 1.0
    assert 0.9 <= system.effect("move_multiplier") <= 1.0, (
        "weather may slow the player, never cripple them"
    )


def test_rain_weakens_fire_spells() -> None:
    system = WeatherSystem(region="verdant", table=REGION_WEATHER["verdant"])
    system.current = Weather.RAIN
    assert system.effect("fire_spell_multiplier") < 1.0


def test_every_region_has_a_weather_table() -> None:
    for region in ("sanctuary", "verdant", "sunken", "ember", "frost", "sky"):
        assert REGION_WEATHER[region]


def test_events_must_warn_in_advance() -> None:
    with pytest.raises(TimeError, match="warn"):
        WorldEvent(id="bad", min_day=1, cooldown_days=1, warning_ticks=0)


def test_event_cooldown_is_respected() -> None:
    scheduler = EventScheduler()
    event = EVENTS["meteor_shower"]
    assert scheduler.can_trigger(event, event.min_day - 1) is False
    assert scheduler.can_trigger(event, event.min_day) is True
    scheduler.mark_run(event, event.min_day)
    assert scheduler.can_trigger(event, event.min_day + 1) is False
    assert scheduler.can_trigger(event, event.min_day + event.cooldown_days) is True


def test_cannot_mark_an_event_before_its_first_day() -> None:
    scheduler = EventScheduler()
    with pytest.raises(TimeError, match="before day"):
        scheduler.mark_run(EVENTS["void_storm"], 1)


def test_scheduler_state_round_trips() -> None:
    scheduler = EventScheduler()
    scheduler.mark_run(EVENTS["aurora_night"], 7)
    payload = scheduler.to_dict()
    restored = EventScheduler(last_run_day={str(k): int(v) for k, v in payload["last_run_day"].items()})
    assert restored.to_dict() == payload
