"""P6-05: walking somewhere actually triggers the quest event.

`docs/verification/P6-04.md` admitted the remaining gap:

    Steps 1, 3 and 6 are fed as `player_reached` events because there is no
    spatial trigger volume; a player walking to the gate does not yet produce
    that event.

This module closes that: anchors exist in the world, they carry ids that match
quest targets, and now something looks at the player's position every tick.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tools.aether_sim.content import QuestDatabase
from tools.aether_sim.intent import Intent
from tools.aether_sim.progress import QuestDirector
from tools.aether_sim.sim import Sim
from tools.aether_sim.state import QuestLog
from tools.aether_sim.triggers import TriggerError, TriggerMap, TriggerZone
from tools.aether_sim.vec import Vec2
from tools.aether_sim.world import TILE_MILLI
from tools.aether_sim.worldgen import Anchor, VERDANT_ANCHORS

ROOT = Path(__file__).resolve().parent.parent
QUESTS = QuestDatabase.load(ROOT / "data" / "quests" / "act1_verdant.json")


# -- the zone on its own ----------------------------------------------------


def test_a_zone_fires_once_on_entry() -> None:
    zone = TriggerZone(Anchor("gate", 10, 10, radius=2))
    inside = Vec2(10 * TILE_MILLI, 10 * TILE_MILLI)

    assert zone.enter(0, inside) is True
    assert zone.enter(0, inside) is False, "standing still re-fired the trigger"


def test_walking_out_and_back_fires_again() -> None:
    """Edge-triggered, not once-per-lifetime.

    The once-per-lifetime model looked safer and was wrong: `v05_binding` tells the
    player to *return* to the beacon they already visited in `v01_beacon`, so a
    lifetime trigger never fired and Act I could not be finished. Duplicate progress
    is prevented where it belongs - `QuestLog.progress_objective` clamps to the
    objective's amount.
    """
    zone = TriggerZone(Anchor("gate", 10, 10, radius=2))
    inside = Vec2(10 * TILE_MILLI, 10 * TILE_MILLI)
    outside = Vec2(1 * TILE_MILLI, 1 * TILE_MILLI)

    assert zone.enter(0, inside) is True
    assert zone.enter(0, outside) is False
    assert zone.enter(0, inside) is True, "returning to a place the player left was never noticed"


def test_a_different_body_fires_the_same_zone() -> None:
    zone = TriggerZone(Anchor("gate", 10, 10, radius=2))
    inside = Vec2(10 * TILE_MILLI, 10 * TILE_MILLI)

    assert zone.enter(0, inside) is True
    assert zone.enter(7, inside) is True, "the zone forgot a different body"


def test_reset_lets_a_zone_fire_again() -> None:
    zone = TriggerZone(Anchor("gate", 10, 10, radius=2))
    inside = Vec2(10 * TILE_MILLI, 10 * TILE_MILLI)
    zone.enter(0, inside)

    zone.reset()
    assert zone.enter(0, inside) is True


def test_the_radius_is_measured_in_tiles_not_milli_units() -> None:
    """BUG-007 was exactly this mix-up; the conversion must be pinned."""
    zone = TriggerZone(Anchor("gate", 10, 10, radius=2))
    # Two tiles to the right: on the boundary, inside.
    assert zone.contains(Vec2(12 * TILE_MILLI, 10 * TILE_MILLI))
    # Three tiles to the right: outside.
    assert not zone.contains(Vec2(13 * TILE_MILLI, 10 * TILE_MILLI))


def test_a_negative_body_id_is_rejected() -> None:
    zone = TriggerZone(Anchor("gate", 10, 10, radius=2))
    with pytest.raises(TriggerError):
        zone.enter(-1, Vec2(10 * TILE_MILLI, 10 * TILE_MILLI))


def test_the_player_body_id_zero_is_accepted() -> None:
    """0 is the player in this codebase; rejecting it broke the first wiring."""
    zone = TriggerZone(Anchor("gate", 10, 10, radius=2))
    assert zone.enter(0, Vec2(10 * TILE_MILLI, 10 * TILE_MILLI))


def test_a_trigger_map_requires_unique_ids() -> None:
    with pytest.raises(TriggerError):
        TriggerMap.from_anchors([Anchor("a", 1, 1), Anchor("a", 2, 2)])


def test_a_trigger_map_reports_entries_in_a_stable_order() -> None:
    """Overlapping zones must fire in the same order on every machine."""
    zones = TriggerMap.from_anchors([Anchor("zebra", 10, 10, radius=3), Anchor("alpha", 10, 10, radius=3)])
    inside = Vec2(10 * TILE_MILLI, 10 * TILE_MILLI)
    assert zones.entering(0, inside) == ["alpha", "zebra"]


# -- inside the simulation --------------------------------------------------


def _sim_with_triggers(*anchors: Anchor) -> tuple[Sim, QuestLog]:
    sim = Sim()
    sim.triggers = TriggerMap.from_anchors(list(anchors))
    log = QuestLog()
    log.accept(QUESTS.get("v01_beacon"))
    sim.director = QuestDirector(quests=QUESTS, log=log)
    return sim, log


def test_walking_into_the_gate_advances_the_quest() -> None:
    """The whole point: no hand-fed event anywhere in this test."""
    # `harness_room` is 20x11, so the anchor is placed on walkable floor.
    sim, log = _sim_with_triggers(Anchor("verdant_gate", 10, 5, radius=1))
    sim.place_player_at_tile(10, 2)

    for _ in range(120):
        events = sim.step(Intent(move_y=1))
        if "reached_verdant_gate" in events:
            break

    assert "reached_verdant_gate" in events, "walking never triggered the gate"
    assert log.objective_progress.get("v01_beacon::leave_sanctuary") == 1


def test_walking_past_the_gate_twice_does_not_double_count() -> None:
    """Firing twice is fine; *banking* progress twice is not."""
    sim, log = _sim_with_triggers(Anchor("verdant_gate", 10, 5, radius=1))
    sim.place_player_at_tile(10, 2)

    for _ in range(120):
        sim.step(Intent(move_y=1))
    for _ in range(120):
        sim.step(Intent(move_y=-1))
    for _ in range(120):
        sim.step(Intent(move_y=1))

    assert log.objective_progress.get("v01_beacon::leave_sanctuary") == 1, "objectives overflowed"


def test_a_sim_without_triggers_still_runs() -> None:
    sim = Sim()
    assert sim.triggers is None
    for _ in range(30):
        sim.step(Intent())


def test_verdant_anchors_include_the_quest_targets() -> None:
    """A quest target with no anchor can never be walked to."""
    ids = {a.id for a in VERDANT_ANCHORS}
    for target in ("verdant_gate", "beacon_panel", "guardian_arena"):
        assert target in ids, f"{target} has no anchor, so it cannot be reached"


# -- the Act I ending must stay reachable -------------------------------


def _walk_mira(flags: set[str]) -> tuple[list[str], DialogueRunner]:
    """Walk Mira's tree to its end, returning (lines actually shown, runner).

    `runner.seen` is the source of truth for "the player was shown this line": a
    gated line is skipped without being added to it. Earlier versions of this helper
    used `advance()`'s return value, which caused two false bug reports against
    correct gating before the distinction was clear.
    """
    from tools.aether_sim.dialogue import DialogueRunner, load_dialogue_tree

    tree = load_dialogue_tree(ROOT / "data" / "dialogue" / "npc_mira_act1.json")
    runner = DialogueRunner(tree=tree, flags=set(flags))
    for _ in range(30):
        if runner.finished:
            break
        runner.advance()
        if runner.finished:
            break
        choices = runner.visible_choices()
        if choices:
            runner.choose(choices[0].id)
    return sorted(runner.seen), runner


def test_mira_reaches_the_final_choice_once_the_flags_are_earned() -> None:
    """The ending was dead content: `mira_deal` had no `next_line`.

    Found by walking Mira's tree at three points in the act. Before the fix every
    path stopped at `mira_deal`, so `final_choice` - the entire end of Act I - could
    never be shown, and the "choose the map's fate" beat did not exist.
    """
    shown, runner = _walk_mira(
        {"met_mira", "mira_map_found", "guardian_defeated", "has_map", "has_three_shards"}
    )

    assert "final_choice" in shown, f"the ending was skipped; shown was {shown}"
    assert "map_public" in runner.flags or "map_private" in runner.flags


def test_mira_does_not_offer_the_ending_before_the_guardian() -> None:
    """Gating still works: the choice must not be shown early."""
    shown, runner = _walk_mira({"met_mira", "mira_map_found"})

    assert "final_choice" not in shown, f"the ending was shown before the guardian died: {shown}"
    assert "map_public" not in runner.flags and "map_private" not in runner.flags
