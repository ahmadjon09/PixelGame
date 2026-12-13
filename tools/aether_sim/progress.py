"""Game events to quest progress (Phase 6/7 seam).

Every piece existed and nothing connected them: the boss emits `boss_defeated`,
`v04_guardian` declares a `defeat` objective targeting `boss_forest_guardian`,
and `QuestLog.complete()` sets `guardian_defeated` and `heart_fragment_1`.

A player could kill the Forest Guardian and the story would not move. This module
is the adapter that turns simulation events into quest progress, and it is kept
separate from both `Sim` and `QuestLog` so neither has to know about the other.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .content import QuestDatabase
from .state import QuestLog, StateError


class ProgressError(RuntimeError):
    """Raised when an event cannot be mapped onto the active quests."""


@dataclass(slots=True)
class QuestDirector:
    """Feeds simulation events into a quest log.

    Kept dumb on purpose: it recognises a small set of event prefixes and ignores
    everything else, so the simulation can emit whatever the presentation layer
    needs without every new event needing a quest rule.
    """

    quests: QuestDatabase
    log: QuestLog = field(default_factory=QuestLog)
    #: Events that could not be mapped to any active objective, kept for debugging.
    ignored: list[str] = field(default_factory=list)

    #: Which objective ``kind`` each event prefix satisfies. The simulation and the
    #: dialogue runner both emit plain strings, so the mapping lives here rather
    #: than in their code.
    KINDS: dict[str, str] = field(
        default_factory=lambda: {
            "boss_defeated": "defeat",
            "enemy_died": "defeat",
            "player_reached": "reach",
            "arrived_at": "reach",
            "talked_to": "talk_to",
            "collected": "collect",
            # Dialogue trees report the NPC the player just finished talking to.
            "dialogue_finished": "talk_to",
        }
    )

    def feed(self, events: list[str], *, target: str | None = None, amount: int = 1) -> list[str]:
        """Apply one tick's events. Returns quests that completed this tick.

        ``target`` names what the event refers to (``boss_forest_guardian``,
        ``slime``, ``beacon_panel``). Objectives match on it, so a quest asking for
        "the guardian" is not satisfied by killing a slime.

        ``amount`` is how many units the event is worth - a ``collect`` event that
        picked up three shards should pass 3, not be called three times.
        """
        completed: list[str] = []
        for quest_id in list(self.log.active):
            quest = self.quests.get(quest_id)
            for objective in quest.objectives:
                if not self._matches(objective, events, target):
                    continue
                self._advance(quest, objective.id, amount)
            # Completion is checked once, after every matching objective has been advanced -
            # not only for the objective that matched *this* tick. The previous version
            # relied on the last objective to complete the quest, which is true only while
            # both objectives are satisfied in one tick. A player who walked to the gate on
            # one tick and talked to Saro on the next never finished `v01_beacon`: each
            # objective reached its requirement, and nothing ever asked whether the quest
            # was done. The act's first quest could not be completed by playing it.
            if self.log.is_complete(quest) and quest_id not in self.log.completed:
                completed.append(quest_id)
                self._grant(quest)
        return completed

    def _matches(self, objective, events: list[str], target: str | None) -> bool:
        wanted_kind = objective.kind
        wanted_target = objective.target
        for event in events:
            kind = self.KINDS.get(event)
            if kind is None or kind != wanted_kind:
                continue
            # A typed objective needs the right target. Untargeted quests (target
            # is None) accept any event of the right kind.
            if wanted_target is None:
                return True
            if target is not None and target == wanted_target:
                return True
        return False

    def _advance(self, quest, objective_id: str, amount: int = 1) -> bool:
        try:
            return self.log.progress_objective(quest, objective_id, amount)
        except StateError:
            # Already complete or not active; feeding twice must not raise.
            return False

    def _grant(self, quest) -> None:
        """Complete the quest and move to its ``next_quest`` when present."""
        try:
            self.log.complete(quest)
        except StateError:
            return
        if quest.next_quest:
            try:
                self.log.accept(self.quests.get(quest.next_quest))
            except StateError:
                # Already accepted or completed; accepting twice is not an error
                # the player should ever see.
                pass
