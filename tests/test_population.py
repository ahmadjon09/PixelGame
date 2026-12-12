"""P6-07: the island has creatures on it.

`generate_verdant()` built terrain and named eight anchors, and nothing lived there.
The Act I playthrough walked 50 tiles to the guardian's arena through an empty world:
not a game, a walking simulator with an arithmetic problem.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tools.aether_sim.enemy import PROFILES
from tools.aether_sim.intent import Intent
from tools.aether_sim.population import (
    BESTIARY,
    SAFE_ANCHORS,
    SAFE_MARGIN_TILES,
    PopulationError,
    attach,
    populate,
)
from tools.aether_sim.sim import Sim
from tools.aether_sim.vec import Vec2
from tools.aether_sim.world import TILE_MILLI, World
from tools.aether_sim.worldgen import VERDANT_ANCHORS, Anchor, generate_verdant

ISLAND = generate_verdant(100, 100).to_world()


def _dist_to_anchor(enemy, anchor: Anchor) -> int:
    dx = enemy.body.pos.x - anchor.tile_x * TILE_MILLI
    dy = enemy.body.pos.y - anchor.tile_y * TILE_MILLI
    return (dx * dx + dy * dy) ** 0.5


# -- who lives where --------------------------------------------------------


def test_the_island_is_populated() -> None:
    pop = populate(ISLAND, VERDANT_ANCHORS, seed=7)
    assert len(pop) >= 10, f"only {len(pop)} creatures on a 100x100 island"


def test_population_is_deterministic_for_a_seed() -> None:
    """An island whose monsters reshuffle on reload cannot be learned."""
    first = populate(ISLAND, VERDANT_ANCHORS, seed=7)
    second = populate(ISLAND, VERDANT_ANCHORS, seed=7)
    assert [e.body.pos for e in first.enemies] == [e.body.pos for e in second.enemies]


def test_a_different_seed_gives_a_different_island() -> None:
    first = populate(ISLAND, VERDANT_ANCHORS, seed=7)
    other = populate(ISLAND, VERDANT_ANCHORS, seed=8)
    assert [e.body.pos for e in first.enemies] != [e.body.pos for e in other.enemies]


def test_safe_anchors_have_no_creatures() -> None:
    """The player must be able to stand still and talk without being bitten."""
    pop = populate(ISLAND, VERDANT_ANCHORS, seed=7)
    for anchor in VERDANT_ANCHORS:
        if anchor.id not in SAFE_ANCHORS:
            continue
        limit = (anchor.radius + SAFE_MARGIN_TILES) * TILE_MILLI
        intruders = [e for e in pop.enemies if _dist_to_anchor(e, anchor) <= limit]
        assert not intruders, f"{len(intruders)} creatures inside the safe zone at {anchor.id}"


def test_no_creature_stands_inside_a_wall() -> None:
    """An enemy in a rock cannot be fought or walked around; it just never dies."""
    pop = populate(ISLAND, VERDANT_ANCHORS, seed=7)
    for enemy in pop.enemies:
        tile = ISLAND.tile_at(enemy.body.pos)
        assert not ISLAND.is_solid_tile(*tile), f"{enemy.body.name} is inside rock at {tile}"


def test_body_ids_are_unique_and_never_zero() -> None:
    """0 is the player; duplicate ids make one enemy immortal (BUG-005)."""
    pop = populate(ISLAND, VERDANT_ANCHORS, seed=7)
    ids = [e.body.body_id for e in pop.enemies]
    assert len(set(ids)) == len(ids), "two creatures share a body id"
    assert all(i > 0 for i in ids), "a creature took the player's body id"


def test_only_known_creatures_are_placed() -> None:
    pop = populate(ISLAND, VERDANT_ANCHORS, seed=7)
    for enemy in pop.enemies:
        assert enemy.body.name in PROFILES


def test_every_bestiary_entry_names_a_real_profile() -> None:
    for entries in BESTIARY.values():
        for profile_id, _count in entries:
            assert profile_id in PROFILES, f"bestiary names unknown profile {profile_id!r}"


def test_an_empty_world_is_reported_rather_than_silently_unpopulated() -> None:
    """A tiny solid box has nowhere to put anything; that must raise, not return zero."""
    box = World.from_ascii(["#####", "#####", "#####"])
    with pytest.raises(PopulationError):
        populate(box, [Anchor("ruins", 1, 1, radius=1)], seed=1)


# -- in the simulation ------------------------------------------------------


def test_creatures_patrol_in_the_sim() -> None:
    sim = Sim(world=ISLAND)
    attach(sim, populate(ISLAND, VERDANT_ANCHORS, seed=7))

    seen: set[str] = set()
    for _ in range(200):
        seen.update(sim.step(Intent()))

    assert "enemy_patrolling" in seen, "nothing on the island moved"


def test_attaching_twice_is_rejected() -> None:
    sim = Sim(world=ISLAND)
    pop = populate(ISLAND, VERDANT_ANCHORS, seed=7)
    attach(sim, pop)
    with pytest.raises(PopulationError):
        attach(sim, pop)


def test_a_population_cannot_steal_the_player_body_id() -> None:
    sim = Sim(world=ISLAND)
    pop = populate(ISLAND, VERDANT_ANCHORS, seed=7)
    pop.enemies[0].body = pop.enemies[0].body.__class__(
        name="slime", vitals=pop.enemies[0].body.vitals, pos=pop.enemies[0].body.pos, body_id=0
    )
    with pytest.raises(PopulationError):
        attach(sim, pop)


# -- balance: can a player leave a fight alive? -----------------------------


def test_no_creature_outruns_the_player_on_foot() -> None:
    """A creature faster than the player's walk is an unavoidable death.

    A wolf used to chase at `3 * MILLI` (180 px/s) against a 100 px/s walk. Any wolf
    on a long route - and there is one on the beacon-to-arena leg - could not be
    outrun, so the Act I walk became impossible. Balance is not only about damage.
    """
    from tools.aether_sim.player import speed_per_tick

    walk = speed_per_tick(100 * 1000)  # the player's base walk, in milli per tick
    for profile_id, profile in PROFILES.items():
        assert profile.chase_speed_milli < walk, (
            f"{profile_id} chases at {profile.chase_speed_milli} vs walk {walk}: "
            "a player who runs away never gets away"
        )


def test_a_fleeing_player_survives_one_wolf() -> None:
    """The measurement that exposed the bug, kept as a test."""
    from tools.aether_sim.enemy import spawn
    from tools.aether_sim.sim import Sim
    from tools.aether_sim.vec import Vec2
    from tools.aether_sim.world import TILE_MILLI

    sim = Sim()
    sim.place_player_at_tile(3, 5)
    wolf = spawn("wolf", Vec2(6 * TILE_MILLI + 8000, 5 * TILE_MILLI + 8000), 3)
    sim.enemies.append(wolf)
    start_distance = abs(sim.player.pos.x - wolf.body.pos.x)

    for _ in range(120):
        sim.step(Intent(move_x=-1))

    assert sim.vitals.alive
    assert sim.vitals.health >= 50, f"fleeing cost {100 - sim.vitals.health} HP"
    assert abs(sim.player.pos.x - wolf.body.pos.x) > 8_000, (
        "the wolf stayed within a tile of a running player: it can never be left behind"
    )
    assert start_distance > 0
