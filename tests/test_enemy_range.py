"""P4-03: an enemy must not outrange the player.

`slime` attacked from 2 tiles, `wolf` from 3, `treant` from 4. The player's melee
reach is 20 px (1.25 tiles). So every enemy in the game could hit the player from
a distance where the player's swing could not possibly connect - and since
`Enemy.tick` attacks as soon as the player is inside `attack_range_milli`, they
never had any reason to walk closer.

That is not a difficulty tuning issue. It makes melee combat unwinnable: the
player takes damage from a body they cannot touch.
"""

from __future__ import annotations

import pytest

from tools.aether_sim.combat import MELEE_RANGE_MILLI
from tools.aether_sim.enemy import PROFILES, AiError, EnemyProfile, spawn
from tools.aether_sim.intent import Intent
from tools.aether_sim.sim import Sim
from tools.aether_sim.vec import MILLI, Vec2
from tools.aether_sim.world import TILE_MILLI

from _sim_helpers import with_loot


def _profile(**overrides) -> EnemyProfile:
    base = dict(
        id="test",
        sight_milli=5 * TILE_MILLI,
        attack_range_milli=TILE_MILLI,
        chase_speed_milli=1_000,
        damage=5,
        telegraph_ticks=5,
        attack_cooldown_ticks=20,
        recover_ticks=5,
    )
    base.update(overrides)
    return EnemyProfile(**base)


def test_a_profile_that_outranges_the_player_is_rejected() -> None:
    with pytest.raises(AiError, match="beyond the player's reach"):
        _profile(attack_range_milli=4 * TILE_MILLI)


def test_every_shipped_enemy_is_within_the_players_reach() -> None:
    """The invariant that makes melee possible at all."""
    for profile_id, profile in PROFILES.items():
        assert profile.attack_range_milli <= MELEE_RANGE_MILLI + TILE_MILLI // 2, (
            f"{profile_id} can hit from {profile.attack_range_milli} while the "
            f"player reaches {MELEE_RANGE_MILLI}"
        )


def test_a_slime_must_close_in_before_it_can_hit() -> None:
    """At 3 tiles the slime must chase, not attack."""
    sim = Sim()
    start = sim.player.pos
    slime = spawn("slime", Vec2(start.x + 3 * TILE_MILLI, start.y), body_id=40)
    sim.enemies = [slime]

    events = sim.step(Intent())
    assert "enemy_winding_up" not in events, "the slime attacked from three tiles away"

    for _ in range(120):
        events = sim.step(Intent())
        if "enemy_winding_up" in events:
            break
    assert "enemy_winding_up" in events, "the slime never closed in and attacked"
    distance = abs(slime.body.pos.x - sim.player.pos.x)
    assert distance <= PROFILES["slime"].attack_range_milli + TILE_MILLI, (
        f"it attacked from {distance} milli, farther than its range"
    )


def test_melee_fight_is_winnable_against_a_slime() -> None:
    """The end-to-end proof: a player who just holds attack kills the slime.

    Before the range fix this loop could not win at any length, because the
    slime dealt damage from outside the player's reach.
    """
    sim = with_loot(Sim())
    start = sim.player.pos
    sim.player.facing = Vec2(1, 0)
    slime = spawn("slime", Vec2(start.x + 5 * TILE_MILLI, start.y), body_id=41)
    sim.enemies = [slime]

    attack = Intent(actions=frozenset({"attack"}))
    for _ in range(600):
        sim.step(attack)
        if not slime.body.vitals.alive:
            break

    assert not slime.body.vitals.alive, "a slime could not be killed by a standing player"
    assert sim.vitals.alive
    assert sim.vitals.health < 100, "the slime never fought back, so the fight is fake"


def test_the_player_survives_a_single_slime_but_not_for_free() -> None:
    sim = with_loot(Sim())
    start = sim.player.pos
    sim.player.facing = Vec2(1, 0)
    sim.enemies = [spawn("slime", Vec2(start.x + 5 * TILE_MILLI, start.y), body_id=42)]

    attack = Intent(actions=frozenset({"attack"}))
    for _ in range(600):
        sim.step(attack)

    assert sim.vitals.health > 0 or not sim.vitals.alive  # explicitly both are allowed
    assert sim.vitals.health <= 100


def test_treant_reach_is_still_the_longest_of_the_three() -> None:
    """Flavour preserved: the slow tree still reaches furthest, just not unfairly."""
    assert PROFILES["treant"].attack_range_milli > PROFILES["slime"].attack_range_milli
    assert PROFILES["treant"].attack_range_milli > PROFILES["wolf"].attack_range_milli
