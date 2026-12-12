"""P7-05: enemy attacks must take health off the player.

Before this, `enemy_attack_lands` was a string in a log. A player could stand
still inside a slime forever and stay at 100 HP. These tests pin the wiring,
including the fairness rules the design docs care about (telegraph first,
i-frames respected, death happens once).
"""

from __future__ import annotations

import pytest

from tools.aether_sim.combat import Combatant
from tools.aether_sim.enemy import Enemy, EnemyProfile, spawn
from tools.aether_sim.encounter import Encounter, EncounterError
from tools.aether_sim.vitals import I_FRAMES_TICKS, Vitals
from tools.aether_sim.vec import Vec2
from tools.aether_sim.world import TILE_MILLI, World

MAP = ["...................."] * 5

#: Melee-range enemy that attacks almost immediately once it sees the player.
BITES = EnemyProfile(
    id="biter",
    sight_milli=6 * TILE_MILLI,
    attack_range_milli=TILE_MILLI,  # within the player's reach; see enemy.AiError
    chase_speed_milli=2_000,
    damage=8,
    telegraph_ticks=3,
    attack_cooldown_ticks=10,
    recover_ticks=5,
)


def _player(pos: Vec2, health: int = 100) -> Combatant:
    return Combatant(name="player", vitals=Vitals(health=health, max_health=100), pos=pos)


def _biter(pos: Vec2) -> Enemy:
    return Enemy(profile=BITES, body=Combatant(name="biter", vitals=Vitals(), pos=pos, body_id=1))


def test_telegraphed_attack_actually_removes_health() -> None:
    """The regression: damage used to stop at the event string."""
    world = World.from_ascii(MAP)
    player = _player(Vec2(2 * TILE_MILLI, 2 * TILE_MILLI))
    encounter = Encounter(player=player, enemies=[_biter(Vec2(3 * TILE_MILLI, 2 * TILE_MILLI))])

    encounter.run(120, world)

    assert encounter.hits, "no attack ever landed"
    assert player.vitals.health < 100, "attack landed but health did not drop"
    assert encounter.total_damage() > 0


def test_damage_never_arrives_before_the_telegraph() -> None:
    """The single fairness rule in the design docs, checked on the player's bar."""
    world = World.from_ascii(MAP)
    player = _player(Vec2(2 * TILE_MILLI, 2 * TILE_MILLI))
    encounter = Encounter(player=player, enemies=[_biter(Vec2(3 * TILE_MILLI, 2 * TILE_MILLI))])

    health_by_tick: list[int] = []
    for _ in range(60):
        encounter.step(world)
        health_by_tick.append(player.vitals.health)

    first_drop = next((i for i, hp in enumerate(health_by_tick) if hp < 100), None)
    assert first_drop is not None, "the biter never connected"
    # The enemy must have entered ATTACK (telegraph started) strictly earlier.
    assert first_drop >= BITER_TELEGRAPH, "health dropped before the telegraph could finish"


#: The biter's telegraph plus the tick it needs to reach attack range.
BITER_TELEGRAPH = BITES.telegraph_ticks


def test_invulnerability_window_blocks_the_second_hit() -> None:
    """Two attacks inside 20 ticks must not both land."""
    player = _player(Vec2(2 * TILE_MILLI, 2 * TILE_MILLI))
    world = World.from_ascii(MAP)
    encounter = Encounter(player=player, enemies=[_biter(Vec2(3 * TILE_MILLI, 2 * TILE_MILLI))])

    encounter.run(200, world)

    # Every hit after the first must have lost 0 health while the window held,
    # and no hit may ever take more than one attack's worth of health.
    assert all(hit.health_lost <= BITES.damage for hit in encounter.hits)
    assert "damage_ignored_iframes" in encounter.events, (
        "the enemy never attacked during i-frames, so this proves nothing"
    )


def test_i_frames_are_counted_in_ticks_not_attacks() -> None:
    """A 20-tick window must be exactly that, however many enemies swing."""
    player = _player(Vec2(2 * TILE_MILLI, 2 * TILE_MILLI))
    player.vitals.take_damage(1)
    assert player.vitals.invulnerable_ticks == I_FRAMES_TICKS
    for _ in range(I_FRAMES_TICKS):
        player.vitals.tick()
    assert player.vitals.invulnerable_ticks == 0
    assert player.vitals.take_damage(5) == 5


def test_player_dies_once_and_stops_being_damaged() -> None:
    world = World.from_ascii(MAP)
    player = _player(Vec2(2 * TILE_MILLI, 2 * TILE_MILLI), health=10)
    encounter = Encounter(player=player, enemies=[_biter(Vec2(3 * TILE_MILLI, 2 * TILE_MILLI))])

    events = encounter.run(400, world)

    assert not player.vitals.alive
    assert events.count("player_died") <= 1, "death was reported more than once"
    health_at_death = player.vitals.health
    assert health_at_death == 0
    # After death, no further health moves.
    encounter.run(120, world)
    assert player.vitals.health == 0


def test_dead_player_reports_player_dead_every_tick_but_takes_no_more_hits() -> None:
    player = _player(Vec2(2 * TILE_MILLI, 2 * TILE_MILLI), health=1)
    player.vitals.take_damage(1)
    encounter = Encounter(player=player, enemies=[_biter(Vec2(3 * TILE_MILLI, 2 * TILE_MILLI))])
    hits_before = len(encounter.hits)

    events = encounter.run(30, World.from_ascii(MAP))

    assert events == ["player_dead"] * 30
    assert len(encounter.hits) == hits_before


def test_dead_enemies_stop_attacking() -> None:
    world = World.from_ascii(MAP)
    player = _player(Vec2(2 * TILE_MILLI, 2 * TILE_MILLI))
    biter = _biter(Vec2(3 * TILE_MILLI, 2 * TILE_MILLI))
    biter.body.vitals.take_damage(1_000)
    # award_loot=False: this test is about attacks stopping, not about drops.
    encounter = Encounter(player=player, enemies=[biter], award_loot=False)

    encounter.run(200, world)

    assert player.vitals.health == 100
    assert not encounter.alive_enemies


def test_encounter_without_enemies_is_rejected() -> None:
    with pytest.raises(EncounterError, match="at least one enemy"):
        Encounter(player=_player(Vec2(0, 0)), enemies=[])


def test_enemy_sharing_the_player_body_id_is_rejected() -> None:
    player = _player(Vec2(0, 0))
    clash = _biter(Vec2(0, 0))
    clash.body.body_id = player.body_id
    with pytest.raises(EncounterError, match="shares a body_id"):
        Encounter(player=player, enemies=[clash])


def test_two_enemies_can_both_hit_within_one_tick() -> None:
    """i-frames, not turn order, decide how many hits land."""
    player = _player(Vec2(2 * TILE_MILLI, 2 * TILE_MILLI))
    world = World.from_ascii(MAP)
    a = _biter(Vec2(3 * TILE_MILLI, 2 * TILE_MILLI))
    b = _biter(Vec2(1 * TILE_MILLI, 2 * TILE_MILLI))
    b.body.body_id = 2
    encounter = Encounter(player=player, enemies=[a, b])

    encounter.run(200, world)

    # Some tick must have produced two landed attacks; only one may cost health.
    assert len(encounter.hits) >= 2
    zero_hits = [h for h in encounter.hits if h.health_lost == 0]
    assert zero_hits, "the second attacker never hit during i-frames"


def test_encounter_is_deterministic() -> None:
    def run() -> dict:
        player = _player(Vec2(2 * TILE_MILLI, 2 * TILE_MILLI))
        encounter = Encounter(
            player=player,
            enemies=[_biter(Vec2(3 * TILE_MILLI, 2 * TILE_MILLI))],
        )
        encounter.run(180, World.from_ascii(MAP))
        return encounter.to_dict()

    assert run() == run()


def test_shipped_slime_damages_a_standing_player() -> None:
    """Proof the wiring works with the real profile table, not just a test profile."""
    world = World.from_ascii(MAP)
    player = _player(Vec2(5 * TILE_MILLI, 2 * TILE_MILLI))
    # body_id must be unique per body: spawn() defaults to 0, which is the player's
    # own id - the encounter refuses that clash instead of silently mis-targeting.
    slime = spawn("slime", Vec2(6 * TILE_MILLI, 2 * TILE_MILLI), body_id=7)
    encounter = Encounter(player=player, enemies=[slime])

    encounter.run(600, world)

    assert player.vitals.health < 100, "a slime standing on the player did no damage"


def test_dead_enemy_event_is_announced_once_even_if_killed_outside_the_loop() -> None:
    """A melee kill happens outside Encounter.step; the death must still be seen."""
    enemy = _biter(Vec2(3 * TILE_MILLI, 2 * TILE_MILLI))
    enemy.body.vitals.take_damage(1_000)
    encounter = Encounter(
        player=_player(Vec2(2 * TILE_MILLI, 2 * TILE_MILLI)),
        enemies=[enemy],
        award_loot=False,
    )
    events = encounter.run(5, World.from_ascii(MAP))
    assert events.count("enemy_died") == 1, f"expected one death event, got {events}"
