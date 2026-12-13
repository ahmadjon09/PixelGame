"""Inventory with stacking and a hard capacity limit (Phase 3 logic).

Rules that matter for correctness and for the later network authority:
  * adding is atomic per call - a partial add never leaves a half-state
  * removing more than present is an error, never a silent clamp
  * slots are positional so the UI can render a stable grid
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .content import ItemData, ItemDatabase


class InventoryError(RuntimeError):
    """Raised on an illegal inventory operation."""


@dataclass(frozen=True, slots=True)
class Stack:
    """A number of identical items occupying one slot."""

    item_id: str
    count: int

    def __post_init__(self) -> None:
        if self.count < 1:
            raise InventoryError(f"stack of {self.item_id!r} must hold at least 1")
        if not self.item_id:
            raise InventoryError("stack needs an item id")

    def to_dict(self) -> dict[str, object]:
        return {"item_id": self.item_id, "count": self.count}


@dataclass(slots=True)
class Inventory:
    """Fixed-size slot grid.

    Attributes:
        capacity: Number of slots.
        stacks: Ordered slot contents; ``None`` is an empty slot.
        items: Content database used to resolve stacking rules.
    """

    items: ItemDatabase
    capacity: int = 24
    stacks: list[Stack | None] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.capacity < 1:
            raise InventoryError("capacity must be at least one slot")
        while len(self.stacks) < self.capacity:
            self.stacks.append(None)
        if len(self.stacks) > self.capacity:
            raise InventoryError("more stacks than capacity")

    # -- queries -------------------------------------------------------------

    def count_of(self, item_id: str) -> int:
        return sum(s.count for s in self.stacks if s is not None and s.item_id == item_id)

    def free_slots(self) -> int:
        return sum(1 for s in self.stacks if s is None)

    def is_empty(self) -> bool:
        return all(s is None for s in self.stacks)

    # -- mutation ------------------------------------------------------------

    def add(self, item_id: str, amount: int = 1) -> None:
        """Add items, filling existing stacks first.

        Raises:
            InventoryError: on unknown item, non-positive amount, or when the
            inventory cannot hold everything. Nothing is added in that case.
        """
        if amount < 1:
            raise InventoryError("amount must be positive")
        item: ItemData = self.items.get(item_id)  # raises ContentError if unknown

        # dry run first: atomicity beats partial success.
        #
        # `needed` is already net of the room inside existing stacks (see `_slots_needed`),
        # so it must be compared against the *empty* slots only. Adding
        # `_slots_with_room(item)` here counted that room twice, and the guard then let
        # through adds that did not fit: `[50/50, 48/50]` in a 2-slot bag accepted 50 more
        # wood, placed 52, and raised "internal error: 48 items unplaced" *after* mutating
        # the bag. The items were lost and the caller was told the add failed.
        needed = self._slots_needed(item, amount)
        if needed > self.free_slots():
            raise InventoryError(
                f"inventory full: cannot add {amount}x {item_id!r}"
            )

        remaining = amount
        for index, stack in enumerate(self.stacks):
            if remaining == 0:
                break
            if stack is None or stack.item_id != item_id or stack.count >= item.stack_max:
                continue
            room = item.stack_max - stack.count
            take = min(room, remaining)
            self.stacks[index] = Stack(item_id, stack.count + take)
            remaining -= take

        for index, stack in enumerate(self.stacks):
            if remaining == 0:
                break
            if stack is not None:
                continue
            take = min(item.stack_max, remaining)
            self.stacks[index] = Stack(item_id, take)
            remaining -= take

        if remaining != 0:  # pragma: no cover - guarded by the dry run
            raise InventoryError(f"internal error: {remaining} items unplaced")

    def remove(self, item_id: str, amount: int = 1) -> None:
        """Remove items from the last stacks backwards.

        Raises:
            InventoryError: if fewer than ``amount`` are present. Nothing changes.
        """
        if amount < 1:
            raise InventoryError("amount must be positive")
        if self.count_of(item_id) < amount:
            raise InventoryError(
                f"not enough {item_id!r}: have {self.count_of(item_id)}, need {amount}"
            )
        remaining = amount
        for index in range(len(self.stacks) - 1, -1, -1):
            stack = self.stacks[index]
            if stack is None or stack.item_id != item_id:
                continue
            take = min(stack.count, remaining)
            left = stack.count - take
            self.stacks[index] = Stack(item_id, left) if left else None
            remaining -= take
            if remaining == 0:
                break

    def to_dict(self) -> dict[str, object]:
        return {
            "capacity": self.capacity,
            "stacks": [s.to_dict() if s else None for s in self.stacks],
        }

    @classmethod
    def from_dict(cls, raw: dict[str, object], items: ItemDatabase) -> "Inventory":
        capacity = int(raw.get("capacity", 24))  # type: ignore[arg-type]
        inv = cls(items=items, capacity=capacity)
        raw_stacks = raw.get("stacks", [])
        if not isinstance(raw_stacks, list):
            raise InventoryError("save stacks must be a list")
        if len(raw_stacks) != capacity:
            raise InventoryError("save slot count does not match capacity")
        for index, entry in enumerate(raw_stacks):
            if entry is None:
                continue
            if not isinstance(entry, dict):
                raise InventoryError(f"slot {index} is malformed")
            stack = Stack(str(entry["item_id"]), int(entry["count"]))  # type: ignore[arg-type]
            if stack.item_id not in items:
                raise InventoryError(f"slot {index} holds unknown item {stack.item_id!r}")
            if stack.count > items.get(stack.item_id).stack_max:
                raise InventoryError(f"slot {index} exceeds stack_max")
            inv.stacks[index] = stack
        return inv

    # -- helpers -------------------------------------------------------------

    def _slots_needed(self, item: ItemData, amount: int) -> int:
        room = 0
        for stack in self.stacks:
            if stack is not None and stack.item_id == item.id and stack.count < item.stack_max:
                room += item.stack_max - stack.count
        remaining = amount - room
        if remaining <= 0:
            return 0
        return (remaining + item.stack_max - 1) // item.stack_max
