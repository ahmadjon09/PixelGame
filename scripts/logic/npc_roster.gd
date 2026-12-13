## Everyone standing in a world, keyed by id, ported from `NpcRoster` in
## `tools/aether_sim/npc.py`.
##
## The one rule worth stating: **the nearest NPC wins, ties broken by id**. Two NPCs standing
## together must not make `interact` flicker between them, and a tie broken by dictionary
## order would do exactly that — GDScript dictionaries keep insertion order, so the winner
## would depend on which file loaded first.
class_name NpcRoster
extends RefCounted

## The act's cast: (npc id, dialogue file stem, anchor id, display name).
##
## The file stem matches `data/dialogue/<stem>.json`, so a missing file is a test failure
## rather than a mystery at runtime.
const ACT1_CAST: Array[String] = [
	"npc_saro|npc_saro_act1|village_clearing|Saro",
	"npc_mira|npc_mira_act1|mira_workshop|Mira",
]

var npcs: Dictionary


func _init() -> void:
	npcs = {}


func size() -> int:
	return npcs.size()


func has(npc_id: String) -> bool:
	return npcs.has(npc_id)


## Look an NPC up, or report the miss. Named `find` for the reason in `item_database.gd`.
func find(npc_id: String) -> Npc:
	if not npcs.has(npc_id):
		push_error("unknown npc id '%s'" % npc_id)
		return null
	return npcs[npc_id]


## Add an NPC, refusing a duplicate id.
##
## Returns `false` on refusal rather than changing anything: a roster that silently dropped
## one of two Saros would place an NPC the level design never asked for.
func add(npc: Npc) -> bool:
	if npc == null or not npc.is_valid():
		return false
	if npcs.has(npc.id):
		push_error("an NPC with id '%s' already exists" % npc.id)
		return false
	npcs[npc.id] = npc
	return true


## The closest NPC within range, ties broken by id for determinism.
##
## Returns `null` when nobody is close enough. A miss is a legitimate outcome (the player
## pressed interact in an empty clearing), not an error.
## `range_milli` defaults to the interact reach (20 px = 20 000 milli-units). Written as a
## number rather than `Npc.INTERACT_RANGE_MILLI` because a default parameter is evaluated
## when the file is *loaded*, before the sibling class is registered, so the name does not
## resolve yet. The constant is still the single source of truth and a test checks the two
## are equal.
func nearest(point: Vector2i, range_milli: int = 20000) -> Npc:
	var limit: int = range_milli * range_milli
	var best: Npc = null
	var best_key: String = ""
	var best_distance: int = 0
	for npc_id in npcs:
		var npc: Npc = npcs[npc_id]
		var distance: int = npc.distance_to(point)
		if distance > limit:
			continue
		# Lexicographic (distance, id): the id comparison is what breaks a tie, and doing
		# it here rather than sorting the whole roster keeps a miss O(n) with no allocation.
		if best == null or distance < best_distance or (distance == best_distance and npc_id < best_key):
			best = npc
			best_key = npc_id
			best_distance = distance
	return best


## Build the Act I cast for a world, placed by anchor id.
##
## `anchors` is a list of `{id, tile_x, tile_y, radius}` dictionaries - the same shape
## `worldgen.py` produces, and the shape `trigger_map.gd` consumes. An anchor is plain data
## with no behaviour, so it is a Dictionary here rather than a class of its own; a class
## would be a second `class_name` in a file that already has one.
##
## The cast's four fields are packed into one `|`-separated string entry in `ACT1_CAST`
## because a nested array constant is a shape the parity translator rebuilds badly.
static func act1_roster(world: World, anchors: Array) -> NpcRoster:
	var by_id: Dictionary = {}
	for anchor in anchors:
		by_id[anchor["id"]] = anchor
	var roster := NpcRoster.new()
	for entry in ACT1_CAST:
		var parts: Array = entry.split("|")
		var npc_id: String = parts[0]
		var dialogue_id: String = parts[1]
		var anchor_id: String = parts[2]
		var display_name: String = parts[3]
		if not by_id.has(anchor_id):
			push_error("the act's cast needs anchor '%s', which is missing" % anchor_id)
			roster.npcs.clear()
			return roster
		var anchor: Dictionary = by_id[anchor_id]
		var npc := Npc.place_on_anchor(
			world, int(anchor["tile_x"]), int(anchor["tile_y"]), npc_id, dialogue_id, display_name
		)
		if not roster.add(npc):
			return roster
	return roster


func to_dict() -> Dictionary:
	var out: Dictionary = {}
	for npc_id in npcs:
		out[npc_id] = npcs[npc_id].to_dict()
	return out
