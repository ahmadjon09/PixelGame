"""P3-03: there is exactly one health owner.

`Sim.vitals` and `Encounter.player.vitals` were two objects. After #43 made
`Encounter` an adapter they are normally the same object, but nothing *enforced* it:
`Sim.vitals` is a plain attribute that callers reassign freely (respawn, arena setup,
tests), and the moment one side is reassigned the two disagree silently - a fight
happens and both sides report 100 HP.
"""

from __future__ import annotations

import pytest

from tools.aether_sim.combat import Combatant
from tools.aether_sim.encounter import Encounter
from tools.aether_sim.enemy import spawn
from tools.aether_sim.intent import Intent
from tools.aether_sim.sim import Sim
from tools.aether_sim.vitals import Vitals
from tools.aether_sim.vec import Vec2
from tools.aether_sim.world import TILE_MILLI

HERE = Vec2(2 * TILE_MILLI, 2 * TILE_MILLI)
THERE = Vec2(4 * TILE_MILLI, 2 * TILE_MILLI)


def _encounter() -> Encounter:
    return Encounter(
        player=Combatant(name="p", vitals=Vitals(), pos=HERE, body_id=0),
        enemies=[spawn("slime", THERE, 2)],
    )


# -- the sim owns health ----------------------------------------------------


def test_the_player_has_no_vitals_of_their_own() -> None:
    """Two sources of truth start with two objects. `Player` deliberately has none."""
    from tools.aether_sim.player import Player

    player = Player(pos=HERE)
    assert not hasattr(player, "vitals"), (
        "Player grew its own vitals: health would then have two owners again"
    )


def test_damage_in_the_sim_shows_on_the_sim_vitals() -> None:
    sim = Sim()
    sim.vitals.health = 50
    sim.vitals.take_damage(10)

    assert sim.vitals.health == 40
    assert sim.snapshot()["health"] == 40


def test_replacing_the_sims_vitals_is_the_only_way_to_reset_health() -> None:
    """Reassignment is supported, so nothing may hold a stale reference to it."""
    sim = Sim()
    sim.vitals.health = 3
    old = sim.vitals
    sim.vitals = Vitals()

    assert sim.vitals.health == 100
    assert old.health == 3, "the old object was mutated instead of replaced"
    assert sim.snapshot()["health"] == 100


# -- the encounter cannot drift from the sim --------------------------------


def test_an_encounter_and_its_sim_share_one_vitals_object() -> None:
    encounter = _encounter()
    encounter.run(3)
    assert encounter._sim_state.vitals is encounter.player.vitals


def test_replacing_the_sims_vitals_does_not_strand_the_encounter() -> None:
    """The failure this test was written for.

    `sim.vitals = Vitals()` is normal (respawn, arena setup). Before the fix, the
    encounter kept reading the old object while the sim damaged the new one, and both
    sides reported full health during a fight.
    """
    encounter = _encounter()
    encounter.run(3)
    sim = encounter._sim_state
    sim.vitals = Vitals()  # simulate a respawn behind the encounter's back
    sim.vitals.health = 40

    encounter.run(1)

    assert encounter.player.vitals.health == 40, "the encounter read a stale object"
    assert encounter.to_dict()["player_health"] == 40


def test_health_never_diverges_between_encounter_and_sim() -> None:
    """Run a real fight and compare the two views on every tick."""
    encounter = _encounter()
    encounter.player.vitals.health = 60

    for _ in range(120):
        encounter.run(1)
        sim = encounter._sim_state
        assert encounter.player.vitals.health == sim.vitals.health, (
            "the encounter and the sim disagree about the player's health"
        )


def test_dying_in_the_sim_is_visible_to_the_encounter() -> None:
    encounter = _encounter()
    encounter.run(2)
    encounter._sim_state.vitals.health = 1
    encounter._sim_state.vitals.take_damage(5)

    encounter.run(1)

    assert not encounter.player.vitals.alive
    assert encounter.to_dict()["player_alive"] is False
