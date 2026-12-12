"""Phase 7: the Forest Guardian fight - phases, fairness, single defeat flag."""

from __future__ import annotations

import pytest

from tools.aether_sim.boss import (
    PHASE_CHANGE_AT,
    BossError,
    BossFight,
    BossPhase,
    Pattern,
    apply_damage,
)
from tools.aether_sim.combat import Combatant
from tools.aether_sim.vec import MILLI, Vec2
from tools.aether_sim.vitals import Vitals
from tools.aether_sim.world import TILE_MILLI

CENTER = Vec2(10 * TILE_MILLI, 10 * TILE_MILLI)


def _fight(health: int = 200) -> BossFight:
    vitals = Vitals(max_health=health, health=health)
    body = Combatant(name="forest_guardian", vitals=vitals, pos=CENTER, body_id=99)
    return BossFight(body=body, arena_center=CENTER)


def test_tick_before_begin_is_an_error() -> None:
    with pytest.raises(BossError, match="before begin"):
        _fight().tick(CENTER)


def test_begin_locks_the_arena_once() -> None:
    fight = _fight()
    fight.begin()
    assert fight.arena_locked is True
    assert fight.phase is BossPhase.ROOTS
    fight.begin()  # idempotent
    assert fight.events == ["boss_arena_locked", "boss_fight_started"]


def test_every_attack_is_telegraphed_before_it_lands() -> None:
    fight = _fight()
    fight.begin()
    events: list[str] = []
    for _ in range(160):
        events.extend(fight.tick(CENTER + Vec2(2 * TILE_MILLI, 0)))

    attacks = [i for i, e in enumerate(events) if e.startswith("boss_attack_")]
    telegraphs = [i for i, e in enumerate(events) if e.startswith("boss_telegraph_")]
    assert attacks, "the boss never attacked in 160 ticks"
    for attack in attacks:
        assert any(t < attack for t in telegraphs), "an attack landed with no warning"


def test_phase_two_triggers_at_half_health_and_changes_the_cycle() -> None:
    fight = _fight(health=200)
    fight.begin()
    assert fight.phase is BossPhase.ROOTS

    fight.body.vitals.health = 100  # exactly 50%
    events = fight.tick(CENTER)
    assert fight.phase is BossPhase.STORM
    assert "boss_phase_two" in events
    assert "boss_shows_intent" in events, "the guardian must show intent, not just speed up"


def test_phase_two_unlocks_the_third_pattern() -> None:
    fight = _fight(health=200)
    fight.begin()
    fight.body.vitals.health = 90
    fight.tick(CENTER)

    seen: set[str] = set()
    for _ in range(200):
        for event in fight.tick(CENTER):
            if event.startswith("boss_telegraph_"):
                seen.add(event)
    assert "boss_telegraph_bank_claim" in seen, "phase two patterns must actually be used"


def test_defeat_flag_is_written_exactly_once() -> None:
    fight = _fight(health=40)
    fight.begin()
    fight.body.vitals.take_damage(999)
    first = fight.tick(CENTER)
    second = fight.tick(CENTER)
    assert "boss_defeated" in first
    assert fight.defeated is True
    assert second == [], "a dead boss must not keep emitting events"
    assert fight.arena_locked is False


def test_cannot_begin_after_defeat() -> None:
    fight = _fight(health=10)
    fight.begin()
    fight.body.vitals.take_damage(999)
    fight.tick(CENTER)
    with pytest.raises(BossError, match="defeated"):
        fight.begin()


def test_no_damage_until_killed_does_not_set_the_flag() -> None:
    fight = _fight(health=200)
    fight.begin()
    apply_damage(fight, 50)
    assert fight.defeated is False, "the defeat flag must only exist after a real kill"


def test_player_leaving_the_arena_is_reported() -> None:
    fight = _fight()
    fight.begin()
    far = CENTER + Vec2(50 * TILE_MILLI, 0)
    events = fight.tick(far)
    assert "player_outside_arena" in events


def test_fight_is_replayable() -> None:
    """Same inputs, same events - otherwise the fight cannot be tested or validated."""
    def run() -> list[str]:
        fight = _fight(health=200)
        fight.begin()
        log: list[str] = []
        for i in range(200):
            if i == 60:
                fight.body.vitals.health = 100
            log.extend(fight.tick(CENTER + Vec2((i % 5) * TILE_MILLI, 0)))
        return log

    assert run() == run()


def test_bad_configuration_is_rejected() -> None:
    body = Combatant(name="x", vitals=Vitals(), pos=CENTER, body_id=1)
    with pytest.raises(BossError, match="arena radius"):
        BossFight(body=body, arena_center=CENTER, arena_radius=0)
    with pytest.raises(BossError, match="positive"):
        apply_damage(_fight(), 0)
