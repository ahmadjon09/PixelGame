"""Phase 3 logic: health, stamina, i-frames, death."""

from __future__ import annotations

import pytest

from tools.aether_sim.vitals import (
    DASH_COST,
    I_FRAMES_TICKS,
    Vitals,
    VitalsError,
    scaled_fraction,
)


def test_damage_reduces_health_and_reports_event() -> None:
    v = Vitals()
    lost = v.take_damage(30)
    assert lost == 30
    assert v.health == 70
    assert "damaged" in v.events


def test_invulnerability_window_blocks_followup_hits() -> None:
    v = Vitals()
    v.take_damage(10)
    for _ in range(I_FRAMES_TICKS):
        assert v.take_damage(10) == 0
        assert "damage_ignored_iframes" in v.events
        v.tick()
    assert v.take_damage(10) == 10, "damage must land again once i-frames expire"


def test_health_never_goes_negative_and_marks_death_once() -> None:
    v = Vitals()
    v.take_damage(999)
    assert v.health == 0
    assert v.alive is False
    assert "died" in v.events
    assert v.take_damage(10) == 0
    assert "damage_ignored_dead" in v.events


def test_healing_cannot_exceed_maximum() -> None:
    v = Vitals(health=90)
    assert v.heal(50) == 10
    assert v.health == 100


def test_healing_a_dead_player_is_an_error() -> None:
    v = Vitals()
    v.take_damage(999)
    with pytest.raises(VitalsError, match="dead player"):
        v.heal(10)


def test_negative_damage_is_rejected() -> None:
    with pytest.raises(VitalsError, match="negative"):
        Vitals().take_damage(-5)


def test_stamina_spend_fails_when_insufficient() -> None:
    v = Vitals(stamina=100)
    assert v.spend_stamina(DASH_COST) is False
    assert v.stamina == 100
    assert "stamina_empty" in v.events


def test_stamina_regenerates_and_clamps() -> None:
    v = Vitals(stamina=0)
    for _ in range(1000):
        v.tick()
    assert v.stamina == v.max_stamina


def test_sprinting_drains_stamina_and_stops_when_empty() -> None:
    v = Vitals(stamina=5)
    for _ in range(5):
        v.tick(sprinting=True)
    assert v.stamina == 0
    assert v.can_sprint is False


def test_dead_player_does_not_regenerate() -> None:
    v = Vitals(stamina=500)
    v.take_damage(999)
    stamina_before = v.stamina
    for _ in range(50):
        v.tick()
    assert v.stamina == stamina_before


def test_scaled_fraction_is_integer_percentage() -> None:
    assert scaled_fraction(50, 100) == 50
    assert scaled_fraction(1, 3) == 33
    assert scaled_fraction(0, 100) == 0
    with pytest.raises(VitalsError, match="positive"):
        scaled_fraction(1, 0)
