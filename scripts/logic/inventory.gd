## Inventory with stacking and a hard capacity limit, ported from `tools/aether_sim/inventory.py`.
##
## Rules that matter for correctness and for the later network authority:
##
## * **adding is atomic per call** - a partial add never leaves a half-state. The Python
##   version gets this by doing a dry run first; so does this one.
## * **removing more than present is an error**, never a silent clamp.
## * **slots are positional** so the UI can render a stable grid.
##
## `Stack` is a small enough type that it lives in this file rather than its own: GDScript
## allows one `class_name` per file, so a second class would have to be a nested class,
## which the parity translator cannot handle (one class per file). It is represented as a
## `Dictionary` with `item_id` and `count` - the same two fields, and `Stack(...)` in the
## Python code reads as `_stack(item_id, count)` here.
##
## An empty slot is `null`, exactly as in Python. That is what `snapshot`/save round-trips
## need: a save with 24 slots must keep its holes, or the UI grid reflows on reload.
class_name Inventory
extends RefCounted

## Sentinel for "no item here". `null` is the engine's spelling; a helper keeps call sites
## reading the same on both sides.
const EMPTY_SLOT: int = -1

var items: ItemDatabase
var capacity: int
## Ordered slot contents; `null` is an empty slot. Assigned in `_init`, never as a
## class-level initialiser - see the P1-06/P1-09 note about shared arrays.
var stacks: Array

var _valid: bool = true


func _init(p_items: ItemDatabase = null, p_capacity: int = 24) -> void:
	items = p_items
	capacity = p_capacity
	stacks = []
	if capacity < 1:
		push_error("capacity must be at least one slot")
		_valid = false
		capacity = 1
	while stacks.size() < capacity:
		stacks.append(null)


func is_valid() -> bool:
	return _valid


## A stack record: `{item_id, count}`. The Python `Stack` dataclass has the same fields.
static func _stack(item_id: String, count: int) -> Dictionary:
	return {"item_id": item_id, "count": count}


# -- queries -----------------------------------------------------------------


func count_of(item_id: String) -> int:
	var total: int = 0
	for stack in stacks:
		if stack != null and stack["item_id"] == item_id:
			total += int(stack["count"])
	return total


func free_slots() -> int:
	var total: int = 0
	for stack in stacks:
		if stack == null:
			total += 1
	return total


func is_empty() -> bool:
	for stack in stacks:
		if stack != null:
			return false
	return true


# -- mutation ----------------------------------------------------------------


## Add items, filling existing stacks first.
##
## Refuses on unknown item, non-positive amount, or when the inventory cannot hold
## everything. **Nothing is added in that case** - the dry run below is what makes that
## true, and `test_inventory_parity.py` checks it by comparing both sides after a refusal.
func add(item_id: String, amount: int = 1) -> bool:
	if amount < 1:
		push_error("amount must be positive")
		return false
	var item: ItemData = items.find(item_id)
	if item == null:
		return false

	# dry run first: atomicity beats partial success
	var needed: int = _slots_needed(item, amount)
	# `needed` is already net of the room inside existing stacks, so it is compared with
	# the empty slots only. Adding `_slots_with_room(item)` counted that room twice and let
	# an add through that could not be placed - it then filled the stacks, hit the
	# unreachable branch, and left items lost while reporting failure (see inventory.py).
	if needed > free_slots():
		push_error("inventory full: cannot add %d x '%s'" % [amount, item_id])
		return false

	var remaining: int = amount
	var index: int = 0
	while index < stacks.size():
		if remaining == 0:
			break
		var stack = stacks[index]
		if stack == null or stack["item_id"] != item_id or int(stack["count"]) >= item.stack_max:
			index += 1
			continue
		var room: int = item.stack_max - int(stack["count"])
		var take: int = mini(room, remaining)
		stacks[index] = _stack(item_id, int(stack["count"]) + take)
		remaining -= take
		index += 1

	index = 0
	while index < stacks.size():
		if remaining == 0:
			break
		if stacks[index] != null:
			index += 1
			continue
		var take2: int = mini(item.stack_max, remaining)
		stacks[index] = _stack(item_id, take2)
		remaining -= take2
		index += 1

	if remaining != 0:
		# Guarded by the dry run; reaching here means the two disagree, which is a bug in
		# this file and must be loud.
		push_error("internal error: %d items unplaced" % remaining)
		_valid = false
		return false
	return true


## Remove items from the last stacks backwards.
##
## Refuses when fewer than `amount` are present, and changes nothing in that case.
func remove(item_id: String, amount: int = 1) -> bool:
	if amount < 1:
		push_error("amount must be positive")
		return false
	var present: int = count_of(item_id)
	if present < amount:
		push_error("not enough '%s': have %d, need %d" % [item_id, present, amount])
		return false
	var remaining: int = amount
	var index: int = stacks.size() - 1
	while index >= 0:
		var stack = stacks[index]
		if stack == null or stack["item_id"] != item_id:
			index -= 1
			continue
		var take: int = mini(int(stack["count"]), remaining)
		var left: int = int(stack["count"]) - take
		if left > 0:
			stacks[index] = _stack(item_id, left)
		else:
			stacks[index] = null
		remaining -= take
		if remaining == 0:
			break
		index -= 1
	return true


func to_dict() -> Dictionary:
	var raw_stacks: Array = []
	for stack in stacks:
		if stack == null:
			raw_stacks.append(null)
		else:
			raw_stacks.append(_stack(str(stack["item_id"]), int(stack["count"])))
	return {"capacity": capacity, "stacks": raw_stacks}


## Rebuild from a save. Refuses anything inconsistent with the content database.
##
## A save that references an item the game no longer has is a migration problem, and
## silently dropping the slot would delete a player's item on load.
static func from_dict(raw: Dictionary, p_items: ItemDatabase) -> Inventory:
	var p_capacity: int = 24
	if raw.has("capacity"):
		p_capacity = int(raw["capacity"])
	var inv := Inventory.new(p_items, p_capacity)
	if not raw.has("stacks"):
		push_error("save has no stacks")
		inv._valid = false
		return inv
	var raw_stacks: Array = raw["stacks"]
	if raw_stacks.size() != p_capacity:
		push_error("save slot count does not match capacity")
		inv._valid = false
		return inv
	var index: int = 0
	while index < raw_stacks.size():
		var entry = raw_stacks[index]
		if entry != null:
			if typeof(entry) != TYPE_DICTIONARY:
				push_error("slot %d is malformed" % index)
				inv._valid = false
				return inv
			var item_id: String = str(entry["item_id"])
			var count: int = int(entry["count"])
			if not p_items.has(item_id):
				push_error("slot %d holds unknown item '%s'" % [index, item_id])
				inv._valid = false
				return inv
			if count > p_items.find(item_id).stack_max:
				push_error("slot %d exceeds stack_max" % index)
				inv._valid = false
				return inv
			inv.stacks[index] = _stack(item_id, count)
		index += 1
	return inv


# -- helpers -----------------------------------------------------------------


## How many new slots `amount` of `item` needs, given existing room.
func _slots_needed(item: ItemData, amount: int) -> int:
	var room: int = 0
	for stack in stacks:
		if stack != null and stack["item_id"] == item.id and int(stack["count"]) < item.stack_max:
			room += item.stack_max - int(stack["count"])
	var remaining: int = amount - room
	if remaining <= 0:
		return 0
	return (remaining + item.stack_max - 1) / item.stack_max
