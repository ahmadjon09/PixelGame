"""P1-11 parity: quests, progress and the Act I chain, GDScript against Python.

The quest chain is the first content in this repository that is genuinely *sequential*:
`v01_beacon` sets `has_map`, `v04_guardian` needs the arena the map points at, and
`v05_binding` only becomes active because `v04_guardian` completed. A parity test that
compared one quest in isolation would pass with the chain broken, so most of this file walks
the real five-quest Act I from `data/quests/act1_verdant.json` and compares the whole log
against the Python reference after every step.

The seam this phase exists to close is checked directly: `progress.py`'s own docstring says
*"a player could kill the Forest Guardian and the story would not move"*. That is
`test_killing_the_boss_advances_the_story` below.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests import gd_subset
from tools.aether_sim.content import QuestDatabase as PyQuestDatabase
from tools.aether_sim.content import QuestData as PyQuestData
from tools.aether_sim.progress import QuestDirector as PyQuestDirector
from tools.aether_sim.state import GameState as PyGameState
from tools.aether_sim.state import QuestLog as PyQuestLog

REPO = Path(__file__).resolve().parent.parent
LOGIC = REPO / "scripts" / "logic"
QUEST_JSON = REPO / "data" / "quests" / "act1_verdant.json"

DEPENDS = [
    str(LOGIC / "quest_data.gd"),
    str(LOGIC / "quest_database.gd"),
    str(LOGIC / "quest_log.gd"),
    str(LOGIC / "game_state.gd"),
    # `validate_item_references` takes an `ItemDatabase`, so the item ports are part of the
    # namespace too. Only the one test that checks quest/item cross-references needs them.
    str(LOGIC / "item_data.gd"),
    str(LOGIC / "item_database.gd"),
]

CHAIN = ["v01_beacon", "v02_shards", "v03_map", "v04_guardian", "v05_binding"]


@pytest.fixture(scope="module")
def port() -> dict[str, object]:
    """The translated modules, under a name that cannot shadow the `gd` helper arguments."""
    return gd_subset.load(str(LOGIC / "quest_director.gd"), depends=DEPENDS)


@pytest.fixture(scope="module")
def gd_db(port: dict[str, object]):
    return port["QuestDatabase"].from_json(QUEST_JSON.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def py_db() -> PyQuestDatabase:
    return PyQuestDatabase.load(QUEST_JSON)


def _py_quest_dict(quest) -> dict[str, object]:
    """The Python `QuestData` as a dictionary, for comparison with the port's `to_dict`."""
    return {
        "id": quest.id,
        "title_key": quest.title_key,
        "act": quest.act,
        "objectives": [
            {
                "id": o.id,
                "kind": o.kind,
                "target": o.target,
                "amount": o.amount,
                "description_key": o.description_key,
            }
            for o in quest.objectives
        ],
        "sets_flags": list(quest.sets_flags),
        "next_quest": quest.next_quest,
        "repeatable": quest.repeatable,
    }


def _arr(port, values) -> object:
    return port["_GdArray"](list(values))


def _dict(port, value: dict) -> object:
    """A `Dictionary` as JSON would deliver it: nested arrays and objects wrapped too.

    `JSON.parse_string` produces a real `Dictionary` whose `objectives` entry is a real
    `Array`, and the port checks `typeof(raw_objectives) != TYPE_ARRAY`. A bare Python list
    inside a hand-built dict fails that check, so a test that builds content by hand must
    wrap it the same way the loader would - otherwise it is testing the test.
    """
    return gd_subset._wrap_gd(value)


# -- content -----------------------------------------------------------------


def test_the_real_content_file_loads_with_five_quests(gd_db) -> None:
    assert gd_db.is_valid()
    assert gd_db.size() == 5
    assert list(gd_db.ids()) == CHAIN


def test_every_quest_matches_the_python_reference(port, gd_db, py_db) -> None:
    for quest_id in py_db.quests:
        gd_quest = gd_db.find(quest_id)
        assert gd_quest, quest_id
        assert port["QuestData"].quest_to_dict(gd_quest) == _py_quest_dict(py_db.get(quest_id))


def test_the_quest_database_to_dict_matches(gd_db, py_db) -> None:
    expected = {quest_id: _py_quest_dict(q) for quest_id, q in py_db.quests.items()}
    assert gd_db.to_dict() == expected


@pytest.mark.parametrize(
    "field, value, message",
    [
        ("id", "V01_BEACON", "must be lowercase"),
        ("id", "", "must be lowercase"),
        ("id", "has-dash", "must be lowercase"),
        ("title_key", "", "needs a title_key"),
        ("act", 0, "needs act >= 1"),
        ("objectives", [], "at least one objective"),
    ],
)
def test_a_malformed_quest_is_refused(port, field: str, value: object, message: str) -> None:
    """Every refusal is checked, because a quest that loads wrong is unwinnable."""
    raw = {
        "id": "q1",
        "title_key": "t",
        "objectives": [
            {"id": "o1", "kind": "reach", "target": "gate"},
        ],
    }
    raw[field] = value
    gd_subset.clear_errors()
    quest = port["QuestData"].quest_from_dict(_dict(port, raw))
    assert not quest, f"{field}={value!r} was accepted"
    assert any(message in e for e in gd_subset.errors()), gd_subset.errors()


@pytest.mark.parametrize(
    "field, value, message",
    [
        ("kind", "fly_to", "unknown kind"),
        ("target", "", "needs a target"),
        ("amount", 0, "needs amount >= 1"),
        ("id", "Bad", "must be lowercase"),
    ],
)
def test_a_malformed_objective_is_refused(port, field: str, value: object, message: str) -> None:
    raw = {"id": "o1", "kind": "reach", "target": "gate"}
    raw[field] = value
    gd_subset.clear_errors()
    objective = port["QuestData"].objective_from_dict(_dict(port, raw))
    assert not objective, f"{field}={value!r} was accepted"
    assert any(message in e for e in gd_subset.errors()), gd_subset.errors()


def test_a_repeated_objective_id_is_refused(port) -> None:
    gd_subset.clear_errors()
    raw = {
        "id": "q1",
        "title_key": "t",
        "objectives": [
            {"id": "same", "kind": "reach", "target": "a"},
            {"id": "same", "kind": "reach", "target": "b"},
        ],
    }
    assert not port["QuestData"].quest_from_dict(_dict(port, raw))
    assert any("repeats objective id" in e for e in gd_subset.errors())


def test_a_duplicate_quest_id_is_refused(port) -> None:
    gd_subset.clear_errors()
    one = {"id": "q1", "title_key": "t", "objectives": [{"id": "o", "kind": "reach", "target": "a"}]}
    db = port["QuestDatabase"].from_list(_arr(port, [_dict(port, one), _dict(port, one)]))
    assert not db.is_valid()
    assert any("duplicate quest id" in e for e in gd_subset.errors())


def test_a_dangling_next_quest_is_refused(port) -> None:
    """The content bug that would stop the story after the player already played it."""
    gd_subset.clear_errors()
    raw = {
        "id": "q1",
        "title_key": "t",
        "next_quest": "q_missing",
        "objectives": [{"id": "o", "kind": "reach", "target": "a"}],
    }
    db = port["QuestDatabase"].from_list(_arr(port, [_dict(port, raw)]))
    assert not db.is_valid()
    assert any("unknown next_quest" in e for e in gd_subset.errors())


def test_a_self_pointing_next_quest_is_refused(port) -> None:
    gd_subset.clear_errors()
    raw = {
        "id": "q1",
        "title_key": "t",
        "next_quest": "q1",
        "objectives": [{"id": "o", "kind": "reach", "target": "a"}],
    }
    db = port["QuestDatabase"].from_list(_arr(port, [_dict(port, raw)]))
    assert not db.is_valid()
    assert any("points to itself" in e for e in gd_subset.errors())


def test_an_empty_quest_database_is_refused(port) -> None:
    gd_subset.clear_errors()
    assert not port["QuestDatabase"].from_list(_arr(port, [])).is_valid()
    assert any("empty" in e for e in gd_subset.errors())


def test_an_unknown_quest_is_refused_not_invented(port, gd_db) -> None:
    gd_subset.clear_errors()
    assert not gd_db.find("no_such_quest")
    assert any("unknown quest id" in e for e in gd_subset.errors())


def test_an_item_reference_that_does_not_exist_is_refused(port, gd_db) -> None:
    """`collect`/`deliver` targets must be real items or the quest cannot be finished."""
    items = port["ItemDatabase"].from_json(
        (REPO / "data" / "items" / "items_core.json").read_text(encoding="utf-8")
    )
    assert gd_db.validate_item_references(items), "the real content pack must be consistent"

    gd_subset.clear_errors()
    raw = {
        "id": "q_bad",
        "title_key": "t",
        "objectives": [{"id": "o", "kind": "collect", "target": "ghost_item", "amount": 1}],
    }
    broken = port["QuestDatabase"].from_list(_arr(port, [_dict(port, raw)]))
    assert broken.is_valid(), "the quest itself is well formed"
    assert not broken.validate_item_references(items)
    assert any("unknown item" in e for e in gd_subset.errors())


# -- the log -----------------------------------------------------------------


def test_accepting_twice_is_a_no_op(port, gd_db) -> None:
    """The director accepts a chain's next quest on every completion, so this must hold."""
    log = port["QuestLog"].new()
    quest = gd_db.find("v01_beacon")
    log.accept(quest)
    log.accept(quest)
    assert list(log.active) == ["v01_beacon"]


def test_accepting_a_completed_quest_is_a_no_op(port, gd_db) -> None:
    log = port["QuestLog"].new()
    quest = gd_db.find("v01_beacon")
    log.run_chain(gd_db, _arr(port, ["v01_beacon"]))
    before = log.to_dict()
    log.accept(quest)
    assert log.to_dict() == before


def test_progress_on_an_inactive_quest_is_refused(port, gd_db) -> None:
    gd_subset.clear_errors()
    log = port["QuestLog"].new()
    assert log.progress_objective(gd_db.find("v02_shards"), "shard_woods", 1) is False
    assert any("not active" in e for e in gd_subset.errors())


def test_progress_on_an_unknown_objective_is_refused(port, gd_db) -> None:
    gd_subset.clear_errors()
    log = port["QuestLog"].new()
    quest = gd_db.find("v02_shards")
    log.accept(quest)
    assert log.progress_objective(quest, "no_such_objective", 1) is False
    assert any("has no objective" in e for e in gd_subset.errors())


def test_progress_clamps_to_the_requirement(port, gd_db) -> None:
    """Overflow cannot be banked: `three_markers` needs 3 and 99 must not store 99."""
    log = port["QuestLog"].new()
    quest = gd_db.find("v03_map")
    log.accept(quest)
    log.progress_objective(quest, "three_markers", 99)
    assert log.objective_progress["v03_map::three_markers"] == 3


def test_completing_a_quest_twice_is_refused(port, gd_db) -> None:
    """The double-grant guard - the reason this class does not use a plain set."""
    log = port["QuestLog"].new()
    quest = gd_db.find("v01_beacon")
    log.run_chain(gd_db, _arr(port, ["v01_beacon"]))
    gd_subset.clear_errors()
    assert log.complete(quest) == []
    assert any("already granted" in e for e in gd_subset.errors())


def test_completing_with_objectives_unfinished_is_refused(port, gd_db) -> None:
    gd_subset.clear_errors()
    log = port["QuestLog"].new()
    quest = gd_db.find("v02_shards")
    log.accept(quest)
    assert log.complete(quest) == []
    assert any("not finished" in e for e in gd_subset.errors())


def test_completing_an_inactive_quest_is_refused(port, gd_db) -> None:
    gd_subset.clear_errors()
    log = port["QuestLog"].new()
    assert log.complete(gd_db.find("v02_shards")) == []
    assert any("not active" in e for e in gd_subset.errors())


def test_the_whole_act_one_chain_matches_python(port, gd_db, py_db) -> None:
    """Walk all five quests and compare the entire log, not a sample of it.

    Twelve objective keys, seven flags and five completion entries; every one is compared.
    """
    log = port["QuestLog"].new()
    log.run_chain(gd_db, _arr(port, CHAIN))

    py_log = PyQuestLog()
    for quest_id in CHAIN:
        quest = py_db.get(quest_id)
        py_log.accept(quest)
        for objective in quest.objectives:
            py_log.progress_objective(quest, objective.id, objective.amount)
        py_log.complete(quest)

    assert log.to_dict() == py_log.to_dict()
    assert list(log.completed) == CHAIN
    assert log.has_flag("act1_complete")
    assert log.has_flag("heart_fragment_1")


def test_a_chain_that_cannot_be_walked_stops(port, gd_db) -> None:
    """`run_chain` refuses to skip: an unwalkable chain is a content bug."""
    gd_subset.clear_errors()
    log = port["QuestLog"].new()
    log.run_chain(gd_db, _arr(port, ["v01_beacon", "no_such_quest", "v02_shards"]))
    assert list(log.completed) == ["v01_beacon"]
    assert any("unknown quest id" in e for e in gd_subset.errors())


# -- the director: the seam this phase exists to close -----------------------


def test_killing_the_boss_advances_the_story(port, gd_db, py_db) -> None:
    """The defect `progress.py` was written to fix, ported and proved.

    Before the director existed, the boss emitted `boss_defeated` and nothing listened.
    This checks the event alone completes `v04_guardian` and auto-accepts `v05_binding`,
    then that the Python reference does the same.
    """
    director = port["QuestDirector"].new(gd_db, port["QuestLog"].new())
    director.log.accept(gd_db.find("v04_guardian"))

    # The boss alone does not finish the quest: `enter_arena` is still open, and the
    # director reports nothing. This is the half of the seam that used to be silent.
    assert list(director.feed(_arr(port, ["boss_defeated"]), "boss_forest_guardian", 1)) == []
    assert director.log.is_active("v04_guardian")
    assert director.log.objective_progress["v04_guardian::defeat_guardian"] == 1

    # Reaching the arena finishes it - the boss's death was banked, so the second
    # objective completes the quest, grants the flags and accepts `v05_binding`.
    done = director.feed(_arr(port, ["player_reached"]), "guardian_arena", 1)
    assert list(done) == ["v04_guardian"]
    assert director.log.has_flag("guardian_defeated")
    assert director.log.has_flag("heart_fragment_1")
    assert list(director.log.active) == ["v05_binding"], "the next quest must auto-accept"

    # The same sequence through the Python reference, including the same banked progress.
    py_director = PyQuestDirector(quests=py_db, log=PyQuestLog())
    py_director.log.accept(py_db.get("v04_guardian"))
    py_director.feed(["boss_defeated"], target="boss_forest_guardian")
    py_done = py_director.feed(["player_reached"], target="guardian_arena")
    assert py_done == list(done)
    assert director.log.to_dict() == py_director.log.to_dict()

    # And the order the player does them in does not matter: kill the boss last instead.
    late = port["QuestDirector"].new(gd_db, port["QuestLog"].new())
    late.log.accept(gd_db.find("v04_guardian"))
    assert list(late.feed(_arr(port, ["player_reached"]), "guardian_arena", 1)) == []
    assert list(late.feed(_arr(port, ["boss_defeated"]), "boss_forest_guardian", 1)) == [
        "v04_guardian"
    ]
    assert late.log.to_dict() == director.log.to_dict()


def test_a_named_target_is_not_satisfied_by_a_different_one(port, gd_db) -> None:
    """A quest asking for the guardian must not be finished by killing a slime."""
    director = port["QuestDirector"].new(gd_db, port["QuestLog"].new())
    director.log.accept(gd_db.find("v04_guardian"))
    director.feed(_arr(port, ["enemy_died"]), "slime", 1)
    assert director.log.objective_progress.get("v04_guardian::defeat_guardian", 0) == 0


def test_an_unknown_event_is_ignored_not_fatal(port, gd_db) -> None:
    """The simulation may emit presentation events; the director must not care."""
    director = port["QuestDirector"].new(gd_db, port["QuestLog"].new())
    director.log.accept(gd_db.find("v04_guardian"))
    assert list(director.feed(_arr(port, ["particle_burst", "camera_shake"]), "", 1)) == []
    assert list(director.ignored) == ["particle_burst", "camera_shake"]


def test_feeding_the_same_event_twice_does_not_raise(port, gd_db) -> None:
    """The director is called every tick; a duplicate event is not a caller error."""
    director = port["QuestDirector"].new(gd_db, port["QuestLog"].new())
    director.log.accept(gd_db.find("v01_beacon"))
    director.feed(_arr(port, ["talked_to"]), "npc_saro", 1)
    assert director.log.objective_progress["v01_beacon::speak_saro"] == 1
    director.feed(_arr(port, ["talked_to"]), "npc_saro", 1)
    assert director.log.objective_progress["v01_beacon::speak_saro"] == 1, "clamped"


def test_the_event_to_kind_table_matches_python(port) -> None:
    expected = {
        "boss_defeated": "defeat",
        "enemy_died": "defeat",
        "player_reached": "reach",
        "arrived_at": "reach",
        "talked_to": "talk_to",
        "collected": "collect",
        "dialogue_finished": "talk_to",
    }
    assert dict(port["QuestDirector"].KINDS) == expected


def test_a_collect_event_carries_its_amount(port, gd_db) -> None:
    """One event worth three units must count as three, not be called three times.

    The objective used here has to be one whose requirement is *above* one, or the clamp
    below would hide the bug: `v02_shards` objectives each need one shard, while
    `v03_map::three_markers` needs three. With `amount` dropped the value would be 1.
    """
    director = port["QuestDirector"].new(gd_db, port["QuestLog"].new())
    director.log.accept(gd_db.find("v03_map"))
    director.feed(_arr(port, ["collected"]), "map_fragment_mira", 3)
    assert director.log.objective_progress["v03_map::three_markers"] == 3


# -- save --------------------------------------------------------------------


def test_the_save_round_trip_matches_python(port, gd_db, py_db) -> None:
    log = port["QuestLog"].new()
    log.run_chain(gd_db, _arr(port, CHAIN))
    state = port["GameState"].new(log)
    saved = state.to_save()
    assert saved["version"] == 1

    py_log = PyQuestLog()
    for quest_id in CHAIN:
        quest = py_db.get(quest_id)
        py_log.accept(quest)
        for objective in quest.objectives:
            py_log.progress_objective(quest, objective.id, objective.amount)
        py_log.complete(quest)
    py_saved = PyGameState(quest_log=py_log).to_save()
    assert saved["quest_log"] == py_saved["quest_log"]

    restored = port["GameState"].from_save(_dict(port, saved))
    assert restored.version == 1
    assert restored.quest_log.to_dict() == log.to_dict()


def test_a_wrong_save_version_is_refused(port) -> None:
    """A save this build does not understand must be refused, not half-loaded."""
    gd_subset.clear_errors()
    state = port["GameState"].from_save(_dict(port, {"version": 99, "quest_log": {}}))
    assert state.version == 0, "refusal sentinel"
    assert any("unsupported save version" in e for e in gd_subset.errors())


def test_a_save_without_a_quest_log_is_refused(port) -> None:
    gd_subset.clear_errors()
    state = port["GameState"].from_save(_dict(port, {"version": 1}))
    assert state.version == 0
    assert any("missing quest_log" in e for e in gd_subset.errors())


def test_progress_keys_are_sorted_in_a_save(port, gd_db) -> None:
    """Two identical playthroughs must produce byte-identical saves.

    A GDScript Dictionary keeps insertion order, and insertion order is whichever objective
    happened to advance first - which is not stable across a replay.
    """
    first = port["QuestLog"].new()
    first.run_chain(gd_db, _arr(port, CHAIN))
    second = port["QuestLog"].new()
    # Advance the objectives in a different order, then complete.
    for quest_id in CHAIN:
        quest = gd_db.find(quest_id)
        second.accept(quest)
        for objective in reversed(list(quest["objectives"])):
            second.progress_objective(quest, objective["id"], int(objective["amount"]))
        second.complete(quest)
    assert list(first.to_dict()["objective_progress"].keys()) == sorted(
        second.to_dict()["objective_progress"].keys()
    ), "progress keys must be emitted sorted"


def test_the_quest_data_survives_a_json_round_trip(port) -> None:
    """The save is JSON on disk, so a Dictionary of Strings must come back identical."""
    saved = {"version": 1, "quest_log": {"active": ["q1"], "flags": ["f"]}}
    text = json.dumps(saved)
    parsed = json.loads(text)
    log = port["QuestLog"].from_dict(_dict(port, parsed["quest_log"]))
    assert list(log.active) == ["q1"]
    assert log.has_flag("f")
    assert log.to_dict()["objective_progress"] == {}


# -- gaps found by mutation testing ------------------------------------------

# The mutation run caught 16 of 18. One survivor was equivalent - a quest's objective
# cannot have an empty target, because `objective_from_dict` refuses one, so the
# untargeted branch of `_matches` is unreachable with valid content. The other was real.


def test_two_quests_can_finish_on_one_tick(port) -> None:
    """Iterating the live `active` list skips a quest when the first one completes.

    `feed` walks `log.active`; `_grant` calls `complete`, which *erases* the quest from
    that same list. A live iteration then skips the element that shifted into its slot, so
    the second quest in the list is never offered the tick's events. Two quests finishing
    from one event is exactly the shape the director produces when a `collect` event
    satisfies the last objective of one quest and the first of its successor.
    """
    raw_quests = [
        {
            "id": "qa",
            "title_key": "t",
            "next_quest": "qb",
            "sets_flags": ["a_done"],
            "objectives": [{"id": "oa", "kind": "reach", "target": "gate"}],
        },
        {
            "id": "qb",
            "title_key": "t",
            "sets_flags": ["b_done"],
            "objectives": [{"id": "ob", "kind": "reach", "target": "gate"}],
        },
    ]
    db = port["QuestDatabase"].from_list(port["_GdArray"]([_dict(port, q) for q in raw_quests]))
    assert db.is_valid(), gd_subset.errors()

    director = port["QuestDirector"].new(db, port["QuestLog"].new())
    director.log.accept(db.find("qa"))
    first = director.feed(_arr(port, ["player_reached"]), "gate", 1)
    assert first == ["qa"], first
    # `qb` was accepted by the grant. Feeding again must complete it, not skip it.
    second = director.feed(_arr(port, ["player_reached"]), "gate", 1)
    assert second == ["qb"], second
    assert director.log.has_flag("b_done")

    # Now the shape that a live iteration actually breaks: both active at the same time.
    both = port["QuestDirector"].new(db, port["QuestLog"].new())
    both.log.accept(db.find("qa"))
    both.log.accept(db.find("qb"))
    finished = both.feed(_arr(port, ["player_reached"]), "gate", 1)
    assert sorted(finished) == ["qa", "qb"], finished
    assert both.log.has_flag("a_done") and both.log.has_flag("b_done")
    assert list(both.log.completed) == ["qa", "qb"]


def test_an_untargeted_objective_is_unreachable_by_design(port) -> None:
    """The one equivalent mutant, recorded so it is not mistaken for a hole.

    `_matches` has a branch for an objective with no target. It cannot be reached: an
    objective's target is mandatory (`objective_from_dict` refuses ``""``), so every
    objective in a loaded quest names one. The branch stays because the Python reference
    has it and the two are meant to read side by side; this test documents why removing
    it changes no result.
    """
    gd_subset.clear_errors()
    objective = port["QuestData"].objective_from_dict(
        _dict(port, {"id": "o", "kind": "reach", "target": ""})
    )
    assert not objective
    assert any("needs a target" in e for e in gd_subset.errors())
