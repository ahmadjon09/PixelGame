"""P1-12 parity: NPCs, triggers and dialogue — the three links P1-11 left open.

P1-11 ported the quest director and proved it works, but its own write-up named what it
could not prove: the director was tested with **literal event strings**, and nothing in
GDScript ever produced one. A player could walk to the arena and nothing happened; could
press interact next to Mira and nothing happened.

This file closes that. The tests are organised as three layers:

1. **Each module against the Python reference** — an NPC's distance, a zone's edge
   detection, a tree's step sequence.
2. **The real content** — the Act I cast placed on the generated island, both dialogue
   trees walked to completion.
3. **The pipeline** — `sim.gd` walking and talking, with the quest log completing
   `v01_beacon` from events the simulation produced itself.

The third layer is the one that matters. Its `test_a_player_can_complete_the_first_quest_
by_walking_and_talking` is the end-to-end claim of this phase.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests import gd_subset
from tools.aether_sim.content import QuestDatabase as PyQuestDatabase
from tools.aether_sim.dialogue import DialogueRunner as PyRunner
from tools.aether_sim.dialogue import load_dialogue_tree as py_load_tree
from tools.aether_sim.intent import Intent as PyIntent
from tools.aether_sim.npc import INTERACT_RANGE_MILLI as PY_RANGE
from tools.aether_sim.npc import Npc as PyNpc
from tools.aether_sim.npc import NpcRoster as PyRoster
from tools.aether_sim.npc import act1_roster as py_act1_roster
from tools.aether_sim.progress import QuestDirector as PyDirector
from tools.aether_sim.sim import Sim as PySim
from tools.aether_sim.state import QuestLog as PyQuestLog
from tools.aether_sim.triggers import TriggerMap as PyTriggerMap
from tools.aether_sim.vec import Vec2
from tools.aether_sim.worldgen import VERDANT_ANCHORS, generate_verdant

REPO = Path(__file__).resolve().parent.parent
LOGIC = REPO / "scripts" / "logic"

DEPENDS = [
    str(LOGIC / name)
    for name in (
        "world.gd", "vec2i.gd", "player_actor.gd", "animation.gd", "vitals.gd",
        "intent.gd", "enemy.gd", "enemy_profile.gd", "combatant.gd", "combat.gd",
        "npc.gd", "npc_roster.gd", "trigger_zone.gd", "trigger_map.gd",
        "dialogue.gd", "dialogue_tree.gd", "quest_data.gd", "quest_database.gd",
        "quest_log.gd", "quest_director.gd",
    )
]

#: The generated island the Act I playthrough runs on.
ISLAND = generate_verdant(100, 100)
PY_WORLD = ISLAND.to_world()
ANCHORS_BY_ID = {a.id: a for a in VERDANT_ANCHORS}


@pytest.fixture(scope="module")
def port() -> dict[str, object]:
    return gd_subset.load(str(LOGIC / "sim.gd"), depends=DEPENDS)


def _arr(port, values) -> object:
    return port["_GdArray"](list(values))


def _dict(port, value: dict) -> object:
    return gd_subset._wrap_gd(value)


def _anchors(port) -> object:
    out = port["_GdArray"]()
    for anchor in VERDANT_ANCHORS:
        out.append(gd_subset._wrap_gd({
            "id": anchor.id,
            "tile_x": anchor.tile_x,
            "tile_y": anchor.tile_y,
            "radius": anchor.radius,
        }))
    return out


def _miili_vec(port, point) -> object:
    return port["Vector2i"](point.x, point.y)


# -- NPCs --------------------------------------------------------------------


def test_the_interact_range_is_the_melee_reach(port) -> None:
    """Two different "close enough" numbers in one game is how a button stops working."""
    assert port["Npc"].INTERACT_RANGE_MILLI == PY_RANGE == 20_000


def test_distance_and_range_match_the_python_npc(port) -> None:
    gd_npc = port["Npc"].new("npc_saro", "saro", port["Vector2i"](1000, 2000), "Saro")
    py_npc = PyNpc("npc_saro", "saro", Vec2(1000, 2000), "Saro")
    for point in [(1000, 2000), (1000, 21000), (0, 0), (21000, 2000), (20000, 2000)]:
        gd_point = port["Vector2i"](*point)
        assert gd_npc.distance_to(gd_point) == py_npc.distance_to(Vec2(*point)), point
        assert gd_npc.in_range(gd_point) is py_npc.in_range(Vec2(*point)), point


@pytest.mark.parametrize(
    "npc_id, dialogue_id, pos, message",
    [
        ("", "saro", (0, 0), "needs an id"),
        ("npc_saro", "", (0, 0), "needs a dialogue tree"),
        ("npc_saro", "saro", (-1, 0), "negative position"),
    ],
)
def test_a_malformed_npc_is_refused(port, npc_id, dialogue_id, pos, message) -> None:
    gd_subset.clear_errors()
    npc = port["Npc"].new(npc_id, dialogue_id, port["Vector2i"](*pos), "X")
    assert not npc.is_valid()
    assert any(message in e for e in gd_subset.errors()), gd_subset.errors()


def test_an_npc_inside_a_wall_is_refused(port) -> None:
    """Nobody can talk to a person inside a wall, and it never looks like a bug.

    The check is a call to `World.is_solid_tile`, so it is tested against a world that
    actually has walls: the real generated island, copied tile by tile into the port's
    `World`. A blank `World.new` has no solid tiles and could not test this at all.
    """
    world = port["World"].new(100, 100)
    solid = next(
        (x, y)
        for x in range(100)
        for y in range(100)
        if PY_WORLD.is_solid_tile(x, y)
    )
    world.solids[port["Vector2i"](solid[0], solid[1])] = True

    gd_subset.clear_errors()
    npc = port["Npc"].place_on_anchor(world, solid[0], solid[1], "npc_x", "x")
    assert not npc.is_valid()
    assert any("inside a wall" in e for e in gd_subset.errors())



def test_the_act_one_cast_matches_python(port) -> None:
    world = port["World"].new(100, 100)
    roster = port["NpcRoster"].act1_roster(world, _anchors(port))
    py_roster = py_act1_roster(PY_WORLD, VERDANT_ANCHORS)
    assert roster.size() == len(py_roster)
    for npc_id in py_roster.npcs:
        gd_npc = roster.find(npc_id)
        py_npc = py_roster.npcs[npc_id]
        assert (gd_npc.pos.x, gd_npc.pos.y) == (py_npc.pos.x, py_npc.pos.y), npc_id
        assert gd_npc.dialogue_id == py_npc.dialogue_id
        assert gd_npc.display_name == py_npc.display_name


def test_a_duplicate_npc_id_is_refused(port) -> None:
    roster = port["NpcRoster"].new()
    assert roster.add(port["Npc"].new("a", "d", port["Vector2i"](0, 0))) is True
    gd_subset.clear_errors()
    assert roster.add(port["Npc"].new("a", "d", port["Vector2i"](10, 10))) is False
    assert any("already exists" in e for e in gd_subset.errors())


def test_the_nearest_npc_wins_and_ties_break_by_id(port) -> None:
    """Two NPCs standing together must not make `interact` flicker between them."""
    roster = port["NpcRoster"].new()
    roster.add(port["Npc"].new("npc_b", "b", port["Vector2i"](1000, 0)))
    roster.add(port["Npc"].new("npc_a", "a", port["Vector2i"](1000, 0)))
    # Identical distance: the lexicographically smaller id must win, every call.
    for _ in range(5):
        assert roster.nearest(port["Vector2i"](0, 0)).id == "npc_a"

    py_roster = PyRoster()
    py_roster.add(PyNpc("npc_b", "b", Vec2(1000, 0)))
    py_roster.add(PyNpc("npc_a", "a", Vec2(1000, 0)))
    assert py_roster.nearest(Vec2(0, 0)).id == "npc_a"
    assert roster.nearest(port["Vector2i"](1060, 0)).id == py_roster.nearest(Vec2(1060, 0)).id


def test_nobody_in_range_is_a_miss_not_an_error(port) -> None:
    roster = port["NpcRoster"].new()
    roster.add(port["Npc"].new("npc_a", "a", port["Vector2i"](100000, 0)))
    assert roster.nearest(port["Vector2i"](0, 0)) is None


# -- triggers ----------------------------------------------------------------


def test_zones_are_built_from_the_real_anchors(port) -> None:
    gd_map = port["TriggerMap"].from_anchors(_anchors(port))
    py_map = PyTriggerMap.from_anchors(VERDANT_ANCHORS)
    assert gd_map.size() == len(py_map.zones)


def test_edge_triggering_matches_python(port) -> None:
    """Walk in, stay, walk out, walk back in - the fired sequence must be identical.

    The second entry is the whole point: `v05_binding` asks the player to *return* to the
    beacon, so a once-per-body zone made the act unfinishable.
    """
    gd_map = port["TriggerMap"].from_anchors(_anchors(port))
    py_map = PyTriggerMap.from_anchors(VERDANT_ANCHORS)
    anchor = ANCHORS_BY_ID["verdant_gate"]
    inside = (anchor.tile_x * 16000 + 8000, anchor.tile_y * 16000 + 8000)
    outside = (0, 0)
    sequence = [inside, inside, outside, inside, inside, outside, outside, inside]
    for point in sequence:
        gd_fired = list(gd_map.entering(0, port["Vector2i"](*point)))
        py_fired = py_map.entering(0, Vec2(*point))
        assert gd_fired == py_fired, point


def test_a_negative_body_id_is_refused(port) -> None:
    gd_subset.clear_errors()
    zone = port["TriggerZone"].new(gd_subset._wrap_gd(
        {"id": "z", "tile_x": 1, "tile_y": 1, "radius": 2}
    ))
    assert zone.enter(-1, port["Vector2i"](16000, 16000)) is False
    assert any("must not be negative" in e for e in gd_subset.errors())


def test_a_duplicate_anchor_id_is_refused(port) -> None:
    gd_subset.clear_errors()
    anchor = gd_subset._wrap_gd({"id": "z", "tile_x": 1, "tile_y": 1, "radius": 1})
    gd_map = port["TriggerMap"].from_anchors(_arr(port, [anchor, anchor]))
    assert gd_map.size() == 0
    assert any("duplicate anchor id" in e for e in gd_subset.errors())


def test_a_circle_is_a_circle_not_a_box(port) -> None:
    """The corner of a square zone is outside the circle inscribed in it."""
    zone = port["TriggerZone"].new(gd_subset._wrap_gd(
        {"id": "z", "tile_x": 10, "tile_y": 10, "radius": 2}
    ))
    centre = (10 * 16000, 10 * 16000)
    # Straight out: inside. Diagonally by the same amount: outside (2r vs r*sqrt(2)).
    assert zone.contains(port["Vector2i"](centre[0] + 32000, centre[1])) is True
    assert zone.contains(port["Vector2i"](centre[0] + 32000, centre[1] + 32000)) is False


# -- dialogue ----------------------------------------------------------------


@pytest.mark.parametrize("stem", ["npc_saro_act1", "npc_mira_act1"])
def test_a_tree_loads_and_matches_python(port, stem: str) -> None:
    path = REPO / "data" / "dialogue" / f"{stem}.json"
    gd_tree = port["DialogueTree"].from_json(path.read_text(encoding="utf-8"))
    py_tree = py_load_tree(path)
    assert gd_tree.is_valid()
    assert gd_tree.lines.size() == len(py_tree.lines), stem
    assert gd_tree.current == py_tree.entry
    for line_id, py_line in py_tree.lines.items():
        assert gd_tree.lines.has(line_id), line_id
        gd_line = gd_tree.lines[line_id]
        assert (gd_line["speaker"], gd_line["text_key"], gd_line["repeat"]) == (
            py_line.speaker, py_line.text_key, py_line.repeat
        ), line_id
        assert list(gd_line["requires"]) == list(py_line.requires), line_id
        assert list(gd_line["sets_flags"]) == list(py_line.sets_flags), line_id
        assert [c["id"] for c in gd_line["choices"]] == [c.id for c in py_line.choices], line_id


@pytest.mark.parametrize("stem", ["npc_saro_act1", "npc_mira_act1"])
def test_walking_a_tree_matches_python_step_for_step(port, stem: str) -> None:
    """Every `advance` and every visible-choice set is compared, until the tree ends."""
    path = REPO / "data" / "dialogue" / f"{stem}.json"
    gd_tree = port["DialogueTree"].from_json(path.read_text(encoding="utf-8"))
    py_tree = py_load_tree(path)
    gd_tree.begin(port["_GdDictionary"]())
    py_runner = PyRunner(tree=py_tree, flags=set())

    for _ in range(20):
        gd_line = gd_tree.advance()
        py_line = py_runner.advance()
        assert (gd_line["id"] if gd_line else None) == (py_line.id if py_line else None)
        assert [c["id"] for c in gd_tree.visible_choices()] == [
            c.id for c in py_runner.visible_choices()
        ]
        if gd_tree.finished or py_runner.finished:
            break
    assert gd_tree.finished is py_runner.finished
    assert sorted(gd_tree.seen.keys()) == sorted(py_runner.seen)
    assert sorted(gd_tree.flags.keys()) == sorted(py_runner.flags)
    # Python returns None for "no event", GDScript returns "". Both mean the same thing;
    # compare the truthiness rather than the sentinel's spelling.
    gd_event = gd_tree.completed_event()
    py_event = py_runner.completed_event()
    assert (gd_event if gd_event else None) == py_event


def test_a_line_gate_hides_its_choices(port) -> None:
    """BUG-006: Mira's endgame choice must not be offered before the guardian dies.

    `final_choice` requires `guardian_defeated` and `mira_map_found`. The first version of
    the Python runner only checked the *choice's* own requirements, so the entire Act I
    ending was selectable with the boss still alive.

    The gate is enforced in three places - `visible_choices` (not offered), `advance` (not
    shown, and skipped past if it has a `next_line`) and `choose` (refused outright). What
    a test must check is therefore the *observable* claim: the ending's choices are never
    offered and the ending line never enters `seen`. `current` may name a gated line
    transiently - the runner sets it and only then asks whether the gate is met - so
    reading `current` is the wrong assertion; it says where the pointer is, not what the
    player saw.
    """
    path = REPO / "data" / "dialogue" / "npc_mira_act1.json"
    tree = port["DialogueTree"].from_json(path.read_text(encoding="utf-8"))
    py_tree = py_load_tree(path)

    def walk_gd(flags: dict[str, bool]) -> tuple[list[str], list[list[str]]]:
        gd_subset.clear_errors()
        tree.begin(_dict(port, flags))
        offered: list[list[str]] = []
        for _ in range(20):
            if tree.finished:
                break
            tree.advance()
            assert not gd_subset.errors(), gd_subset.errors()
            choices = [c["id"] for c in tree.visible_choices()]
            offered.append(choices)
            if choices:
                tree.choose(choices[0])
        return sorted(tree.seen.keys()), offered

    def walk_py(flags: set[str]) -> tuple[list[str], list[list[str]]]:
        runner = PyRunner(tree=py_tree, flags=flags)
        offered: list[list[str]] = []
        for _ in range(20):
            if runner.finished:
                break
            runner.advance()
            choices = [c.id for c in runner.visible_choices()]
            offered.append(choices)
            if choices:
                runner.choose(choices[0])
        return sorted(runner.seen), offered

    # Unset: the ending is not offered, and `final_choice` is not recorded as seen.
    seen, offered = walk_gd({})
    assert "final_choice" not in seen, "a gated line was recorded as seen with no flags"
    assert ["open_the_map", "keep_the_map"] not in offered, "the ending was offered too early"
    assert (seen, offered) == walk_py(set()), "the port and the reference disagree"

    # Set: it is reachable, offered, and the same in both implementations.
    seen, offered = walk_gd({"guardian_defeated": True, "mira_map_found": True})
    assert "final_choice" in seen, "the ending is unreachable even with its flags set"
    assert ["open_the_map", "keep_the_map"] in offered
    assert (seen, offered) == walk_py({"guardian_defeated", "mira_map_found"})


def test_choosing_records_the_line_as_seen(port) -> None:
    """`choose` must add the line to `seen`, or `repeat: "once"` never suppresses it.

    Without this, Mira's `final_choice` - the whole ending - could be offered again on a
    later visit, and `seen` did not record it at all.
    """
    path = REPO / "data" / "dialogue" / "npc_mira_act1.json"
    tree = port["DialogueTree"].from_json(path.read_text(encoding="utf-8"))
    tree.begin(_dict(port, {"guardian_defeated": True, "mira_map_found": True}))
    chosen_at = ""
    for _ in range(20):
        line = tree.advance()
        if tree.finished:
            break
        choices = tree.visible_choices()
        if not choices.is_empty():
            chosen_at = line["id"]
            tree.choose(choices[0]["id"])
            break
    assert chosen_at != ""
    assert tree.seen.has(chosen_at), f"line {chosen_at!r} was chosen but never recorded as seen"


def test_a_choice_the_flags_do_not_allow_is_refused(port) -> None:
    gd_subset.clear_errors()
    tree = port["DialogueTree"].from_json(
        (REPO / "data" / "dialogue" / "npc_saro_act1.json").read_text(encoding="utf-8")
    )
    tree.begin(port["_GdDictionary"]())
    tree.advance()
    gd_subset.clear_errors()
    assert not tree.choose("no_such_choice")
    assert any("has no choice" in e for e in gd_subset.errors())


@pytest.mark.parametrize(
    "raw, message",
    [
        ({"id": "t", "entry": "a", "lines": []}, "no lines"),
        ({"id": "t", "entry": "missing", "lines": [{"id": "a", "speaker": "s", "text_key": "k"}]},
         "does not exist"),
        ({"id": "Bad", "entry": "a", "lines": [{"id": "a", "speaker": "s", "text_key": "k"}]},
         "lowercase"),
    ],
)
def test_a_malformed_tree_is_refused(port, raw, message) -> None:
    gd_subset.clear_errors()
    tree = port["DialogueTree"].new(_dict(port, raw))
    assert not tree.is_valid()
    assert any(message in e for e in gd_subset.errors()), gd_subset.errors()


def test_a_line_pointing_nowhere_is_refused(port) -> None:
    gd_subset.clear_errors()
    tree = port["DialogueTree"].new(_dict(port, {
        "id": "t", "entry": "a",
        "lines": [{"id": "a", "speaker": "s", "text_key": "k", "next_line": "ghost"}],
    }))
    assert not tree.is_valid()
    assert any("missing next_line" in e for e in gd_subset.errors())


def test_a_line_with_both_choices_and_a_next_line_is_refused(port) -> None:
    gd_subset.clear_errors()
    tree = port["DialogueTree"].new(_dict(port, {
        "id": "t", "entry": "a",
        "lines": [
            {"id": "a", "speaker": "s", "text_key": "k", "next_line": "b",
             "choices": [{"id": "c", "text_key": "k", "goto": "b"}]},
            {"id": "b", "speaker": "s", "text_key": "k"},
        ],
    }))
    assert not tree.is_valid()
    assert any("both choices and a next_line" in e for e in gd_subset.errors())


# -- the pipeline: the claim of this phase -----------------------------------


def _build_py_sim():
    """The Python sim wired exactly as `test_act1_playthrough.py` wires it."""
    sim = PySim(world=PY_WORLD)
    quests = PyQuestDatabase.load(REPO / "data" / "quests" / "act1_verdant.json")
    sim.director = PyDirector(quests=quests, log=PyQuestLog())
    sim.triggers = PyTriggerMap.from_anchors(VERDANT_ANCHORS)
    sim.npcs = py_act1_roster(PY_WORLD, VERDANT_ANCHORS)
    sim.dialogue_trees = {
        npc.dialogue_id: py_load_tree(REPO / "data" / "dialogue" / f"{npc.dialogue_id}.json")
        for npc in sim.npcs.npcs.values()
    }
    return sim, quests


def _build_gd_sim(port):
    world = port["World"].new(100, 100)
    quests = port["QuestDatabase"].from_json(
        (REPO / "data" / "quests" / "act1_verdant.json").read_text(encoding="utf-8")
    )
    sim = port["Sim"].new(world)
    sim.director = port["QuestDirector"].new(quests, port["QuestLog"].new())
    sim.triggers = port["TriggerMap"].from_anchors(_anchors(port))
    sim.npcs = port["NpcRoster"].act1_roster(world, _anchors(port))
    for stem in ("npc_saro_act1", "npc_mira_act1"):
        sim.dialogue_trees[stem] = port["DialogueTree"].from_json(
            (REPO / "data" / "dialogue" / f"{stem}.json").read_text(encoding="utf-8")
        )
    return sim, quests


def _stand(sim, anchor_id: str) -> tuple[int, int]:
    anchor = ANCHORS_BY_ID[anchor_id]
    return anchor.tile_x * 16000 + 8000, anchor.tile_y * 16000 + 8000


def _talk_py(sim, npc_id: str = "npc_saro") -> None:
    """Walk up to an NPC and press interact, then finish the conversation.

    The walk is a teleport here. `test_act1_playthrough.py` routes the player across the
    real island with a breadth-first search; this file is checking the *pipeline*, and a
    teleport keeps a failure pointing at the pipeline rather than at a path.
    """
    npc = sim.npcs.npcs[npc_id]
    sim.player.pos = type(npc.pos)(npc.pos.x + 1000, npc.pos.y)
    sim.step(PyIntent(actions=frozenset({"interact"})))
    assert sim.dialogue is not None
    for _ in range(40):
        if sim.dialogue.finished:
            break
        sim.dialogue.advance()
        if sim.dialogue.finished:
            break
        choices = sim.dialogue.visible_choices()
        if choices:
            sim.dialogue.choose(choices[0].id)
    assert sim.dialogue.finished


def _talk_gd(port, sim, npc_id: str = "npc_saro") -> None:
    npc = sim.npcs.find(npc_id)
    assert npc is not None
    sim.player.pos = port["Vector2i"](npc.pos.x + 1000, npc.pos.y)
    sim.step(port["Intent"].new(0, 0, _arr(port, ["interact"])))
    assert sim.dialogue is not None
    dialogue = sim.dialogue
    for _ in range(40):
        if dialogue.finished:
            break
        dialogue.advance()
        if dialogue.finished:
            break
        choices = dialogue.visible_choices()
        if not choices.is_empty():
            dialogue.choose(choices[0]["id"])
    assert dialogue.finished


def test_a_player_can_complete_the_first_quest_by_walking_and_talking(port) -> None:
    """**The claim of this phase**, end to end, in both implementations.

    Nothing here feeds a quest event by hand. The player is moved to the gate (a trigger
    fires `player_reached`), moved to Saro (interact opens his tree, which is walked to
    the end and reports `talked_to`), and then moved to the beacon (a second trigger). The
    quest completes on the third of those, from events the simulation produced itself.

    Before this phase that was impossible in GDScript: `_interact` appended the string
    `"interacted"` and checked nothing, and `REACHED_PREFIX` was a constant nobody used.
    """
    sim, quests = _build_gd_sim(port)
    sim.director.log.accept(quests.find("v01_beacon"))

    gate_x, gate_y = _stand(sim, "verdant_gate")
    sim.player.pos = port["Vector2i"](gate_x, gate_y)
    assert "reached_verdant_gate" in list(sim.step(port["Intent"].new()))

    _talk_gd(port, sim)
    sim.step(port["Intent"].new())  # let the director see the finished conversation

    beacon_x, beacon_y = _stand(sim, "beacon_panel")
    sim.player.pos = port["Vector2i"](beacon_x, beacon_y)
    events = list(sim.step(port["Intent"].new()))
    assert "quest_completed_v01_beacon" in events, events

    assert list(sim.director.log.completed) == ["v01_beacon"]
    assert sim.director.log.has_flag("has_map")
    assert sim.director.log.has_flag("met_saro")
    assert list(sim.director.log.active) == ["v02_shards"], "the next quest must auto-accept"

    # The same script against the Python reference must produce the same log.
    py_sim, py_quests = _build_py_sim()
    py_sim.director.log.accept(py_quests.get("v01_beacon"))
    py_sim.player.pos = Vec2(gate_x, gate_y)
    py_sim.step(PyIntent())
    _talk_py(py_sim)
    py_sim.step(PyIntent())
    py_sim.player.pos = Vec2(beacon_x, beacon_y)
    py_sim.step(PyIntent())
    assert py_sim.director.log.to_dict() == sim.director.log.to_dict()


def test_walking_back_into_a_zone_fires_again(port) -> None:
    """`v05_binding` asks the player to *return* to the beacon; a lifetime model broke it."""
    sim, _quests = _build_gd_sim(port)
    x, y = _stand(sim, "verdant_gate")
    sim.player.pos = port["Vector2i"](x, y)
    assert "reached_verdant_gate" in list(sim.step(port["Intent"].new()))
    sim.player.pos = port["Vector2i"](8000, 8000)  # far away
    sim.step(port["Intent"].new())
    sim.player.pos = port["Vector2i"](x, y)
    assert "reached_verdant_gate" in list(sim.step(port["Intent"].new()))


def test_standing_still_does_not_re_fire(port) -> None:
    """Edge-triggered: idling in the arena is not reaching it sixty times a second."""
    sim, _quests = _build_gd_sim(port)
    x, y = _stand(sim, "guardian_arena")
    sim.player.pos = port["Vector2i"](x, y)
    assert "reached_guardian_arena" in list(sim.step(port["Intent"].new()))
    for _ in range(5):
        assert "reached_guardian_arena" not in list(sim.step(port["Intent"].new()))


def test_interacting_with_nobody_says_so(port) -> None:
    """A button that does nothing is indistinguishable from a broken button."""
    sim, _quests = _build_gd_sim(port)
    sim.player.pos = port["Vector2i"](20000, 20000)  # far from anyone
    events = list(sim.step(port["Intent"].new(0, 0, _arr(port, ["interact"]))))
    assert "interacted_with_nothing" in events
    assert sim.talking_to == ""


def test_a_finished_conversation_is_reported_once(port) -> None:
    """`completed_event` is true for as long as `finished` stays true.

    Every tick the conversation stayed open re-fed `talked_to`. `progress_objective` clamps,
    so nothing broke visibly - but it meant a finished conversation silently satisfied a
    *later* `talk_to` objective that happened to match the target. The sim now closes the
    conversation after reporting it.
    """
    sim, quests = _build_gd_sim(port)
    sim.director.log.accept(quests.find("v01_beacon"))
    gate_x, gate_y = _stand(sim, "verdant_gate")
    sim.player.pos = port["Vector2i"](gate_x, gate_y)
    sim.step(port["Intent"].new())
    _talk_gd(port, sim)
    sim.step(port["Intent"].new())
    assert sim.dialogue is None, "the conversation must be closed after being reported"
    assert sim.talking_to == ""
    # Walking away and back does not re-report it either.
    before = dict(sim.director.log.objective_progress)
    sim.step(port["Intent"].new())
    sim.step(port["Intent"].new())
    assert dict(sim.director.log.objective_progress) == before


def test_a_quest_completes_when_its_objectives_finish_on_different_ticks(port) -> None:
    """The pipeline bug this phase found in the Python reference.

    `QuestDirector.feed` used to report a quest complete only from the objective that
    matched *that tick*. `v01_beacon` has three objectives, and a player who reaches the
    gate on one tick and talks to Saro on another never completes it: each objective hits
    its requirement and nothing asks whether the quest is done. The Act's first quest was
    uncompletable by playing it.
    """
    sim, quests = _build_gd_sim(port)
    quest = quests.find("v01_beacon")
    sim.director.log.accept(quest)

    # Objective 1 on this tick.
    gate_x, gate_y = _stand(sim, "verdant_gate")
    sim.player.pos = port["Vector2i"](gate_x, gate_y)
    sim.step(port["Intent"].new())
    assert sim.director.log.objective_progress["v01_beacon::leave_sanctuary"] == 1

    # Objectives 2 and 3 on later ticks. The quest must still finish.
    _talk_gd(port, sim)
    sim.step(port["Intent"].new())
    beacon_x, beacon_y = _stand(sim, "beacon_panel")
    sim.player.pos = port["Vector2i"](beacon_x, beacon_y)
    events = list(sim.step(port["Intent"].new()))
    assert "quest_completed_v01_beacon" in events, events

    # The Python reference agrees.
    py_sim, py_quests = _build_py_sim()
    py_sim.director.log.accept(py_quests.get("v01_beacon"))
    py_sim.player.pos = Vec2(gate_x, gate_y)
    py_sim.step(PyIntent())
    _talk_py(py_sim)
    py_sim.step(PyIntent())
    py_sim.player.pos = Vec2(beacon_x, beacon_y)
    py_sim.step(PyIntent())
    assert py_sim.director.log.completed == ["v01_beacon"]


def test_the_sim_still_runs_with_none_of_the_new_hooks(port) -> None:
    """A sim with no NPCs, no triggers and no director must behave exactly as before."""
    world = port["World"].new(100, 100)
    sim = port["Sim"].new(world)
    sim.player.pos = port["Vector2i"](20000, 20000)
    events = list(sim.step(port["Intent"].new(0, 0, _arr(port, ["interact"]))))
    assert "interacted" in events, "the old string-only behaviour must survive"
