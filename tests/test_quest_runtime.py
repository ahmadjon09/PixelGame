"""C6 - quest runtime: progress, flags, double-grant guard, save round trip."""

from __future__ import annotations

from pathlib import Path

import pytest

from tools.aether_sim.content import ContentError, ItemDatabase, QuestDatabase, validate_quest_item_references
from tools.aether_sim.state import (
    SAVE_VERSION,
    GameState,
    QuestLog,
    StateError,
    run_chain,
)

ROOT = Path(__file__).resolve().parent.parent
QUESTS = QuestDatabase.load(ROOT / "data" / "quests" / "act1_verdant.json")
ITEMS = ItemDatabase.load(ROOT / "data" / "items" / "items_core.json")
CHAIN = ["v01_beacon", "v02_shards", "v03_map", "v04_guardian", "v05_binding"]


def test_reward_is_granted_exactly_once() -> None:
    """The core exploit guard: completing twice must raise, not double-pay."""
    quest = QUESTS.get("v01_beacon")
    log = QuestLog()
    log.accept(quest)
    for objective in quest.objectives:
        log.progress_objective(quest, objective.id, objective.amount)
    flags_first = log.complete(quest)
    assert flags_first == list(quest.sets_flags)

    with pytest.raises(StateError, match="already granted"):
        log.complete(quest)


def test_completion_requires_all_objectives() -> None:
    quest = QUESTS.get("v02_shards")
    log = QuestLog()
    log.accept(quest)
    log.progress_objective(quest, "shard_woods")
    with pytest.raises(StateError, match="not finished"):
        log.complete(quest)


def test_progress_is_clamped_to_the_objective_amount() -> None:
    quest = QUESTS.get("v03_map")
    log = QuestLog()
    log.accept(quest)
    log.progress_objective(quest, "three_markers", 99)
    assert log.objective_progress["v03_map::three_markers"] == 3


def test_progress_on_inactive_quest_is_rejected() -> None:
    quest = QUESTS.get("v01_beacon")
    with pytest.raises(StateError, match="not active"):
        QuestLog().progress_objective(quest, "speak_saro")


def test_unknown_objective_is_rejected() -> None:
    quest = QUESTS.get("v01_beacon")
    log = QuestLog()
    log.accept(quest)
    with pytest.raises(StateError, match="no objective"):
        log.progress_objective(quest, "teleport_home")


def test_accepting_twice_does_not_duplicate() -> None:
    quest = QUESTS.get("v01_beacon")
    log = QuestLog()
    log.accept(quest)
    log.accept(quest)
    assert log.active == ["v01_beacon"]


def test_full_act1_chain_sets_act1_complete() -> None:
    log = run_chain(QUESTS, CHAIN)
    assert log.completed == CHAIN
    assert log.has_flag("act1_complete")
    assert log.has_flag("guardian_defeated")
    assert log.active == []


def test_save_round_trip_is_lossless() -> None:
    log = run_chain(QUESTS, CHAIN[:3])
    state = GameState(quest_log=log)
    payload = state.to_save()
    restored = GameState.from_save(payload)
    assert restored.to_save() == payload
    assert restored.quest_log.completed == log.completed
    assert restored.quest_log.objective_progress == log.objective_progress
    assert restored.quest_log.flags == log.flags


def test_save_round_trip_through_json_text() -> None:
    """The real path writes JSON to disk; text serialisation must not lose state."""
    import json

    log = run_chain(QUESTS, CHAIN[:2])
    payload = GameState(quest_log=log).to_save()
    text = json.dumps(payload, sort_keys=True)
    restored = GameState.from_save(json.loads(text))
    assert restored.to_save() == payload


def test_unsupported_save_version_is_rejected() -> None:
    with pytest.raises(StateError, match="unsupported save version"):
        GameState.from_save({"version": SAVE_VERSION + 1, "quest_log": {}})


def test_save_missing_quest_log_is_rejected() -> None:
    with pytest.raises(StateError, match="missing quest_log"):
        GameState.from_save({"version": SAVE_VERSION})


def test_reloading_mid_quest_cannot_double_grant() -> None:
    """Simulates: complete quest -> save -> load -> attempt to complete again."""
    import json

    quest = QUESTS.get("v01_beacon")
    log = QuestLog()
    log.accept(quest)
    for objective in quest.objectives:
        log.progress_objective(quest, objective.id, objective.amount)
    log.complete(quest)

    reloaded = GameState.from_save(json.loads(json.dumps(GameState(quest_log=log).to_save())))
    with pytest.raises(StateError, match="already granted"):
        reloaded.quest_log.complete(quest)


def test_content_and_quest_data_still_agree() -> None:
    validate_quest_item_references(QUESTS, ITEMS)
