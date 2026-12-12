"""Phase 7 logic: enemy state machine, telegraph fairness, death."""

from __future__ import annotations

import pytest

from tools.aether_sim.combat import Combatant
from tools.aether_sim.enemy import PROFILES, AiError, AiState, Enemy, EnemyProfile
from tools.aether_sim.vec import MILLI, Vec2
from tools.aether_sim.vitals import Vitals


def _enemy(profile_id: str = "wolf", pos: Vec2 = Vec2(0, 0)) -> Enemy:
    body = Combatant(name=profile_id, vitals=Vitals(), pos=pos, body_id=1)
    return Enemy(profile=PROFILES[profile_id], body=body)


def test_enemy_spots_a_player_inside_sight() -> None:
    enemy = _enemy()
    events = enemy.tick(Vec2(5 * MILLI, 0))
    assert enemy.state is AiState.CHASE
    assert "enemy_spotted_player" in events


def test_enemy_starts_patrolling_when_nothing_happens() -> None:
    enemy = _enemy()
    events: list[str] = []
    for _ in range(70):
        events.extend(enemy.tick(Vec2(100 * MILLI, 0)))
    assert enemy.state is AiState.PATROL
    assert "enemy_patrolling" in events


def test_enemy_never_damages_without_a_telegraph() -> None:
    """The single fairness rule: 'enemy_attack_lands' cannot arrive first."""
    enemy = _enemy()
    events: list[str] = []
    for _ in range(80):
        events.extend(enemy.tick(Vec2(2 * MILLI, 0)))
    attacks = [i for i, e in enumerate(events) if e == "enemy_attack_lands"]
    windups = [i for i, e in enumerate(events) if e == "enemy_winding_up"]
    assert attacks and windups, events
    for attack_index in attacks:
        assert any(w < attack_index for w in windups), "an attack landed before any warning"


def test_telegraph_duration_matches_the_profile() -> None:
    profile = PROFILES["wolf"]
    enemy = _enemy()
    enemy.tick(Vec2(2 * MILLI, 0))  # enters CHASE
    enemy.tick(Vec2(2 * MILLI, 0))  # enters ATTACK, telegraph created
    assert enemy.telegraph is not None
    for _ in range(profile.telegraph_ticks - 1):
        events = enemy.tick(Vec2(2 * MILLI, 0))
        assert "enemy_attack_lands" not in events
    assert "enemy_attack_lands" in enemy.tick(Vec2(2 * MILLI, 0))


def test_enemy_enters_recover_after_attacking() -> None:
    enemy = _enemy()
    while enemy.telegraph is None:
        enemy.tick(Vec2(2 * MILLI, 0))
    while enemy.state is not AiState.RECOVER:
        enemy.tick(Vec2(2 * MILLI, 0))
    assert enemy.cooldown > 0


def test_dead_enemy_reports_death_once_and_stops_thinking() -> None:
    enemy = _enemy()
    enemy.body.vitals.take_damage(999)
    first = enemy.tick(Vec2(0, 0))
    second = enemy.tick(Vec2(0, 0))
    assert "enemy_died" in first
    assert second == []
    assert enemy.state is AiState.DEAD


def test_attack_range_cannot_exceed_sight_range() -> None:
    with pytest.raises(AiError, match="cannot exceed sight"):
        EnemyProfile(
            id="bad", sight_milli=100, attack_range_milli=200, chase_speed_milli=10,
            damage=1, telegraph_ticks=5, attack_cooldown_ticks=5, recover_ticks=5,
        )


def test_zero_telegraph_is_rejected() -> None:
    with pytest.raises(AiError, match="telegraph"):
        EnemyProfile(
            id="bad", sight_milli=200, attack_range_milli=100, chase_speed_milli=10,
            damage=1, telegraph_ticks=0, attack_cooldown_ticks=5, recover_ticks=5,
        )


@pytest.mark.parametrize("profile_id", ["slime", "wolf", "treant"])
def test_every_island1_enemy_satisfies_the_fairness_rule(profile_id: str) -> None:
    enemy = _enemy(profile_id)
    events: list[str] = []
    for _ in range(200):
        events.extend(enemy.tick(Vec2(1 * MILLI, 0)))
    if "enemy_attack_lands" in events:
        first_attack = events.index("enemy_attack_lands")
        assert "enemy_winding_up" in events[:first_attack]


def test_chase_is_deterministic() -> None:
    """Same setup, same movement - an AI that cannot be replayed cannot be tested."""
    def run() -> list[Vec2]:
        enemy = _enemy()
        positions = [enemy.body.pos]
        for _ in range(30):
            enemy.tick(Vec2(20 * MILLI, 7 * MILLI))
            positions.append(enemy.body.pos)
        return positions

    assert run() == run()
