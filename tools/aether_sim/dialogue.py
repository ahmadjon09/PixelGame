"""Dialogue engine: branching lines, conditions and flags (Phase 5 logic).

The story bible says every dialogue tree must record: id, speaker, conditions,
full lines, choices, consequences, repeat behaviour. This module is that
structure as data plus a small runner.

Rules that matter:
  * a line can be shown once, always, or only until a flag is set
  * a choice is only offered when its condition passes - never shown-then-denied
  * consequences are flags, not hidden side effects
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .content import ContentError, _load_payload, _require_id  # shared validators


class DialogueError(ValueError):
    """Raised on an illegal dialogue operation."""


#: How many times a line may be shown.
REPEAT_MODES: frozenset[str] = frozenset({"once", "repeat", "until_flag"})


@dataclass(frozen=True, slots=True)
class Choice:
    """A player-facing option. ``requires`` gates visibility."""

    id: str
    text_key: str
    goto: str
    requires: tuple[str, ...] = ()
    sets_flags: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _require_id(self.id, "choice")
        if not self.goto:
            raise DialogueError(f"choice {self.id!r} must go somewhere")


@dataclass(frozen=True, slots=True)
class Line:
    """One spoken line and its optional branching."""

    id: str
    speaker: str
    text_key: str
    next_line: str = ""
    choices: tuple[Choice, ...] = ()
    requires: tuple[str, ...] = ()
    repeat: str = "repeat"
    sets_flags: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _require_id(self.id, "line")
        if not self.speaker:
            raise DialogueError(f"line {self.id!r} needs a speaker")
        if self.repeat not in REPEAT_MODES:
            raise DialogueError(f"line {self.id!r} has unknown repeat mode {self.repeat!r}")
        if self.choices and self.next_line:
            raise DialogueError(
                f"line {self.id!r} cannot have both choices and a next_line"
            )
        if not self.choices and not self.next_line and self.repeat == "repeat":
            # A terminal line is fine, but it must be marked as such.
            pass

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "Line":
        try:
            choices = tuple(
                Choice(
                    id=str(c["id"]),
                    text_key=str(c["text_key"]),
                    goto=str(c["goto"]),
                    requires=tuple(str(f) for f in c.get("requires", [])),
                    sets_flags=tuple(str(f) for f in c.get("sets_flags", [])),
                )
                for c in raw.get("choices", [])
            )
            return cls(
                id=str(raw["id"]),
                speaker=str(raw["speaker"]),
                text_key=str(raw["text_key"]),
                next_line=str(raw.get("next_line", "")),
                choices=choices,
                requires=tuple(str(f) for f in raw.get("requires", [])),
                repeat=str(raw.get("repeat", "repeat")),
                sets_flags=tuple(str(f) for f in raw.get("sets_flags", [])),
            )
        except KeyError as exc:
            raise DialogueError(f"line is missing field {exc.args[0]!r}") from exc


@dataclass(frozen=True, slots=True)
class DialogueTree:
    """A named set of lines. ``entry`` is where a conversation starts."""

    id: str
    npc: str
    entry: str
    lines: dict[str, Line]

    def __post_init__(self) -> None:
        _require_id(self.id, "dialogue")
        if self.entry not in self.lines:
            raise DialogueError(f"tree {self.id!r} entry {self.entry!r} does not exist")
        for line in self.lines.values():
            if line.next_line and line.next_line not in self.lines:
                raise DialogueError(
                    f"line {line.id!r} points to missing next_line {line.next_line!r}"
                )
            for choice in line.choices:
                if choice.goto not in self.lines:
                    raise DialogueError(
                        f"choice {choice.id!r} points to missing line {choice.goto!r}"
                    )

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "DialogueTree":
        lines: dict[str, Line] = {}
        for entry in raw.get("lines", []):
            line = Line.from_dict(entry)
            if line.id in lines:
                raise DialogueError(f"duplicate line id {line.id!r}")
            lines[line.id] = line
        if not lines:
            raise DialogueError("dialogue tree has no lines")
        return cls(
            id=str(raw["id"]),
            npc=str(raw.get("npc", "")),
            entry=str(raw["entry"]),
            lines=lines,
        )


@dataclass(slots=True)
class DialogueRunner:
    """Walks a tree against the current world flags and records what was said."""

    tree: DialogueTree
    flags: set[str] = field(default_factory=set)
    seen: set[str] = field(default_factory=set)
    current: str = ""
    finished: bool = False

    def __post_init__(self) -> None:
        self.current = self.tree.entry

    def visible_choices(self) -> list[Choice]:
        """Choices the player may actually pick right now.

        A line's own ``requires`` gates the whole node: if the line is not
        available, none of its choices are. (BUG-006: the first version only
        checked the choice's own requirements, so Mira's endgame choice was
        offered before the guardian had been beaten.)
        """
        # A finished conversation has no choices. `current_line` raises here, which made
        # every caller guard with `if runner.finished` before asking - and the end-to-end
        # Act I test crashed with `DialogueError: dialogue already finished` because it did
        # not. "Nothing to pick" is a truthful answer for a conversation that is over, so
        # this returns [] rather than raising. GDScript has no exceptions and cannot raise;
        # the two implementations must answer the same question the same way.
        if self.finished:
            return []
        line = self.current_line()
        if not self._line_visible(line):
            return []
        return [c for c in line.choices if all(f in self.flags for f in c.requires)]

    def current_line(self) -> Line:
        if self.finished:
            raise DialogueError("dialogue already finished")
        try:
            return self.tree.lines[self.current]
        except KeyError:
            raise DialogueError(f"current line {self.current!r} does not exist") from None

    def advance(self) -> Line:
        """Show the current line and move to its next line if it is linear.

        Returns the line that was just shown. A line whose gate is unmet is skipped
        rather than shown as an empty box. When a linear line leads on, the *next*
        line becomes current - so callers that want the line now on screen should
        read `current`, and `seen` records every line the player was actually shown.
        """
        line = self.current_line()
        if not self._line_visible(line):
            if line.next_line:
                self.current = line.next_line
                return self.advance()
            # The gate is unmet and there is nowhere else to go: the conversation
            # ends without ever showing this line, so it is not added to `seen`.
            self.finished = True
            return line

        self.seen.add(line.id)
        self.flags.update(line.sets_flags)
        if line.choices:
            return line
        if line.next_line:
            self.current = line.next_line
        else:
            self.finished = True
        return line

    def choose(self, choice_id: str) -> Line:
        """Take a choice. Gated choices are not selectable, only hidden."""
        line = self.current_line()
        choice = next((c for c in line.choices if c.id == choice_id), None)
        if choice is None:
            raise DialogueError(f"line {line.id!r} has no choice {choice_id!r}")
        if not all(f in self.flags for f in choice.requires):
            raise DialogueError(f"choice {choice_id!r} is not available yet")
        if not self._line_visible(line):
            raise DialogueError(
                f"line {line.id!r} is not available yet, so its choices cannot be taken"
            )
        # Taking a choice proves the player was shown the line. It was missing from
        # `seen`, so `repeat: "once"` never suppressed a branch node: Mira's
        # `final_choice` - the entire Act I ending - could be offered again on a
        # later visit, and `seen` (the honest record of what the player saw) did
        # not contain it at all.
        self.seen.add(line.id)
        self.flags.update(line.sets_flags)
        self.flags.update(choice.sets_flags)
        self.current = choice.goto
        return self.current_line()

    def completed_event(self) -> str | None:
        """The quest-facing event for this conversation, once it is over.

        Returns ``talked_to`` when the tree finished, else ``None``. The dialogue
        module deliberately does not import the quest system: it reports *what
        happened*, and `QuestDirector` decides what that is worth - the same split
        the simulation uses for its own events.
        """
        return "talked_to" if self.finished else None

    def npc_target(self) -> str:
        """The objective target this tree satisfies (``npc_saro``, ``npc_mira``)."""
        return self.tree.npc

    def _line_visible(self, line: Line) -> bool:
        if any(f not in self.flags for f in line.requires):
            return False
        if line.repeat == "once" and line.id in self.seen:
            return False
        return True


def load_dialogue_tree(path: Path) -> DialogueTree:
    """Load one dialogue tree file.

    Envelope: ``{"schema_version": 1, "dialogue": { ...tree... }}``
    """
    if not path.is_file():
        raise ContentError(f"content file not found: {path}")
    import json

    payload: Any = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ContentError(f"{path.name} must contain a JSON object")
    if payload.get("schema_version") != 1:
        raise ContentError(f"{path.name} schema_version must be 1")
    tree_raw = payload.get("dialogue")
    if not isinstance(tree_raw, dict):
        raise ContentError(f"{path.name} must contain a 'dialogue' object")
    return DialogueTree.from_dict(tree_raw)
