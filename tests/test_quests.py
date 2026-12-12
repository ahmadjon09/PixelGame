"""C4 - quest graph validation, including the Act I chain from the story docs."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tools.aether_sim.content import (
    CONTENT_SCHEMA_VERSION,
    ContentError,
    ItemDatabase,
    QuestDatabase,
    validate_quest_item_references,
)

ROOT = Path(__file__).resolve().parent.parent
ITEMS = ROOT / "data" / "items" / "items_core.json"
QUESTS = ROOT / "data" / "quests" / "act1_verdant.json"


def test_act1_chain_loads_and_is_ordered() -> None:
    quests = QuestDatabase.load(QUESTS)
    assert len(quests) == 5
    assert quests.get("v01_beacon").next_quest == "v02_shards"
    assert quests.get("v05_binding").next_quest == ""


def test_chain_has_no_cycles_and_is_fully_reachable_from_v01() -> None:
    quests = QuestDatabase.load(QUESTS)
    seen: set[str] = set()
    current = "v01_beacon"
    while current:
        assert current not in seen, f"cycle detected at {current}"
        seen.add(current)
        current = quests.get(current).next_quest
    assert seen == set(quests.quests), "every Act I quest must be reachable from v01"


def test_quest_items_are_real() -> None:
    validate_quest_item_references(
        QuestDatabase.load(QUESTS), ItemDatabase.load(ITEMS)
    )


def test_quest_requires_talk_to_saro_before_shards() -> None:
    quests = QuestDatabase.load(QUESTS)
    kinds = [o.kind for o in quests.get("v01_beacon").objectives]
    assert "talk_to" in kinds
    assert any(o.target == "npc_saro" for o in quests.get("v01_beacon").objectives)


def test_guardian_quest_has_a_defeat_objective_not_a_placeholder() -> None:
    """Docs: the guardian is a Phase 7 boss; Phase 6 uses a test double.
    The data must still name the real boss so the double cannot be mistaken for it."""
    quest = QuestDatabase.load(QUESTS).get("v04_guardian")
    defeats = [o.target for o in quest.objectives if o.kind == "defeat"]
    assert defeats == ["boss_forest_guardian"]


def _write(tmp_path: Path, quests: list[dict]) -> Path:
    path = tmp_path / "quests.json"
    path.write_text(
        json.dumps({"schema_version": CONTENT_SCHEMA_VERSION, "quests": quests}),
        encoding="utf-8",
    )
    return path


def _quest(qid: str = "q", **overrides: object) -> dict:
    base: dict = {
        "id": qid,
        "title_key": f"quest.{qid}.title",
        "act": 1,
        "objectives": [
            {"id": "o1", "kind": "talk_to", "target": "npc_x", "description_key": ""}
        ],
    }
    base.update(overrides)
    return base


def test_dangling_next_quest_is_rejected(tmp_path: Path) -> None:
    path = _write(tmp_path, [_quest(next_quest="ghost")])
    with pytest.raises(ContentError, match="unknown next_quest"):
        QuestDatabase.load(path)


def test_self_referencing_quest_is_rejected(tmp_path: Path) -> None:
    path = _write(tmp_path, [_quest(next_quest="q")])
    with pytest.raises(ContentError, match="points to itself"):
        QuestDatabase.load(path)


def test_duplicate_objective_id_is_rejected(tmp_path: Path) -> None:
    objectives = [
        {"id": "o1", "kind": "talk_to", "target": "npc_x", "description_key": ""},
        {"id": "o1", "kind": "reach", "target": "place", "description_key": ""},
    ]
    path = _write(tmp_path, [_quest(objectives=objectives)])
    with pytest.raises(ContentError, match="repeats objective id"):
        QuestDatabase.load(path)


def test_unknown_objective_kind_is_rejected(tmp_path: Path) -> None:
    objectives = [{"id": "o1", "kind": "teleport", "target": "x", "description_key": ""}]
    path = _write(tmp_path, [_quest(objectives=objectives)])
    with pytest.raises(ContentError, match="unknown kind"):
        QuestDatabase.load(path)


def test_collect_objective_for_unknown_item_is_rejected() -> None:
    quests = QuestDatabase.from_list(
        [_quest(objectives=[
            {"id": "o1", "kind": "collect", "target": "item_that_does_not_exist",
             "description_key": ""}
        ])]
    )
    items = ItemDatabase.load(ITEMS)
    with pytest.raises(ContentError, match="unknown item"):
        validate_quest_item_references(quests, items)
