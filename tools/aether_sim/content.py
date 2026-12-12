"""Content layer (contract C4): items, quests and dialogue live in data, not code.

Design rules:
  * Content is loaded from JSON files under ``data/`` at runtime.
  * Every content object is validated on load; a malformed file is an error,
    never a silent skip (a missing item is a bug, not a default).
  * Schemas are explicit and versioned so the GDScript port can reimplement them
    one-to-one.
  * No content references anything by display name: stable ids only.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

#: Bumped when the on-disk schema changes in a way that needs a migration.
CONTENT_SCHEMA_VERSION: int = 1

#: Allowed item categories. Keeps UI grouping and save data predictable.
ITEM_TYPES: frozenset[str] = frozenset(
    {"potion", "shard", "food", "key", "weapon", "material", "cosmetic"}
)


class ContentError(ValueError):
    """Raised when a content file is missing, malformed or inconsistent."""


@dataclass(frozen=True, slots=True)
class ItemData:
    """A single item definition. ``id`` is the only thing code references."""

    id: str
    name_key: str
    type: str
    description_key: str
    value: int = 0
    stack_max: int = 1
    icon: str = ""

    def __post_init__(self) -> None:
        _require_id(self.id, "item")
        if not self.name_key:
            raise ContentError(f"item {self.id!r} needs a name_key")
        if self.type not in ITEM_TYPES:
            raise ContentError(f"item {self.id!r} has unknown type {self.type!r}")
        if self.value < 0:
            raise ContentError(f"item {self.id!r} has negative value")
        if self.stack_max < 1:
            raise ContentError(f"item {self.id!r} must stack at least once")

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "ItemData":
        try:
            return cls(
                id=str(raw["id"]),
                name_key=str(raw["name_key"]),
                type=str(raw["type"]),
                description_key=str(raw.get("description_key", "")),
                value=int(raw.get("value", 0)),
                stack_max=int(raw.get("stack_max", 1)),
                icon=str(raw.get("icon", "")),
            )
        except KeyError as exc:
            raise ContentError(f"item is missing field {exc.args[0]!r}") from exc


@dataclass(frozen=True, slots=True)
class ItemDatabase:
    """Validated, read-only collection of items keyed by id."""

    items: dict[str, ItemData] = field(default_factory=dict)

    def get(self, item_id: str) -> ItemData:
        try:
            return self.items[item_id]
        except KeyError:
            raise ContentError(f"unknown item id {item_id!r}") from None

    def __len__(self) -> int:
        return len(self.items)

    def __contains__(self, item_id: object) -> bool:
        return item_id in self.items

    @classmethod
    def from_list(cls, raw_items: Iterable[dict[str, Any]]) -> "ItemDatabase":
        parsed: dict[str, ItemData] = {}
        for raw in raw_items:
            item = ItemData.from_dict(raw)
            if item.id in parsed:
                raise ContentError(f"duplicate item id {item.id!r}")
            parsed[item.id] = item
        if not parsed:
            raise ContentError("item database is empty")
        return cls(items=parsed)

    @classmethod
    def load(cls, path: Path) -> "ItemDatabase":
        return cls.from_list(_load_payload(path, root_key="items"))


def _load_payload(path: Path, *, root_key: str) -> list[dict[str, Any]]:
    """Read a JSON content file and verify its envelope.

    Envelope: ``{"schema_version": 1, "<root_key>": [ ... ]}``
    """
    if not path.is_file():
        raise ContentError(f"content file not found: {path}")
    try:
        payload: Any = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ContentError(f"{path.name} is not valid JSON: {exc}") from exc

    if not isinstance(payload, dict):
        raise ContentError(f"{path.name} must contain a JSON object")
    version = payload.get("schema_version")
    if version != CONTENT_SCHEMA_VERSION:
        raise ContentError(
            f"{path.name} schema_version must be {CONTENT_SCHEMA_VERSION}, got {version!r}"
        )
    entries = payload.get(root_key)
    if not isinstance(entries, list) or not entries:
        raise ContentError(f"{path.name} must contain a non-empty {root_key!r} array")
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ContentError(f"{path.name}: {root_key}[{index}] is not an object")
    return entries


def _require_id(value: str, kind: str) -> None:
    """Ids are lowercase snake_case: safe in GDScript, JSON and file names."""
    if not value:
        raise ContentError(f"{kind} id must not be empty")
    if value != value.lower():
        raise ContentError(f"{kind} id {value!r} must be lowercase")
    allowed = set("abcdefghijklmnopqrstuvwxyz0123456789_")
    if not set(value) <= allowed:
        raise ContentError(
            f"{kind} id {value!r} may only use a-z, 0-9 and underscore"
        )


# ---------------------------------------------------------------------------
# Quests (Act I, from the V01-V05 quest cards in the planning documents)
# ---------------------------------------------------------------------------

#: Objective kinds the quest system understands. Kept deliberately small; the
#: docs' cards (talk_to, collect, kill, reach, deliver) map onto these.
OBJECTIVE_KINDS: frozenset[str] = frozenset(
    {"talk_to", "collect", "reach", "defeat", "deliver"}
)


@dataclass(frozen=True, slots=True)
class ObjectiveData:
    """One step of a quest. ``amount`` is how many times ``target`` must happen."""

    id: str
    kind: str
    target: str
    amount: int = 1
    description_key: str = ""

    def __post_init__(self) -> None:
        _require_id(self.id, "objective")
        if self.kind not in OBJECTIVE_KINDS:
            raise ContentError(f"objective {self.id!r} has unknown kind {self.kind!r}")
        if not self.target:
            raise ContentError(f"objective {self.id!r} needs a target")
        if self.amount < 1:
            raise ContentError(f"objective {self.id!r} needs amount >= 1")

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "ObjectiveData":
        try:
            return cls(
                id=str(raw["id"]),
                kind=str(raw["kind"]),
                target=str(raw["target"]),
                amount=int(raw.get("amount", 1)),
                description_key=str(raw.get("description_key", "")),
            )
        except KeyError as exc:
            raise ContentError(f"objective is missing field {exc.args[0]!r}") from exc


@dataclass(frozen=True, slots=True)
class QuestData:
    """A quest: ordered objectives plus the flags its completion sets."""

    id: str
    title_key: str
    act: int
    objectives: tuple[ObjectiveData, ...]
    sets_flags: tuple[str, ...] = ()
    next_quest: str = ""
    repeatable: bool = False

    def __post_init__(self) -> None:
        _require_id(self.id, "quest")
        if not self.title_key:
            raise ContentError(f"quest {self.id!r} needs a title_key")
        if self.act < 1:
            raise ContentError(f"quest {self.id!r} needs act >= 1")
        if not self.objectives:
            raise ContentError(f"quest {self.id!r} needs at least one objective")
        seen: set[str] = set()
        for objective in self.objectives:
            if objective.id in seen:
                raise ContentError(f"quest {self.id!r} repeats objective id {objective.id!r}")
            seen.add(objective.id)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "QuestData":
        try:
            objectives = tuple(
                ObjectiveData.from_dict(entry) for entry in raw["objectives"]
            )
            return cls(
                id=str(raw["id"]),
                title_key=str(raw["title_key"]),
                act=int(raw.get("act", 1)),
                objectives=objectives,
                sets_flags=tuple(str(f) for f in raw.get("sets_flags", [])),
                next_quest=str(raw.get("next_quest", "")),
                repeatable=bool(raw.get("repeatable", False)),
            )
        except KeyError as exc:
            raise ContentError(f"quest is missing field {exc.args[0]!r}") from exc


@dataclass(frozen=True, slots=True)
class QuestDatabase:
    """Validated quest graph. Cross-quest references are checked on load."""

    quests: dict[str, QuestData] = field(default_factory=dict)

    def get(self, quest_id: str) -> QuestData:
        try:
            return self.quests[quest_id]
        except KeyError:
            raise ContentError(f"unknown quest id {quest_id!r}") from None

    def __len__(self) -> int:
        return len(self.quests)

    @classmethod
    def from_list(cls, raw_quests: Iterable[dict[str, Any]]) -> "QuestDatabase":
        parsed: dict[str, QuestData] = {}
        for raw in raw_quests:
            quest = QuestData.from_dict(raw)
            if quest.id in parsed:
                raise ContentError(f"duplicate quest id {quest.id!r}")
            parsed[quest.id] = quest
        if not parsed:
            raise ContentError("quest database is empty")
        # Cross-reference validation: a dangling next_quest is a design bug.
        for quest in parsed.values():
            if quest.next_quest and quest.next_quest not in parsed:
                raise ContentError(
                    f"quest {quest.id!r} points to unknown next_quest {quest.next_quest!r}"
                )
            if quest.next_quest == quest.id:
                raise ContentError(f"quest {quest.id!r} points to itself")
        return cls(quests=parsed)

    @classmethod
    def load(cls, path: Path) -> "QuestDatabase":
        return cls.from_list(_load_payload(path, root_key="quests"))


def validate_quest_item_references(
    quests: QuestDatabase, items: ItemDatabase
) -> None:
    """Every ``collect``/``deliver`` target must be a real item id.

    Catches the classic content bug: a quest asks for an item that was renamed,
    and the player can never finish the quest.
    """
    for quest in quests.quests.values():
        for objective in quest.objectives:
            if objective.kind in {"collect", "deliver"} and objective.target not in items:
                raise ContentError(
                    f"quest {quest.id!r} objective {objective.id!r} targets "
                    f"unknown item {objective.target!r}"
                )
