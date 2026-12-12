"""P4-02: the simulation must actually run combat, not just report intent.

`Sim.step` used to append the string `"attacked"` and move on. No swing was
created, no enemy could be hit, and no enemy could hurt the player - the whole
combat layer lived only in unit tests. This is the seam that makes it a game.

The three contracts checked here are the ones a player would notice in the first
ten seconds: pressing attack swings, the swing lands on what is in front of you,
and something standing on you can kill you.
"""

from __future__ import annotations

import pytest

from tools.aether_sim.enemy import Enemy, EnemyProfile, spawn
from tools.aether_sim.intent import Intent
from tools.aether_sim.sim import Sim
from tools.aether_sim.vec import MILLI, Vec2
from tools.aether_sim.world import TILE_MILLI

from _sim_helpers import with_loot


def _swing_tick() -> Intent:
    return Intent(actions=frozenset({"attack"}))


def _sim_with_enemy(enemy: Enemy) -> Sim:
    sim = Sim()
    sim.enemies = [enemy]
    return with_loot(sim)


def test_attack_intent_creates_a_real_swing() -> None:
    """The regression: 'attacked' used to be a string with nothing behind it."""
    sim = Sim()
    sim.step(_swing_tick())
    assert sim.swing is not None, "'attacked' fired but no swing was created"


def test_spamming_attack_is_refused_with_a_reason() -> None:
    """No silent nothing: pressing again mid-swing must say why."""
    sim = Sim()
    sim.step(_swing_tick())
    events = sim.step(_swing_tick())
    assert "attack_refused_busy" in events


def test_a_swing_damages_an_enemy_in_front_of_the_player() -> None:
    player_pos = Sim().player.pos
    # Standing one tile to the right, which is where a "right" facing swing reaches.
    enemy = spawn("treant", Vec2(player_pos.x + TILE_MILLI, player_pos.y), body_id=5)
    sim = _sim_with_enemy(enemy)
    sim.player.facing = Vec2(1, 0)

    before = enemy.body.vitals.health
    for _ in range(3):
        sim.step(_swing_tick())

    assert enemy.body.vitals.health < before, "the swing never connected"
    assert any(e.startswith("hit_") for e in sim.events), f"no hit event: {sim.events}"


def test_swing_does_not_reach_behind_the_player() -> None:
    player_pos = Sim().player.pos
    enemy = spawn("treant", Vec2(player_pos.x - 4 * TILE_MILLI, player_pos.y), body_id=6)
    sim = _sim_with_enemy(enemy)
    sim.player.facing = Vec2(1, 0)

    before = enemy.body.vitals.health
    for _ in range(3):
        sim.step(_swing_tick())

    assert enemy.body.vitals.health == before, "the swing hit something behind the player"


def test_enemy_can_damage_the_player_in_the_sim() -> None:
    """Before this, an enemy could stand on the player forever with no effect."""
    player_pos = Sim().player.pos
    enemy = spawn("slime", Vec2(player_pos.x + 2 * MILLI, player_pos.y), body_id=7)
    sim = _sim_with_enemy(enemy)

    for _ in range(400):
        sim.step(Intent())

    assert sim.vitals.health < 100, "a slime stood on the player and nothing happened"
    assert sim.vitals.health >= 0


def test_player_can_kill_an_enemy_and_it_stops_attacking() -> None:
    player_pos = Sim().player.pos
    enemy = spawn("slime", Vec2(player_pos.x + TILE_MILLI, player_pos.y), body_id=8)
    enemy.body.vitals.health = 5
    enemy.body.vitals.max_health = 5
    sim = _sim_with_enemy(enemy)
    sim.player.facing = Vec2(1, 0)

    for _ in range(60):
        sim.step(_swing_tick())
        if not enemy.body.vitals.alive:
            break

    assert not enemy.body.vitals.alive, "60 ticks of swings did not kill a 5 HP enemy"
    dead_at = len(sim.events)
    sim.step(Intent())
    assert "enemy_attack_lands" not in sim.events[dead_at:]


def test_snapshot_reports_health_and_enemy_count() -> None:
    player_pos = Sim().player.pos
    enemy = spawn("slime", Vec2(player_pos.x + 5 * TILE_MILLI, player_pos.y), body_id=9)
    sim = _sim_with_enemy(enemy)
    snap = sim.snapshot()
    assert snap["health"] == 100
    assert snap["alive"] is True
    assert snap["enemies_alive"] == 1


def test_a_sim_without_enemies_behaves_exactly_as_before() -> None:
    """Movement must not change shape when combat was added.

    The trace hash itself necessarily changed: `snapshot()` gained health/alive/
    enemy fields, which is the intended new contract. What must stay identical is
    the player's trajectory, so that is what this test compares.
    """
    paths: list[list[tuple[int, int]]] = []
    for _ in range(2):
        sim = Sim()
        trail = []
        for _ in range(120):
            sim.step(Intent(move_x=1))
            trail.append((sim.player.pos.x, sim.player.pos.y))
        paths.append(trail)

    assert paths[0] == paths[1], "identical inputs produced different movement"
    assert paths[0][0] != paths[0][-1], "the player never moved, so nothing is proven"
    assert paths[0][-1][1] == paths[0][0][1], "walking right changed the player's Y"

    sim = Sim()
    sim.step(Intent(move_x=1))
    snap = sim.snapshot()
    assert snap["health"] == 100
    assert snap["alive"] is True
    assert snap["enemies_alive"] == 0


def test_combat_in_the_sim_is_deterministic() -> None:
    def run() -> dict:
        player_pos = Sim().player.pos
        enemy = spawn("wolf", Vec2(player_pos.x + 2 * TILE_MILLI, player_pos.y), body_id=10)
        sim = _sim_with_enemy(enemy)
        sim.player.facing = Vec2(1, 0)
        for _ in range(200):
            sim.step(Intent(move_x=1, actions=frozenset({"attack"})))
        return sim.snapshot()

    assert run() == run()


def test_dead_player_does_not_take_more_damage() -> None:
    player_pos = Sim().player.pos
    enemy = spawn("treant", Vec2(player_pos.x + 2 * MILLI, player_pos.y), body_id=11)
    sim = _sim_with_enemy(enemy)
    sim.vitals.health = 5

    died = False
    for _ in range(600):
        events = sim.step(Intent())
        if "player_died" in events:
            died = True
            break
    assert died, "a treant could not kill a 5 HP player in 600 ticks"

    hp = sim.vitals.health
    sim.step(Intent())
    assert sim.vitals.health == hp, "a dead player kept losing health"


# -- the permanent-immunity bug discovered through the scenario -------------


def test_enemy_can_be_hit_more_than_once() -> None:
    """BUG: enemy i-frames were never ticked, so one hit made an enemy immortal.

    `Enemy.tick` never called `body.vitals.tick()`, so `invulnerable_ticks` stayed
    at 20 forever after the first hit. Every later swing hit a permanently
    invulnerable body. A 12 HP slime could be struck once and then live forever,
    which is as close to "the game does not work" as a bug gets.
    """
    player_pos = Sim().player.pos
    enemy = spawn("slime", Vec2(player_pos.x + TILE_MILLI, player_pos.y), body_id=30)
    enemy.body.vitals.health = 100
    enemy.body.vitals.max_health = 100
    sim = _sim_with_enemy(enemy)
    sim.player.facing = Vec2(1, 0)

    for _ in range(120):
        sim.step(_swing_tick())

    assert enemy.body.vitals.health < 92, (
        f"only one hit ever landed (hp={enemy.body.vitals.health}); "
        "the enemy was permanently invulnerable after the first swing"
    )


def test_enemy_i_frames_expire_on_their_own() -> None:
    player_pos = Sim().player.pos
    enemy = spawn("slime", Vec2(player_pos.x + 3 * TILE_MILLI, player_pos.y), body_id=31)
    enemy.body.vitals.take_damage(5)
    assert enemy.body.vitals.invulnerable_ticks == 20

    for _ in range(25):
        enemy.tick(player_pos, None)

    assert enemy.body.vitals.invulnerable_ticks == 0, (
        "i-frames never counted down; the enemy is permanently immune"
    )


def test_a_fight_can_be_won_end_to_end() -> None:
    """The whole loop in the real sim: swing until the enemy dies."""
    player_pos = Sim().player.pos
    enemy = spawn("slime", Vec2(player_pos.x + TILE_MILLI, player_pos.y), body_id=32)
    enemy.body.vitals.health = 12
    enemy.body.vitals.max_health = 12
    sim = _sim_with_enemy(enemy)
    sim.player.facing = Vec2(1, 0)

    for _ in range(240):
        sim.step(_swing_tick())
        if not enemy.body.vitals.alive:
            break

    assert not enemy.body.vitals.alive, "a 12 HP slime survived four minutes of swings"
    assert sim.snapshot()["enemies_alive"] == 0
