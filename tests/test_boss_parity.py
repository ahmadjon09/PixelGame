"""P1-13 parity: the Forest Guardian and the `v04_guardian` gate.

P1-12 closed the story seam from the first quest to the second. It left `v04_guardian`
standing exactly where P1-11 left it: the quest declares a `defeat` objective on
`boss_forest_guardian`, and **nothing in GDScript could defeat it.** `sim.gd` had no `boss`
field at all, so Act I could be played from `v01` to `v03` and then stopped dead at the
arena. The player walks to the guardian's clearing, the trigger fires, and the boss does not
exist.

This file ports `boss.py` and proves it three ways, in the same shape as P1-12:

1. **The controller**, tick for tick against the Python reference - 260 ticks of a real
   fight, including the phase change at 50% health and the `bank_claim` pattern that only
   exists in phase two.
2. **The refusals** - a boss with no body, an arena with no radius, a negative swing.
3. **The pipeline** - `sim.gd` running the fight and the quest completing from a death the
   simulation itself reported.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests import gd_subset
from tools.aether_sim.boss import BossFight as PyBoss
from tools.aether_sim.boss import apply_damage as py_apply_damage
from tools.aether_sim.combat import Combatant as PyCombatant
from tools.aether_sim.content import QuestDatabase as PyQuestDatabase
from tools.aether_sim.intent import Intent as PyIntent
from tools.aether_sim.progress import QuestDirector as PyDirector
from tools.aether_sim.sim import Sim as PySim
from tools.aether_sim.state import QuestLog as PyQuestLog
from tools.aether_sim.triggers import TriggerMap as PyTriggerMap
from tools.aether_sim.vec import Vec2
from tools.aether_sim.vitals import Vitals as PyVitals
from tools.aether_sim.worldgen import VERDANT_ANCHORS, generate_verdant

REPO = Path(__file__).resolve().parent.parent
LOGIC = REPO / "scripts" / "logic"

DEPENDS = [
    str(LOGIC / name)
    for name in (
        "world.gd", "vec2i.gd", "player_actor.gd", "animation.gd", "vitals.gd",
        "intent.gd", "enemy.gd", "enemy_profile.gd", "combatant.gd", "combat.gd",
        "boss.gd", "npc.gd", "npc_roster.gd", "trigger_zone.gd", "trigger_map.gd",
        "dialogue.gd", "dialogue_tree.gd", "quest_data.gd", "quest_database.gd",
        "quest_log.gd", "quest_director.gd",
    )
]

QUESTS = PyQuestDatabase.load(REPO / "data" / "quests" / "act1_verdant.json")
ISLAND = generate_verdant(100, 100)
PY_WORLD = ISLAND.to_world()
ARENA = {a.id: a for a in VERDANT_ANCHORS}["guardian_arena"]
ARENA_X = ARENA.tile_x * 16000 + 8000
ARENA_Y = ARENA.tile_y * 16000 + 8000


@pytest.fixture(scope="module")
def port() -> dict[str, object]:
    return gd_subset.load(str(LOGIC / "sim.gd"), depends=DEPENDS)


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


def _gd_boss(port, health: int = 200):
    body = port["Combatant"].new(
        "boss_forest_guardian",
        port["Vitals"].new(health, health),
        port["Vector2i"](ARENA_X, ARENA_Y),
        8000,
        99,
    )
    return port["BossFight"].new(body, port["Vector2i"](ARENA_X, ARENA_Y))


def _py_boss(health: int = 200):
    body = PyCombatant(
        name="boss_forest_guardian",
        vitals=PyVitals(max_health=health, health=health),
        pos=Vec2(ARENA_X, ARENA_Y),
        body_id=99,
    )
    return PyBoss(body=body, arena_center=Vec2(ARENA_X, ARENA_Y))


# -- the controller ----------------------------------------------------------


def test_the_arena_is_ten_tiles_and_matches_python(port) -> None:
    """A one-tile arena is a corridor; a hundred-tile one is not a fight."""
    assert port["BossFight"].DEFAULT_ARENA_RADIUS == _py_boss().arena_radius == 160_000


def test_the_phase_change_threshold_is_matched(port) -> None:
    assert port["BossFight"].PHASE_CHANGE_AT == 50


def test_a_fresh_fight_does_not_tick(port) -> None:
    """`tick` before `begin` is a programming error, not a fight with no arena."""
    fight = _gd_boss(port)
    gd_subset.clear_errors()
    assert list(fight.tick(port["Vector2i"](ARENA_X, ARENA_Y))) == []
    assert any("before begin()" in e for e in gd_subset.errors()), gd_subset.errors()


def test_begin_locks_the_arena(port) -> None:
    fight = _gd_boss(port)
    fight.begin()
    assert fight.arena_locked is True
    assert fight.phase == port["BossFight"].PHASE_ROOTS
    assert sorted(fight.events) == ["boss_arena_locked", "boss_fight_started"]


def test_begin_is_idempotent(port) -> None:
    """Pressing the arena trigger twice must not restart the fight."""
    fight = _gd_boss(port)
    fight.begin()
    fight.phase_ticks = 17
    fight.begin()
    assert fight.phase_ticks == 17, "a second begin() restarted the fight"


def test_a_defeated_fight_cannot_begin_again(port) -> None:
    fight = _gd_boss(port)
    fight.begin()
    port["BossFight"].apply_damage(fight, 10_000)
    assert fight.defeated is True
    gd_subset.clear_errors()
    fight.begin()
    assert any("defeated fight" in e for e in gd_subset.errors()), gd_subset.errors()


def test_a_260_tick_fight_matches_python_event_for_event(port) -> None:
    """The strongest claim about the controller.

    Two hundred and sixty ticks of a real fight: the 40-tick breather, the first
    `slam` telegraph and its landing, a `thorn_line`, then a hit that drops the Guardian
    through 50% and into phase two - where the cycle gains `bank_claim` and the breather
    shortens. Every tick's event list is compared. A phase that changed one tick early, a
    telegraph one tick short, or a pattern index off by one changes the sequence.
    """
    gd_fight = _gd_boss(port)
    py_fight = _py_boss()
    gd_fight.begin()
    py_fight.begin()

    for tick in range(260):
        if tick == 120:
            # 101 damage leaves 99 of 200 - below the 50% line, so the next tick must
            # announce the phase change.
            gd_events = port["BossFight"].apply_damage(gd_fight, 101)
            py_events = py_apply_damage(py_fight, 101)
            assert list(gd_events) == py_events, f"the damage frame differs at {tick}"
            continue
        gd_events = list(gd_fight.tick(port["Vector2i"](ARENA_X, ARENA_Y)))
        py_events = py_fight.tick(Vec2(ARENA_X, ARENA_Y))
        assert gd_events == py_events, f"tick {tick} differs"

    assert gd_fight.phase == py_fight.phase.value == "storm"
    assert gd_fight.pattern_index == py_fight.pattern_index
    assert gd_fight.safe_gap() == py_fight.safe_gap()


def test_phase_two_adds_a_pattern_rather_than_only_numbers(port) -> None:
    """The doc's rule: the phase change changes the *pattern set*.

    If phase two only hit harder, the fight would be the same fight played faster and the
    player would have no new thing to read. `bank_claim` - three lanes, one gap - must
    appear only once the Guardian is below half health.
    """
    fight = _gd_boss(port)
    fight.begin()
    seen: list[str] = []
    for _ in range(200):
        for event in fight.tick(port["Vector2i"](ARENA_X, ARENA_Y)):
            seen.append(str(event))
    # `not any`: the claim is that phase one does *not* offer it. Written the other way
    # round first, and the assertion passed the failing case's message along with it.
    assert not any(e == "boss_telegraph_bank_claim" for e in seen), (
        f"phase one offered bank_claim: {[e for e in seen if 'bank' in e]}"
    )

    fight = _gd_boss(port)
    fight.begin()
    fight.body.vitals.take_damage(101)  # force phase two immediately
    seen = []
    for _ in range(200):
        for event in fight.tick(port["Vector2i"](ARENA_X, ARENA_Y)):
            seen.append(str(event))
    assert any(e == "boss_telegraph_bank_claim" for e in seen), "phase two never offered bank_claim"
    assert any(e == "boss_attack_bank_claim" for e in seen)


def test_every_pattern_telegraphs_before_it_lands(port) -> None:
    """Damage before a warning is unfair, and the whole design rests on readable tells."""
    fight = _gd_boss(port)
    fight.begin()
    pending: list[str] = []
    landed_without_warning = 0
    for _ in range(600):
        for event in fight.tick(port["Vector2i"](ARENA_X, ARENA_Y)):
            text = str(event)
            if text.startswith("boss_telegraph_"):
                pending.append(text[len("boss_telegraph_"):])
            elif text.startswith("boss_attack_"):
                pattern = text[len("boss_attack_"):]
                if pattern not in pending:
                    landed_without_warning += 1
                else:
                    pending.remove(pattern)
    assert landed_without_warning == 0, "an attack landed that never telegraphed"


def test_a_kill_is_announced_exactly_once(port) -> None:
    """`defeated` has one writer, so the flag cannot be written twice."""
    fight = _gd_boss(port)
    fight.begin()
    first = list(port["BossFight"].apply_damage(fight, 10_000))
    assert "boss_defeated" in first
    assert "boss_arena_unlocked" in first
    second = list(port["BossFight"].apply_damage(fight, 10_000))
    assert second == [], f"a second kill was announced: {second}"


def test_a_dead_boss_stops_the_fight(port) -> None:
    fight = _gd_boss(port)
    fight.begin()
    port["BossFight"].apply_damage(fight, 10_000)
    assert fight.phase == port["BossFight"].PHASE_DEFEATED
    assert fight.arena_locked is False, "the player stays locked in a finished fight"
    for _ in range(5):
        assert list(fight.tick(port["Vector2i"](ARENA_X, ARENA_Y))) == []


def test_leaving_the_arena_is_reported(port) -> None:
    """The player cannot quietly walk out of a fight the quest says they are in."""
    fight = _gd_boss(port)
    fight.begin()
    outside = port["Vector2i"](ARENA_X + fight.arena_radius + 1, ARENA_Y)
    assert "player_outside_arena" in list(fight.tick(outside))
    inside = port["Vector2i"](ARENA_X + fight.arena_radius, ARENA_Y)
    assert "player_outside_arena" not in list(fight.tick(inside)), "the edge is inside"


def test_the_arena_boundary_matches_python(port) -> None:
    for offset in (0, 1, 80_000, 159_999, 160_000, 160_001, 200_000):
        gd_fight = _gd_boss(port)
        py_fight = _py_boss()
        gd_fight.begin()
        py_fight.begin()
        point_gd = port["Vector2i"](ARENA_X + offset, ARENA_Y)
        point_py = Vec2(ARENA_X + offset, ARENA_Y)
        assert list(gd_fight.tick(point_gd)) == py_fight.tick(point_py), offset


def test_the_report_matches_python(port) -> None:
    gd_fight = _gd_boss(port)
    py_fight = _py_boss()
    gd_fight.begin()
    py_fight.begin()
    gd_fight.body.vitals.take_damage(101)
    py_fight.body.vitals.take_damage(101)
    for _ in range(7):
        gd_fight.tick(port["Vector2i"](ARENA_X, ARENA_Y))
        py_fight.tick(Vec2(ARENA_X, ARENA_Y))
    gd_report = gd_fight.to_dict()
    py_report = py_fight.to_dict()
    # Python spells "no pattern" None, GDScript "". Same fact.
    assert (gd_report["active_pattern"] or None) == py_report["active_pattern"]
    for key in ("phase", "health", "arena_locked", "defeated"):
        assert gd_report[key] == py_report[key], key


@pytest.mark.parametrize(
    "message, build",
    [
        ("boss needs a body", lambda port: port["BossFight"].new(None, port["Vector2i"](0, 0))),
        ("arena radius must be positive",
         lambda port: port["BossFight"].new(_gd_boss(port).body, port["Vector2i"](0, 0), 0)),
    ],
)
def test_a_malformed_fight_is_refused(port, message, build) -> None:
    gd_subset.clear_errors()
    fight = build(port)
    assert not fight.is_valid()
    assert any(message in e for e in gd_subset.errors()), gd_subset.errors()


def test_a_boss_with_no_health_is_refused(port) -> None:
    """Zero health on the *body* is what this checks, not a zero maximum.

    `Vitals` clamps an illegal maximum to 1 and logs, so `Vitals.new(0, 0)` never produces
    a `max_health` of 0 - the guard in `boss.gd` would be unreachable through that door and
    a test written that way was checking nothing. Reach it the way the game can: a body
    whose vitals were zeroed after construction.
    """
    gd_subset.clear_errors()
    vitals = port["Vitals"].new(200, 200)
    vitals.max_health = 0
    body = port["Combatant"].new("b", vitals, port["Vector2i"](0, 0))
    fight = port["BossFight"].new(body, port["Vector2i"](0, 0))
    assert not fight.is_valid()
    assert any("boss needs health" in e for e in gd_subset.errors()), gd_subset.errors()


def test_negative_damage_is_refused(port) -> None:
    """Healing the boss through the damage path would let a payer win by missing."""
    fight = _gd_boss(port)
    fight.begin()
    gd_subset.clear_errors()
    assert list(port["BossFight"].apply_damage(fight, 0)) == []
    assert list(port["BossFight"].apply_damage(fight, -10)) == []
    assert any("damage must be positive" in e for e in gd_subset.errors())
    assert fight.body.vitals.health == 200, "a refused swing changed the health"


# -- the pipeline ------------------------------------------------------------


def _build_gd_sim(port):
    world = port["World"].new(100, 100)
    quests = port["QuestDatabase"].from_json(
        (REPO / "data" / "quests" / "act1_verdant.json").read_text(encoding="utf-8")
    )
    sim = port["Sim"].new(world)
    sim.director = port["QuestDirector"].new(quests, port["QuestLog"].new())
    sim.triggers = port["TriggerMap"].from_anchors(_anchors(port))
    return sim, quests


def _build_py_sim():
    sim = PySim(world=PY_WORLD)
    sim.director = PyDirector(quests=QUESTS, log=PyQuestLog())
    sim.triggers = PyTriggerMap.from_anchors(VERDANT_ANCHORS)
    # The GDScript port has no loot table yet; compare the story, not the drop.
    sim.award_loot = False
    return sim


def test_a_boss_kill_completes_the_guardian_quest(port) -> None:
    """**The claim of this phase**, end to end, in both implementations.

    Before P1-13 there was no `boss` field in `sim.gd`, so `v04_guardian` could not be
    completed in GDScript at all. The player walked to the arena, the trigger fired
    `reached_guardian_arena`, and the quest sat at 1 of 2 objectives forever.
    """
    sim, quests = _build_gd_sim(port)
    sim.director.log.accept(quests.find("v04_guardian"))
    sim.player.pos = port["Vector2i"](ARENA_X, ARENA_Y)
    sim.boss = _gd_boss(port)
    sim.boss.begin()

    # Objective 1: reach the arena. The trigger fires from the real anchor.
    events = list(sim.step(port["Intent"].new()))
    assert "reached_guardian_arena" in events, events
    assert sim.director.log.objective_progress["v04_guardian::enter_arena"] == 1

    # Objective 2: kill the Guardian. The swing goes through the fight's own damage path.
    port["BossFight"].apply_damage(sim.boss, 10_000)
    events = list(sim.step(port["Intent"].new()))
    assert "boss_defeated" in events, events
    assert "quest_completed_v04_guardian" in events, events

    assert list(sim.director.log.completed) == ["v04_guardian"]
    assert sim.director.log.has_flag("guardian_defeated")
    assert list(sim.director.log.active) == ["v05_binding"], "the last quest must auto-accept"

    # The same script against the Python reference must produce the same log.
    py_sim = _build_py_sim()
    py_sim.director.log.accept(QUESTS.get("v04_guardian"))
    py_sim.player.pos = Vec2(ARENA_X, ARENA_Y)
    py_sim.boss = PyBoss(
        body=PyCombatant(
            name="boss_forest_guardian",
            vitals=PyVitals(max_health=200, health=200),
            pos=Vec2(ARENA_X, ARENA_Y),
            body_id=99,
        ),
        arena_center=Vec2(ARENA_X, ARENA_Y),
    )
    py_sim.boss.begin()
    py_sim.step(PyIntent())
    py_apply_damage(py_sim.boss, 10_000)
    py_sim.step(PyIntent())
    assert py_sim.director.log.to_dict() == sim.director.log.to_dict()


def test_a_kill_is_reported_on_the_very_next_tick_and_then_never(port) -> None:
    """`boss.defeated` stays true forever, so the report needs its own latch.

    Without one, every later tick announced the kill again. `progress_objective` clamps,
    so the quest would still complete - but the presentation layer would replay the death
    sequence on a loop and the event log would grow without bound.
    """
    sim, quests = _build_gd_sim(port)
    sim.director.log.accept(quests.find("v04_guardian"))
    sim.player.pos = port["Vector2i"](ARENA_X, ARENA_Y)
    sim.boss = _gd_boss(port)
    sim.boss.begin()
    sim.step(port["Intent"].new())
    port["BossFight"].apply_damage(sim.boss, 10_000)

    first = list(sim.step(port["Intent"].new()))
    assert "boss_defeated" in first
    for _ in range(5):
        later = list(sim.step(port["Intent"].new()))
        assert "boss_defeated" not in later, f"the death was reported again: {later}"


def test_the_boss_hurts_the_player_through_the_sim(port) -> None:
    """A boss that cannot hurt anyone is a cutscene.

    The damage is read from the telegraph *before* ticking, because `tick` clears it on
    the landing frame. A port that read it afterwards dealt 0 damage and the fight looked
    merely easy.
    """
    sim, _quests = _build_gd_sim(port)
    sim.player.pos = port["Vector2i"](ARENA_X, ARENA_Y)
    sim.boss = _gd_boss(port)
    sim.boss.begin()

    landed: list[str] = []
    for _ in range(400):
        for event in sim.step(port["Intent"].new()):
            landed.append(str(event))

    assert sim.hits, "the Guardian never hit the player"
    source, damage, lost, health = sim.hits[0]
    assert source == "boss_forest_guardian"
    assert damage > 0 and lost > 0
    assert sim.vitals.health < 100, "400 ticks of standing in the slam left full health"
    # Every hit is recorded, so a presentation layer can show what happened.
    assert all(hit[1] > 0 for hit in sim.hits)


def test_the_python_boss_damages_the_player_the_same_amount(port) -> None:
    gd_sim, _quests = _build_gd_sim(port)
    gd_sim.player.pos = port["Vector2i"](ARENA_X, ARENA_Y)
    gd_sim.boss = _gd_boss(port)
    gd_sim.boss.begin()
    for _ in range(200):
        gd_sim.step(port["Intent"].new())

    py_sim = _build_py_sim()
    py_sim.player.pos = Vec2(ARENA_X, ARENA_Y)
    py_sim.boss = PyBoss(
        body=PyCombatant(
            name="boss_forest_guardian",
            vitals=PyVitals(max_health=200, health=200),
            pos=Vec2(ARENA_X, ARENA_Y),
            body_id=99,
        ),
        arena_center=Vec2(ARENA_X, ARENA_Y),
    )
    py_sim.boss.begin()
    for _ in range(200):
        py_sim.step(PyIntent())

    assert gd_sim.vitals.health == py_sim.vitals.health, "the two took different damage"
    assert [list(h) for h in gd_sim.hits] == [list(h) for h in py_sim.hits]


def test_a_sim_with_no_boss_does_nothing_new(port) -> None:
    """The field is optional: every P1-12 scenario runs with `boss` unset."""
    sim, _quests = _build_gd_sim(port)
    sim.player.pos = port["Vector2i"](ARENA_X, ARENA_Y)
    events = list(sim.step(port["Intent"].new()))
    assert "reached_guardian_arena" in events
    assert not any(str(e).startswith("boss_") for e in events)
