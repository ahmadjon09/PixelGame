"""P6-02: killing the boss must actually complete the story quest.

Every piece existed: `BossFight` emits `boss_defeated`, `v04_guardian` declares a
`defeat` objective on `boss_forest_guardian`, `QuestLog.complete()` sets
`guardian_defeated`. Nothing connected them, so a player could kill the Forest
Guardian and the quest never advanced.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tools.aether_sim.content import QuestDatabase
from tools.aether_sim.intent import Intent
from tools.aether_sim.progress import QuestDirector
from tools.aether_sim.state import QuestLog

ROOT = Path(__file__).resolve().parent.parent
QUESTS = QuestDatabase.load(ROOT / "data" / "quests" / "act1_verdant.json")


def _director(*accepted: str) -> QuestDirector:
    log = QuestLog()
    for quest_id in accepted:
        log.accept(QUESTS.get(quest_id))
    return QuestDirector(quests=QUESTS, log=log)


def test_boss_defeat_completes_the_guardian_quest() -> None:
    director = _director("v04_guardian")
    # v04 has two objectives: reach the arena, then kill the guardian.
    director.feed(["player_reached"], target="guardian_arena")
    completed = director.feed(["boss_defeated"], target="boss_forest_guardian")

    assert completed == ["v04_guardian"]
    assert "v04_guardian" in director.log.completed
    assert director.log.has_flag("guardian_defeated")


def test_a_slime_does_not_complete_the_guardian_quest() -> None:
    """Objectives are matched on their target, not on 'some enemy died'."""
    director = _director("v04_guardian")
    director.log.progress_objective(QUESTS.get("v04_guardian"), "enter_arena")

    completed = director.feed(["enemy_died"], target="slime")

    assert completed == []
    assert not director.log.has_flag("guardian_defeated")


def test_completing_a_quest_accepts_its_successor() -> None:
    director = _director("v04_guardian")
    director.log.progress_objective(QUESTS.get("v04_guardian"), "enter_arena")
    director.feed(["boss_defeated"], target="boss_forest_guardian")

    assert director.log.is_active("v05_binding"), "the next quest was never offered"


def test_feeding_the_same_event_twice_does_not_double_grant() -> None:
    director = _director("v04_guardian")
    director.log.progress_objective(QUESTS.get("v04_guardian"), "enter_arena")
    director.feed(["boss_defeated"], target="boss_forest_guardian")

    completed = director.feed(["boss_defeated"], target="boss_forest_guardian")

    assert completed == [], "the same kill completed the quest a second time"


def test_unrelated_events_are_ignored_without_raising() -> None:
    director = _director("v04_guardian")
    assert director.feed(["blocked_x", "attacked", "dashed"]) == []
    assert not director.log.completed


def test_objectives_are_target_specific_by_construction() -> None:
    """There is no such thing as a target-less objective in this content model.

    `ObjectiveData.target` is a required string, so the director does not need an
    "any target" branch - and adding one would have been dead code that looks like
    a feature. This test pins the assumption so the two stay in step.
    """
    from tools.aether_sim.content import ObjectiveData

    with pytest.raises(TypeError):
        ObjectiveData(id="x", kind="defeat")  # type: ignore[call-arg]


def test_director_advances_through_the_whole_act_one_chain() -> None:
    """The story gate that matters: Act I can actually be finished."""
    director = QuestDirector(quests=QUESTS, log=QuestLog())
    director.log.accept(QUESTS.get("v01_beacon"))

    # The director accepts the successor itself; the test only drives events.
    _EVENT_FOR = {"defeat": "boss_defeated", "reach": "player_reached",
                  "talk_to": "talked_to", "collect": "collected"}
    for _ in range(10):  # bounded, so a stuck chain fails instead of hanging
        active = list(director.log.active)
        if not active:
            break
        quest = QUESTS.get(active[0])
        for objective in quest.objectives:
            director.feed(
                [_EVENT_FOR[objective.kind]],
                target=objective.target,
                amount=objective.amount,
            )

    assert "v01_beacon" in director.log.completed
    assert "v04_guardian" in director.log.completed, "the guardian gate was never passed"
    assert director.log.has_flag("guardian_defeated")
    assert "act1_complete" in director.log.flags or "v05_binding" in director.log.completed


# -- the director wired into the simulation --------------------------------


def _boss_sim_with_director(quest_id: str = "v04_guardian"):
    """A Sim, a live boss fight, and a director holding one active quest."""
    from tools.aether_sim.boss import BossFight, apply_damage
    from tools.aether_sim.combat import Combatant
    from tools.aether_sim.sim import Sim
    from tools.aether_sim.vitals import Vitals
    from tools.aether_sim.vec import Vec2
    from tools.aether_sim.world import TILE_MILLI

    centre = Vec2(10 * TILE_MILLI, 10 * TILE_MILLI)
    fight = BossFight(
        body=Combatant(
            name="boss_forest_guardian",
            vitals=Vitals(max_health=200, health=200),
            pos=centre,
            body_id=99,
        ),
        arena_center=centre,
    )
    fight.begin()
    log = QuestLog()
    log.accept(QUESTS.get(quest_id))
    sim = Sim()
    sim.boss = fight
    sim.award_loot = False
    sim.vitals = Vitals()
    sim.director = QuestDirector(quests=QUESTS, log=log)
    return sim, fight, log, apply_damage


def test_killing_the_boss_in_the_sim_completes_the_quest() -> None:
    """The whole story hook: a boss kill must move the quest, not just log it."""
    sim, fight, log, apply_damage = _boss_sim_with_director()
    log.progress_objective(QUESTS.get("v04_guardian"), "enter_arena")

    apply_damage(fight, 10_000)
    events = sim.step(Intent())

    assert "boss_defeated" in events
    assert "quest_completed_v04_guardian" in events
    assert "v04_guardian" in log.completed
    assert log.has_flag("guardian_defeated")


def test_the_next_quest_is_offered_after_the_guardian() -> None:
    sim, fight, log, apply_damage = _boss_sim_with_director()
    log.progress_objective(QUESTS.get("v04_guardian"), "enter_arena")
    apply_damage(fight, 10_000)
    sim.step(Intent())

    assert log.is_active("v05_binding"), "the story stopped after the boss"


def test_the_quest_is_not_completed_twice_by_repeated_ticks() -> None:
    sim, fight, log, apply_damage = _boss_sim_with_director()
    log.progress_objective(QUESTS.get("v04_guardian"), "enter_arena")
    apply_damage(fight, 10_000)
    sim.step(Intent())

    later: list[str] = []
    for _ in range(30):
        later.extend(sim.step(Intent()))

    assert "quest_completed_v04_guardian" not in later


def test_a_sim_without_a_director_still_runs() -> None:
    """Quest wiring is optional: the movement scenarios must not need it."""
    from tools.aether_sim.sim import Sim

    sim = Sim()
    for _ in range(30):
        sim.step(Intent())
    assert sim.tick == 30


# -- pickups feed collect objectives ---------------------------------------


def test_collecting_shards_completes_the_shard_quest() -> None:
    """`collect` objectives were mapped but nothing ever emitted the event."""
    from tools.aether_sim.loot import Pickup
    from tools.aether_sim.sim import Sim
    from tools.aether_sim.inventory import Inventory
    from tools.aether_sim.content import ItemDatabase

    items = ItemDatabase.load(ROOT / "data" / "items" / "items_core.json")
    log = QuestLog()
    log.accept(QUESTS.get("v02_shards"))
    sim = Sim()
    sim.place_player_at_tile(9, 5)
    sim.items = items
    sim.rng = __import__("random").Random(2)
    sim.inventory = Inventory(items=items, capacity=12)
    sim.director = QuestDirector(quests=QUESTS, log=log)

    for shard in ("shard_woods", "shard_ruins", "shard_river"):
        sim.pickups.append(Pickup(item_id=shard, count=1, pos=sim.player.pos))
    for _ in range(5):
        sim.step(Intent())

    assert "v02_shards" in log.completed
    assert log.has_flag("has_three_shards")
    assert log.is_active("v03_map"), "the next quest was never offered"


def test_a_single_shard_does_not_complete_the_shard_quest() -> None:
    from tools.aether_sim.content import ItemDatabase
    from tools.aether_sim.inventory import Inventory
    from tools.aether_sim.loot import Pickup
    from tools.aether_sim.sim import Sim

    items = ItemDatabase.load(ROOT / "data" / "items" / "items_core.json")
    log = QuestLog()
    log.accept(QUESTS.get("v02_shards"))
    sim = Sim()
    sim.place_player_at_tile(9, 5)
    sim.items = items
    sim.rng = __import__("random").Random(3)
    sim.inventory = Inventory(items=items, capacity=12)
    sim.director = QuestDirector(quests=QUESTS, log=log)

    sim.pickups.append(Pickup(item_id="shard_woods", count=1, pos=sim.player.pos))
    for _ in range(5):
        sim.step(Intent())

    assert "v02_shards" not in log.completed
    assert log.objective_progress.get("v02_shards::shard_woods") == 1


def test_picking_up_an_unrelated_item_does_not_advance_the_shard_quest() -> None:
    from tools.aether_sim.content import ItemDatabase
    from tools.aether_sim.inventory import Inventory
    from tools.aether_sim.loot import Pickup
    from tools.aether_sim.sim import Sim

    items = ItemDatabase.load(ROOT / "data" / "items" / "items_core.json")
    log = QuestLog()
    log.accept(QUESTS.get("v02_shards"))
    sim = Sim()
    sim.place_player_at_tile(9, 5)
    sim.items = items
    sim.rng = __import__("random").Random(4)
    sim.inventory = Inventory(items=items, capacity=12)
    sim.director = QuestDirector(quests=QUESTS, log=log)

    sim.pickups.append(Pickup(item_id="wood_bundle", count=1, pos=sim.player.pos))
    for _ in range(5):
        sim.step(Intent())

    assert not log.objective_progress, f"wood advanced a shard quest: {log.objective_progress}"


# -- dialogue feeds talk_to objectives --------------------------------------


def _walk_to_end(runner, limit: int = 60) -> None:
    """Drive a dialogue runner to its end, taking the first visible choice."""
    for _ in range(limit):
        if runner.finished:
            return
        runner.advance()
        if runner.finished:
            return
        choices = runner.visible_choices()
        if choices:
            runner.choose(choices[0].id)
    raise AssertionError("the dialogue never finished; the test would silently pass")


def test_talking_to_saro_satisfies_speak_saro() -> None:
    """`talk_to` was the last kind with no producer anywhere in the game."""
    from tools.aether_sim.dialogue import load_dialogue_tree, DialogueRunner
    from tools.aether_sim.sim import Sim

    tree = load_dialogue_tree(ROOT / "data" / "dialogue" / "npc_saro_act1.json")
    runner = DialogueRunner(tree=tree)
    log = QuestLog()
    log.accept(QUESTS.get("v01_beacon"))
    sim = Sim()
    sim.director = QuestDirector(quests=QUESTS, log=log)
    sim.dialogue = runner

    _walk_to_end(runner)
    assert runner.completed_event() == "talked_to"
    sim.step(Intent())

    assert log.objective_progress.get("v01_beacon::speak_saro") == 1


def test_an_unfinished_conversation_advances_nothing() -> None:
    from tools.aether_sim.dialogue import load_dialogue_tree, DialogueRunner
    from tools.aether_sim.sim import Sim

    tree = load_dialogue_tree(ROOT / "data" / "dialogue" / "npc_saro_act1.json")
    runner = DialogueRunner(tree=tree)
    log = QuestLog()
    log.accept(QUESTS.get("v01_beacon"))
    sim = Sim()
    sim.director = QuestDirector(quests=QUESTS, log=log)
    sim.dialogue = runner

    runner.advance()  # one line only
    assert not runner.finished
    sim.step(Intent())

    assert log.objective_progress.get("v01_beacon::speak_saro", 0) == 0


def test_saro_does_not_satisfy_a_mira_objective() -> None:
    from tools.aether_sim.dialogue import load_dialogue_tree, DialogueRunner
    from tools.aether_sim.sim import Sim

    tree = load_dialogue_tree(ROOT / "data" / "dialogue" / "npc_saro_act1.json")
    runner = DialogueRunner(tree=tree)
    log = QuestLog()
    log.accept(QUESTS.get("v03_map"))  # needs npc_mira
    sim = Sim()
    sim.director = QuestDirector(quests=QUESTS, log=log)
    sim.dialogue = runner

    _walk_to_end(runner)
    sim.step(Intent())

    assert log.objective_progress.get("v03_map::find_mira", 0) == 0


def test_dialogue_completion_is_not_counted_twice() -> None:
    """A finished runner keeps reporting; the quest must only count it once."""
    from tools.aether_sim.dialogue import load_dialogue_tree, DialogueRunner
    from tools.aether_sim.sim import Sim

    tree = load_dialogue_tree(ROOT / "data" / "dialogue" / "npc_saro_act1.json")
    runner = DialogueRunner(tree=tree)
    log = QuestLog()
    log.accept(QUESTS.get("v01_beacon"))
    sim = Sim()
    sim.director = QuestDirector(quests=QUESTS, log=log)
    sim.dialogue = runner

    _walk_to_end(runner)
    for _ in range(10):
        sim.step(Intent())

    assert log.objective_progress.get("v01_beacon::speak_saro") == 1
