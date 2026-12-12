"""P7-07: boss attacks must reach the player's health bar.

`BossFight.tick` emitted `boss_attack_slam` / `boss_attack_thorn_line` /
`boss_attack_bank_claim` and stopped there. The Forest Guardian was, mechanically,
a light show: the player could stand in the arena for ten minutes and take no
damage at all.

This pins the wiring through the same `Vitals.take_damage` path enemy attacks
use, plus the details that are easy to get wrong at the seam.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tools.aether_sim.boss import BossFight, Pattern
from tools.aether_sim.combat import Combatant
from tools.aether_sim.content import ItemDatabase
from tools.aether_sim.encounter import Encounter, EncounterError
from tools.aether_sim.vitals import I_FRAMES_TICKS, Vitals
from tools.aether_sim.vec import MILLI, Vec2
from tools.aether_sim.world import TILE_MILLI

ROOT = Path(__file__).resolve().parent.parent
ITEMS = ItemDatabase.load(ROOT / "data" / "items" / "items_core.json")


CENTER = Vec2(10 * TILE_MILLI, 10 * TILE_MILLI)


def _fight(health: int = 200) -> BossFight:
    vitals = Vitals(max_health=health, health=health)
    body = Combatant(name="forest_guardian", vitals=vitals, pos=CENTER, body_id=99)
    fight = BossFight(body=body, arena_center=CENTER)
    fight.begin()
    return fight


def _player(health: int = 100) -> Combatant:
    return Combatant(
        name="player",
        vitals=Vitals(health=health, max_health=100),
        pos=CENTER,
        body_id=0,
    )


def _encounter(fight: BossFight, health: int = 100) -> Encounter:
    player = _player(health)
    player.pos = fight.arena_center
    return Encounter(
        player=player,
        enemies=[],  # the boss is not an Enemy; it has its own tick
        boss=fight,
        award_loot=False,
    )


def test_encounter_accepts_a_boss_and_no_enemies() -> None:
    """A boss arena has one boss and zero grunts; requiring an enemy is wrong."""
    encounter = _encounter(_fight())
    assert encounter.boss is not None


def test_boss_pattern_damages_the_player() -> None:
    """The regression: boss attacks used to end at an event string."""
    fight = _fight()
    encounter = _encounter(fight)
    encounter.player.pos = fight.arena_center

    encounter.run(300)

    assert encounter.hits, "the boss never landed a pattern"
    assert encounter.player.vitals.health < 100, "a boss pattern landed and nothing hurt"


def test_boss_damage_never_lands_before_its_telegraph() -> None:
    """Boss fairness: the warning must be real, not decorative."""
    fight = _fight()
    encounter = _encounter(fight)
    encounter.player.pos = fight.arena_center

    health: list[int] = []
    for _ in range(200):
        encounter.step()
        health.append(encounter.player.vitals.health)

    first_drop = next((i for i, hp in enumerate(health) if hp < 100), None)
    assert first_drop is not None, "the boss never connected in 200 ticks"
    # SLAM telegraphs for 24 ticks and the first pattern starts after a breather.
    assert first_drop >= 24, f"boss health dropped at tick {first_drop}, before any telegraph"


def test_boss_respects_the_same_i_frames_as_enemies() -> None:
    fight = _fight()
    encounter = _encounter(fight)
    encounter.player.pos = fight.arena_center

    encounter.run(1_200)

    assert len(encounter.hits) >= 2, "not enough boss hits to prove anything"
    assert all(hit.health_lost <= hit.damage for hit in encounter.hits)
    assert all(hit.health_lost <= 14 for hit in encounter.hits), (
        "a single pattern took more than one pattern's worth of health"
    )


def test_player_can_die_to_the_boss() -> None:
    fight = _fight()
    encounter = _encounter(fight, health=20)
    encounter.player.pos = fight.arena_center

    events = encounter.run(2_000)

    assert not encounter.player.vitals.alive
    assert events.count("player_died") <= 1
    assert encounter.player.vitals.health == 0


def test_boss_damage_path_does_not_crash_when_no_attack_lands() -> None:
    """Ticks between patterns must not be mistaken for a landed attack."""
    fight = _fight()
    encounter = _encounter(fight)
    encounter.player.pos = fight.arena_center

    before = len(encounter.hits)
    encounter.run(20)  # inside the first breather, nothing fires
    assert len(encounter.hits) == before


def test_boss_hits_are_labelled_so_the_ui_can_tell_them_apart() -> None:
    fight = _fight()
    encounter = _encounter(fight)
    encounter.player.pos = fight.arena_center
    encounter.run(400)

    assert encounter.hits
    assert all(hit.enemy == "forest_guardian" for hit in encounter.hits)


def test_encounter_is_deterministic_with_a_boss() -> None:
    def run() -> dict:
        fight = _fight()
        encounter = _encounter(fight)
        encounter.player.pos = fight.arena_center
        encounter.run(600)
        return encounter.to_dict()

    assert run() == run()


def test_defeating_the_boss_stops_its_damage() -> None:
    fight = _fight()
    encounter = _encounter(fight)
    encounter.player.pos = fight.arena_center
    # Kill the boss through its own single damage path.
    from tools.aether_sim.boss import apply_damage

    apply_damage(fight, 10_000)
    hp_before = encounter.player.vitals.health

    encounter.run(300)

    assert encounter.player.vitals.health == hp_before, "a dead boss kept attacking"


def test_boss_attacks_counted_as_a_single_hit_source() -> None:
    """A boss must not also be listed as an Enemy, or it would tick twice."""
    fight = _fight()
    encounter = Encounter(player=_player(), enemies=[], boss=fight, award_loot=False)
    assert fight not in encounter.enemies
