"""C4 - content is data. Validation must be strict and loud."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tools.aether_sim.content import (
    CONTENT_SCHEMA_VERSION,
    ContentError,
    ItemDatabase,
)

ROOT = Path(__file__).resolve().parent.parent
ITEMS_FILE = ROOT / "data" / "items" / "items_core.json"


def test_core_item_file_loads() -> None:
    db = ItemDatabase.load(ITEMS_FILE)
    assert len(db) == 10
    assert "shard_woods" in db
    assert db.get("potion_small").type == "potion"


def test_every_item_has_a_localisation_key_not_display_text() -> None:
    db = ItemDatabase.load(ITEMS_FILE)
    for item in db.items.values():
        assert item.name_key.startswith("item."), item
        assert item.name_key.endswith(".name"), item
        assert " " not in item.name_key, "localisation keys must never contain spaces"


def test_story_shard_ids_match_the_quest_cards() -> None:
    """Q2 in the docs names shard_woods / shard_ruins / shard_river explicitly."""
    db = ItemDatabase.load(ITEMS_FILE)
    for shard in ("shard_woods", "shard_ruins", "shard_river"):
        assert shard in db
        assert db.get(shard).type == "shard"


def _write(tmp_path: Path, payload: object) -> Path:
    path = tmp_path / "content.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_missing_file_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(ContentError, match="not found"):
        ItemDatabase.load(tmp_path / "nope.json")


def test_wrong_schema_version_is_an_error(tmp_path: Path) -> None:
    path = _write(tmp_path, {"schema_version": CONTENT_SCHEMA_VERSION + 1, "items": [{}]})
    with pytest.raises(ContentError, match="schema_version"):
        ItemDatabase.load(path)


def test_empty_database_is_an_error(tmp_path: Path) -> None:
    path = _write(tmp_path, {"schema_version": CONTENT_SCHEMA_VERSION, "items": []})
    with pytest.raises(ContentError, match="non-empty"):
        ItemDatabase.load(path)


def test_duplicate_item_id_is_an_error(tmp_path: Path) -> None:
    item = {"id": "potion_small", "name_key": "item.a.name", "type": "potion"}
    path = _write(tmp_path, {"schema_version": CONTENT_SCHEMA_VERSION, "items": [item, item]})
    with pytest.raises(ContentError, match="duplicate"):
        ItemDatabase.load(path)


def test_unknown_item_type_is_an_error(tmp_path: Path) -> None:
    item = {"id": "odd", "name_key": "item.odd.name", "type": "spaceship"}
    path = _write(tmp_path, {"schema_version": CONTENT_SCHEMA_VERSION, "items": [item]})
    with pytest.raises(ContentError, match="unknown type"):
        ItemDatabase.load(path)


def test_uppercase_id_is_rejected(tmp_path: Path) -> None:
    item = {"id": "Shard_Woods", "name_key": "item.x.name", "type": "shard"}
    path = _write(tmp_path, {"schema_version": CONTENT_SCHEMA_VERSION, "items": [item]})
    with pytest.raises(ContentError, match="lowercase"):
        ItemDatabase.load(path)


def test_unknown_id_lookup_raises_not_returns_none() -> None:
    db = ItemDatabase.load(ITEMS_FILE)
    with pytest.raises(ContentError, match="unknown item id"):
        db.get("does_not_exist")
