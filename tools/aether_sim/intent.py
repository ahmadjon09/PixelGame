"""Player intent: the only way the simulation receives commands.

An ``Intent`` is data, never a key press. The input adapter (keyboard today,
network packets in Phase 13) produces intents; the simulation only consumes
them. This is contract C1 in docs/HARNESS_SPEC.md.
"""

from __future__ import annotations

from dataclasses import dataclass, field

#: Actions the simulation understands. Kept tiny on purpose; unknown actions
#: are a data error, not a silent no-op.
KNOWN_ACTIONS: frozenset[str] = frozenset(
    {"interact", "attack", "dash", "inventory", "pause", "sprint"}
)


@dataclass(frozen=True, slots=True)
class Intent:
    """One tick of player intent.

    Attributes:
        move_x: -1, 0 or 1 on the X axis.
        move_y: -1, 0 or 1 on the Y axis.
        actions: Actions triggered on this tick (edge-triggered, not held).
    """

    move_x: int = 0
    move_y: int = 0
    actions: frozenset[str] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        if self.move_x not in (-1, 0, 1):
            raise ValueError(f"move_x must be -1/0/1, got {self.move_x!r}")
        if self.move_y not in (-1, 0, 1):
            raise ValueError(f"move_y must be -1/0/1, got {self.move_y!r}")
        unknown = self.actions - KNOWN_ACTIONS
        if unknown:
            raise ValueError(f"unknown action(s): {sorted(unknown)}")

    @property
    def has_attack(self) -> bool:
        return "attack" in self.actions

    @property
    def has_interact(self) -> bool:
        return "interact" in self.actions

    def to_dict(self) -> dict[str, object]:
        return {
            "move_x": self.move_x,
            "move_y": self.move_y,
            "actions": sorted(self.actions),
        }

    @classmethod
    def from_dict(cls, raw: dict[str, object]) -> "Intent":
        return cls(
            move_x=int(raw.get("move_x", 0)),
            move_y=int(raw.get("move_y", 0)),
            actions=frozenset(str(a) for a in raw.get("actions", [])),  # type: ignore[union-attr]
        )


NEUTRAL: Intent = Intent()
