"""Player/quest runtime state and the save schema (contract C6).

Everything here is plain data plus pure functions so it can be ported to
GDScript line for line. The save format is versioned from the first byte:
migrations are cheaper than save resets.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable

from .content import QuestDatabase, QuestData

#: Save format version. Bump with a migration when the shape changes.
SAVE_VERSION: int = 1


class StateError(RuntimeError):
    """Raised when an operation would corrupt state (double grant, bad save)."""


@dataclass(slots=True)
class QuestLog:
    """Tracks quest progress and guarantees a reward is granted at most once.

    Attributes:
        active: quest ids currently in progress, in acceptance order.
        completed: quest ids finished, in completion order.
        objective_progress: ``{(quest_id, objective_id): count}``.
        flags: world/ story flags set by completing quests.
        granted_rewards: quest ids whose rewards were already granted.
    """

    active: list[str] = field(default_factory=list)
    completed: list[str] = field(default_factory=list)
    objective_progress: dict[str, int] = field(default_factory=dict)
    flags: set[str] = field(default_factory=set)
    granted_rewards: set[str] = field(default_factory=set)

    # -- lifecycle ----------------------------------------------------------

    def accept(self, quest: QuestData) -> None:
        """Start a quest. Accepting an already-visible quest is a no-op."""
        if quest.id in self.active or quest.id in self.completed:
            return
        self.active.append(quest.id)

    def progress_objective(self, quest: QuestData, objective_id: str, amount: int = 1) -> bool:
        """Record progress. Returns True when the quest is now complete.

        Raises:
            StateError: if the quest is not active or the objective is unknown.
        """
        if quest.id not in self.active:
            raise StateError(f"quest {quest.id!r} is not active")
        objective = next((o for o in quest.objectives if o.id == objective_id), None)
        if objective is None:
            raise StateError(f"quest {quest.id!r} has no objective {objective_id!r}")
        if amount < 1:
            raise StateError("progress amount must be positive")

        key = _progress_key(quest.id, objective_id)
        current = self.objective_progress.get(key, 0)
        # Clamp to the objective's requirement so overflow cannot be banked.
        self.objective_progress[key] = min(current + amount, objective.amount)
        return self.is_complete(quest)

    def is_complete(self, quest: QuestData) -> bool:
        return all(
            self.objective_progress.get(_progress_key(quest.id, o.id), 0) >= o.amount
            for o in quest.objectives
        )

    def complete(self, quest: QuestData) -> list[str]:
        """Finish a quest exactly once and return the flags it set.

        This is the double-grant guard: calling ``complete`` twice raises instead
        of silently granting the reward again (a classic money/XP exploit).

        Raises:
            StateError: if the quest is not active or is already completed.
        """
        if quest.id in self.granted_rewards:
            raise StateError(f"rewards for quest {quest.id!r} were already granted")
        if quest.id in self.completed:
            raise StateError(f"quest {quest.id!r} is already completed")
        if quest.id not in self.active:
            raise StateError(f"quest {quest.id!r} is not active")
        if not self.is_complete(quest):
            raise StateError(f"quest {quest.id!r} objectives are not finished")

        self.active.remove(quest.id)
        self.completed.append(quest.id)
        self.granted_rewards.add(quest.id)
        self.flags.update(quest.sets_flags)
        return list(quest.sets_flags)

    def has_flag(self, flag: str) -> bool:
        return flag in self.flags

    def is_active(self, quest_id: str) -> bool:
        return quest_id in self.active

    # -- serialisation ------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        return {
            "active": list(self.active),
            "completed": list(self.completed),
            "objective_progress": dict(sorted(self.objective_progress.items())),
            "flags": sorted(self.flags),
            "granted_rewards": sorted(self.granted_rewards),
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "QuestLog":
        return cls(
            active=[str(x) for x in raw.get("active", [])],
            completed=[str(x) for x in raw.get("completed", [])],
            objective_progress={
                str(k): int(v) for k, v in raw.get("objective_progress", {}).items()
            },
            flags={str(x) for x in raw.get("flags", [])},
            granted_rewards={str(x) for x in raw.get("granted_rewards", [])},
        )


def _progress_key(quest_id: str, objective_id: str) -> str:
    return f"{quest_id}::{objective_id}"


@dataclass(slots=True)
class GameState:
    """Everything that must survive a reload. Kept flat and JSON-friendly."""

    quest_log: QuestLog = field(default_factory=QuestLog)
    version: int = SAVE_VERSION

    def to_save(self) -> dict[str, Any]:
        return {"version": self.version, "quest_log": self.quest_log.to_dict()}

    @classmethod
    def from_save(cls, raw: dict[str, Any]) -> "GameState":
        version = raw.get("version")
        if version != SAVE_VERSION:
            raise StateError(
                f"unsupported save version {version!r}; expected {SAVE_VERSION}"
            )
        quest_log_raw = raw.get("quest_log")
        if not isinstance(quest_log_raw, dict):
            raise StateError("save is missing quest_log")
        return cls(quest_log=QuestLog.from_dict(quest_log_raw), version=version)


# ---------------------------------------------------------------------------
# Pure helpers used by tests and, later, by the GDScript port
# ---------------------------------------------------------------------------


def run_chain(quests: QuestDatabase, quest_ids: Iterable[str]) -> QuestLog:
    """Complete a linear chain of quests by satisfying each objective once.

    Used by tests and by the headless smoke scenario. It refuses to skip a quest:
    a chain that cannot be walked in order is a content bug, not a test bug.
    """
    log = QuestLog()
    for quest_id in quest_ids:
        quest = quests.get(quest_id)
        log.accept(quest)
        for objective in quest.objectives:
            log.progress_objective(quest, objective.id, objective.amount)
        log.complete(quest)
    return log
