"""NPCs as bodies the player can actually walk up to and talk to.

Until now `interact` appended the string ``"interacted"`` to the event log and
checked nothing. Saro and Mira existed as dialogue *files* and as quest *targets*,
but not as anything in the world: the Act I playthrough walked to Mira's workshop and
opened her tree by handing the sim a runner from outside. There was nobody there.

This module puts them in the world. An `Npc` is a body at a tile with a dialogue tree
id, and `Sim` finds the nearest one within `INTERACT_RANGE_MILLI` when the player
presses interact.

Deliberate limits:

- **No movement, no schedule.** NPCs stand where they are placed. A day/night routine
  is a Phase 9 concern and inventing one here would be guessing.
- **Range is the player's reach, not a generous bubble.** The same 20 px that melee
  uses, because two different "close enough" numbers in one game is how players end up
  mashing a button that does nothing.
- **The nearest NPC wins in a tie-broken, deterministic order**, so two NPCs standing
  together cannot make `interact` flicker between them.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .vec import Vec2
from .world import TILE_MILLI, World

#: How close the player must be to talk. Matches the melee reach (20 px) on purpose.
INTERACT_RANGE_MILLI: int = 20 * 1000


class NpcError(ValueError):
    """Raised when an NPC is configured in a way that cannot work."""


@dataclass(slots=True)
class Npc:
    """A standing person with a name, a spot, and a conversation."""

    id: str  #: Quest target, e.g. ``npc_saro``.
    dialogue_id: str  #: Dialogue tree id, e.g. ``saro_act1``.
    pos: Vec2
    display_name: str = ""

    def __post_init__(self) -> None:
        if not self.id:
            raise NpcError("an NPC needs an id")
        if not self.dialogue_id:
            raise NpcError(f"NPC {self.id!r} needs a dialogue tree")
        if self.pos.x < 0 or self.pos.y < 0:
            raise NpcError(f"NPC {self.id!r} is at a negative position {self.pos}")

    def distance_to(self, pos: Vec2) -> int:
        """Squared distance, so callers never need `sqrt` to compare."""
        dx = pos.x - self.pos.x
        dy = pos.y - self.pos.y
        return dx * dx + dy * dy

    def in_range(self, pos: Vec2) -> bool:
        return self.distance_to(pos) <= INTERACT_RANGE_MILLI * INTERACT_RANGE_MILLI


@dataclass(slots=True)
class NpcRoster:
    """Everyone standing in a world, keyed by id."""

    npcs: dict[str, Npc] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for npc_id, npc in self.npcs.items():
            if npc_id != npc.id:
                raise NpcError(f"roster key {npc_id!r} does not match NPC id {npc.id!r}")

    def add(self, npc: Npc) -> None:
        if npc.id in self.npcs:
            raise NpcError(f"an NPC with id {npc.id!r} already exists")
        self.npcs[npc.id] = npc

    def nearest(self, pos: Vec2, *, range_milli: int = INTERACT_RANGE_MILLI) -> Npc | None:
        """The closest NPC within range, ties broken by id for determinism."""
        limit = range_milli * range_milli
        candidates = [n for n in self.npcs.values() if n.distance_to(pos) <= limit]
        if not candidates:
            return None
        return min(candidates, key=lambda n: (n.distance_to(pos), n.id))

    def __len__(self) -> int:
        return len(self.npcs)


def place_on_anchor(world: World, anchor, npc_id: str, dialogue_id: str, *, display_name: str = "") -> Npc:
    """Stand an NPC on an anchor's tile, refusing anywhere unwalkable.

    An NPC inside a wall can never be talked to and never shows up as a bug - the
    player just presses interact at the wall and nothing happens.
    """
    tile_x, tile_y = anchor.tile_x, anchor.tile_y
    if not (0 <= tile_x < world.width and 0 <= tile_y < world.height):
        raise NpcError(f"NPC {npc_id!r} would stand outside the world at {(tile_x, tile_y)}")
    if world.is_solid_tile(tile_x, tile_y):
        raise NpcError(f"NPC {npc_id!r} would stand inside a wall at {(tile_x, tile_y)}")
    return Npc(
        id=npc_id,
        dialogue_id=dialogue_id,
        pos=Vec2(tile_x * TILE_MILLI + TILE_MILLI // 2, tile_y * TILE_MILLI + TILE_MILLI // 2),
        display_name=display_name,
    )


#: The act's cast. Tuple order is (npc id, dialogue file stem, anchor, display name).
#: The file stem matches `data/dialogue/<stem>.json`, so a missing file is a test
#: failure rather than a mystery at runtime.
ACT1_CAST: tuple[tuple[str, str, str, str], ...] = (
    ("npc_saro", "npc_saro_act1", "village_clearing", "Saro"),
    ("npc_mira", "npc_mira_act1", "mira_workshop", "Mira"),
)


def act1_roster(world: World, anchors) -> NpcRoster:
    """Build the Act I cast for a world, placed by anchor id.

    Raises:
        NpcError: if an anchor the cast needs is missing from ``anchors``.
    """
    by_id = {a.id: a for a in anchors}
    roster = NpcRoster()
    for npc_id, dialogue_id, anchor_id, display_name in ACT1_CAST:
        anchor = by_id.get(anchor_id)
        if anchor is None:
            raise NpcError(f"the act's cast needs anchor {anchor_id!r}, which is missing")
        roster.add(place_on_anchor(world, anchor, npc_id, dialogue_id, display_name=display_name))
    return roster
