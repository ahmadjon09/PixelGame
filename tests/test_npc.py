"""P6-08: NPCs are bodies you can walk up to.

Until now `interact` appended the string "interacted" and checked nothing. Saro and
Mira existed as dialogue files and quest targets, but not as anything in the world:
the Act I playthrough opened Mira's tree by handing the sim a runner from outside.
There was nobody standing in her workshop.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tools.aether_sim.intent import Intent
from tools.aether_sim.npc import (
    ACT1_CAST,
    INTERACT_RANGE_MILLI,
    Npc,
    NpcError,
    NpcRoster,
    act1_roster,
    place_on_anchor,
)
from tools.aether_sim.sim import Sim
from tools.aether_sim.vec import Vec2
from tools.aether_sim.world import TILE_MILLI, World
from tools.aether_sim.worldgen import VERDANT_ANCHORS, Anchor, generate_verdant

ROOT = Path(__file__).resolve().parent.parent
WORLD = generate_verdant(100, 100).to_world()
ANCHORS = {a.id: a for a in VERDANT_ANCHORS}
INTERACT = Intent(actions=frozenset({"interact"}))


def _roster() -> NpcRoster:
    return act1_roster(WORLD, VERDANT_ANCHORS)


def _sim_with_cast() -> Sim:
    sim = Sim(world=WORLD)
    sim.npcs = _roster()
    return sim


# -- the body ---------------------------------------------------------------


def test_an_npc_needs_an_id_and_a_conversation() -> None:
    with pytest.raises(NpcError):
        Npc(id="", dialogue_id="x", pos=Vec2(0, 0))
    with pytest.raises(NpcError):
        Npc(id="npc_x", dialogue_id="", pos=Vec2(0, 0))


def test_placing_an_npc_inside_a_wall_is_refused() -> None:
    """An NPC in a wall can never be talked to and never looks like a bug."""
    wall = World.from_ascii(["###", "#.#", "###"])
    with pytest.raises(NpcError):
        place_on_anchor(wall, Anchor("anchor", 0, 0, radius=1), "npc_x", "tree_x")


def test_placing_an_npc_outside_the_world_is_refused() -> None:
    with pytest.raises(NpcError):
        place_on_anchor(WORLD, Anchor("offmap", 500, 500, radius=1), "npc_x", "tree_x")


def test_range_matches_melee_reach() -> None:
    """Two different 'close enough' numbers is how a button starts doing nothing."""
    from tools.aether_sim.combat import MELEE_RANGE_MILLI

    assert INTERACT_RANGE_MILLI == MELEE_RANGE_MILLI


def test_an_npc_is_in_range_only_when_close() -> None:
    npc = Npc(id="npc_x", dialogue_id="tree_x", pos=Vec2(10 * TILE_MILLI, 10 * TILE_MILLI))
    assert npc.in_range(npc.pos)
    assert not npc.in_range(Vec2(15 * TILE_MILLI, 10 * TILE_MILLI))


def test_the_nearest_npc_wins() -> None:
    near = Npc(id="npc_a", dialogue_id="t", pos=Vec2(0, 0))
    far = Npc(id="npc_b", dialogue_id="t", pos=Vec2(15_000, 0))
    roster = NpcRoster(npcs={"npc_a": near, "npc_b": far})
    assert roster.nearest(Vec2(1_000, 0)) is near


def test_a_tie_is_broken_deterministically() -> None:
    first = Npc(id="npc_a", dialogue_id="t", pos=Vec2(0, 0))
    second = Npc(id="npc_b", dialogue_id="t", pos=Vec2(0, 0))
    roster = NpcRoster(npcs={"npc_b": second, "npc_a": first})
    assert roster.nearest(Vec2(0, 0)).id == "npc_a", "the winner depended on dict order"


def test_duplicate_ids_are_rejected() -> None:
    roster = NpcRoster()
    roster.add(Npc(id="npc_a", dialogue_id="t", pos=Vec2(0, 0)))
    with pytest.raises(NpcError):
        roster.add(Npc(id="npc_a", dialogue_id="t", pos=Vec2(1, 1)))


# -- the act's cast ---------------------------------------------------------


def test_the_act_has_saro_and_mira_in_the_world() -> None:
    roster = _roster()
    assert {"npc_saro", "npc_mira"} <= set(roster.npcs)


def test_the_cast_stands_on_walkable_ground() -> None:
    for npc in _roster().npcs.values():
        tile = WORLD.tile_at(npc.pos)
        assert not WORLD.is_solid_tile(*tile), f"{npc.id} is inside a wall at {tile}"


def test_a_missing_anchor_is_reported() -> None:
    with pytest.raises(NpcError):
        act1_roster(WORLD, [Anchor("ruins", 25, 30, radius=2)])


def test_the_cast_ids_match_quest_targets() -> None:
    """A quest asking for `npc_mira` must be satisfied by the body with that id."""
    from tools.aether_sim.content import QuestDatabase

    quests = QuestDatabase.load(ROOT / "data" / "quests" / "act1_verdant.json")
    targets = {
        objective.target
        for quest in quests.quests.values()
        for objective in quest.objectives
        if objective.kind == "talk_to"
    }
    cast = {entry[0] for entry in ACT1_CAST}
    assert targets <= cast, f"quests want {sorted(targets - cast)}, nobody answers"


# -- in the simulation ------------------------------------------------------


def test_pressing_interact_next_to_saro_reaches_him() -> None:
    sim = _sim_with_cast()
    sim.player.pos = sim.npcs.npcs["npc_saro"].pos  # type: ignore[union-attr]

    events = sim.step(INTERACT)

    assert "talked_to_npc_saro" in events
    assert sim.talking_to == "npc_saro"


def test_pressing_interact_in_empty_ground_says_so() -> None:
    """A button that silently does nothing is indistinguishable from a broken one."""
    sim = _sim_with_cast()
    sim.player.pos = Vec2(3 * TILE_MILLI, 3 * TILE_MILLI)

    assert "interacted_with_nothing" in sim.step(INTERACT)
    assert sim.talking_to is None


def test_interact_picks_the_right_npc_when_two_are_close() -> None:
    sim = Sim(world=WORLD)
    roster = NpcRoster()
    roster.add(Npc(id="npc_a", dialogue_id="t", pos=Vec2(10 * TILE_MILLI, 10 * TILE_MILLI)))
    roster.add(Npc(id="npc_b", dialogue_id="t", pos=Vec2(10 * TILE_MILLI + 12_000, 10 * TILE_MILLI)))
    sim.npcs = roster
    sim.player.pos = Vec2(10 * TILE_MILLI + 2_000, 10 * TILE_MILLI)

    assert "talked_to_npc_a" in sim.step(INTERACT)


def test_a_sim_without_a_roster_still_runs() -> None:
    sim = Sim()
    assert sim.npcs is None
    assert "interacted" in sim.step(INTERACT)
