"""Phase 4 logic: melee timeline, arc hit detection, telegraphs."""

from __future__ import annotations

import pytest

from tools.aether_sim.combat import (
    MELEE_ACTIVE_TICKS,
    MELEE_WINDUP_TICKS,
    AttackPhase,
    CombatError,
    Combatant,
    MeleeAttack,
    Telegraph,
    resolve_melee,
    spell_cost_check,
)
from tools.aether_sim.vec import MILLI, Vec2
from tools.aether_sim.vitals import Vitals

ORIGIN = Vec2(0, 0)


def _target(body_id: int = 1, pos: Vec2 = Vec2(10 * MILLI, 0)) -> Combatant:
    return Combatant(name=f"dummy{body_id}", vitals=Vitals(), pos=pos, body_id=body_id)


def _swing(facing: Vec2 = Vec2(1, 0)) -> MeleeAttack:
    return MeleeAttack(facing=facing)


def test_attack_goes_through_windup_before_it_can_hit() -> None:
    attack = _swing()
    assert attack.phase is AttackPhase.WINDUP
    assert not attack.can_hit(ORIGIN, Vec2(10 * MILLI, 0), 0)
    for _ in range(MELEE_WINDUP_TICKS):
        attack.tick()
    assert attack.phase is AttackPhase.ACTIVE
    assert attack.can_hit(ORIGIN, Vec2(10 * MILLI, 0), 0)


def test_active_window_closes_after_its_duration() -> None:
    attack = _swing()
    for _ in range(MELEE_WINDUP_TICKS + MELEE_ACTIVE_TICKS):
        attack.tick()
    assert attack.phase is AttackPhase.RECOVERY
    assert not attack.can_hit(ORIGIN, Vec2(10 * MILLI, 0), 0)


def test_target_behind_the_player_is_not_hit() -> None:
    attack = _swing(Vec2(1, 0))
    for _ in range(MELEE_WINDUP_TICKS):
        attack.tick()
    assert not attack.can_hit(ORIGIN, Vec2(-10 * MILLI, 0), 0)


def test_target_outside_reach_is_not_hit() -> None:
    attack = _swing()
    for _ in range(MELEE_WINDUP_TICKS):
        attack.tick()
    assert not attack.can_hit(ORIGIN, Vec2(60 * MILLI, 0), 0)


def test_target_just_outside_the_arc_is_not_hit() -> None:
    """A 100 degree arc is +/-50 degrees; a target at 80 degrees off-axis must miss."""
    attack = _swing(Vec2(1, 0))
    for _ in range(MELEE_WINDUP_TICKS):
        attack.tick()
    wide = Vec2(int(10 * MILLI * 0.17), int(10 * MILLI * 0.98))  # ~80 degrees
    assert not attack.can_hit(ORIGIN, wide, 0)


def test_one_swing_hits_a_target_once() -> None:
    attack = _swing()
    for _ in range(MELEE_WINDUP_TICKS):
        attack.tick()
    dummy = _target()
    hits_first = resolve_melee(attack, ORIGIN, [dummy])
    hits_second = resolve_melee(attack, ORIGIN, [dummy])
    assert len(hits_first) == 1
    assert hits_second == []
    assert dummy.vitals.health == 100 - attack.damage


def test_swing_can_hit_several_targets() -> None:
    attack = _swing()
    for _ in range(MELEE_WINDUP_TICKS):
        attack.tick()
    a = _target(1, Vec2(8 * MILLI, 2 * MILLI))
    b = _target(2, Vec2(8 * MILLI, -2 * MILLI))
    hits = resolve_melee(attack, ORIGIN, [a, b])
    assert {h.name for h in hits} == {"dummy1", "dummy2"}


def test_dead_targets_are_ignored() -> None:
    attack = _swing()
    for _ in range(MELEE_WINDUP_TICKS):
        attack.tick()
    dummy = _target()
    dummy.vitals.take_damage(999)
    assert resolve_melee(attack, ORIGIN, [dummy]) == []


def test_attack_without_facing_is_rejected() -> None:
    with pytest.raises(CombatError, match="facing"):
        MeleeAttack(facing=Vec2(0, 0))


def test_telegraph_must_warn_at_least_one_tick() -> None:
    """Docs require visible warnings; a zero-tick telegraph is an unfair attack."""
    with pytest.raises(CombatError, match="visible before"):
        Telegraph(ticks_until_active=0, damage=10)


def test_telegraph_fires_exactly_once() -> None:
    telegraph = Telegraph(ticks_until_active=5, damage=10)
    results = [telegraph.tick() for _ in range(7)]
    assert results.count(True) == 1
    assert results.index(True) == 4


def test_spell_cost_rule() -> None:
    assert spell_cost_check(100, 50) is True
    assert spell_cost_check(10, 50) is False
    with pytest.raises(CombatError, match="negative"):
        spell_cost_check(10, -1)
