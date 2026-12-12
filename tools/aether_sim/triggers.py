"""Spatial triggers: the player *walking* somewhere produces an event.

Before this module, `player_reached` was fed by hand. `docs/verification/P6-04.md`
says so plainly:

    Steps 1, 3 and 6 are fed as `player_reached` events because there is no
    spatial trigger volume; a player walking to the gate does not yet produce
    that event.

That is the difference between an act that is playable by script and one a person
can actually play. This module closes it: anchors already exist in the world
(`worldgen.Anchor`), they already carry ids that match quest targets
(`guardian_arena`), and nothing was looking at the player's position.

Design notes:

- Triggers fire **once per body per anchor**. Walking out and back in must not
  re-fire, because a quest objective is not a light switch.
- Firing is edge-triggered: it happens on entry, not while standing inside. A
  player idling in the arena is not "reaching" it 60 times a second.
- Body id 0 is the player, matching `Sim`'s own convention.
- The anchor radius is in tiles, the player position is in milli-units; the
  conversion lives here so callers never mix the two (a class of bug that has
  bitten this project before - BUG-007).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .vec import Vec2
from .world import TILE_MILLI
from .worldgen import Anchor


class TriggerError(ValueError):
    """Raised when a trigger is configured in a way that cannot work."""


@dataclass(slots=True)
class TriggerZone:
    """An anchor plus the set of bodies that have already been counted."""

    anchor: Anchor
    #: Body ids currently inside the zone. Firing is *edge-triggered*: an event is
    #: produced when a body crosses from outside to inside, not while it stands
    #: there and not once-per-lifetime.
    #:
    #: The lifetime model was wrong and a playthrough caught it: `v05_binding` asks
    #: the player to *return* to the beacon, but they had already been there during
    #: `v01_beacon`, so a once-per-body zone never fired again and the act could not
    #: be finished. Edge detection is also the honest reading of "reached".
    #:
    #: Id 0 is the player in this codebase, so 0 is a valid body; only negatives are
    #: rejected.
    _inside: set[int] = field(default_factory=set)

    @property
    def id(self) -> str:
        return self.anchor.id

    @property
    def center(self) -> Vec2:
        return Vec2(self.anchor.tile_x * TILE_MILLI, self.anchor.tile_y * TILE_MILLI)

    @property
    def radius_milli(self) -> int:
        return self.anchor.radius * TILE_MILLI

    def contains(self, pos: Vec2) -> bool:
        """True when ``pos`` is inside the zone. Circle test, squared to avoid sqrt."""
        dx = pos.x - self.center.x
        dy = pos.y - self.center.y
        return dx * dx + dy * dy <= self.radius_milli * self.radius_milli

    def enter(self, body_id: int, pos: Vec2) -> bool:
        """Return True on the tick ``body_id`` crosses from outside to inside.

        Standing still returns False every subsequent tick; leaving and coming back
        returns True again. Duplicate quest progress is prevented by
        `QuestLog.progress_objective`, which clamps to the objective's amount - not
        by refusing to notice that the player came back.
        """
        if body_id < 0:
            raise TriggerError(f"body id must not be negative, got {body_id!r}")
        if not self.contains(pos):
            self._inside.discard(body_id)
            return False
        if body_id in self._inside:
            return False
        self._inside.add(body_id)
        return True

    def reset(self, body_id: int | None = None) -> None:
        """Forget occupancy. Used by tests and by respawn logic."""
        if body_id is None:
            self._inside.clear()
        else:
            self._inside.discard(body_id)


@dataclass(slots=True)
class TriggerMap:
    """All trigger zones for a world, keyed by anchor id."""

    zones: dict[str, TriggerZone] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if len(self.zones) != len({z.id for z in self.zones.values()}):
            raise TriggerError("duplicate trigger zone ids")

    @classmethod
    def from_anchors(cls, anchors: tuple[Anchor, ...] | list[Anchor]) -> "TriggerMap":
        zones: dict[str, TriggerZone] = {}
        for anchor in anchors:
            if anchor.id in zones:
                raise TriggerError(f"duplicate anchor id {anchor.id!r}")
            zones[anchor.id] = TriggerZone(anchor)
        return cls(zones=zones)

    def entering(self, body_id: int, pos: Vec2) -> list[str]:
        """Ids of the zones ``body_id`` newly entered at ``pos``.

        Checked in a deterministic order (sorted by id) so a player standing on the
        boundary between two zones gets the same event order on every machine.
        """
        fired: list[str] = []
        for zone_id in sorted(self.zones):
            if self.zones[zone_id].enter(body_id, pos):
                fired.append(zone_id)
        return fired

    def reset(self, body_id: int | None = None) -> None:
        for zone in self.zones.values():
            zone.reset(body_id)
