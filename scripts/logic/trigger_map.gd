## All trigger zones for a world, keyed by anchor id, ported from `TriggerMap` in
## `tools/aether_sim/triggers.py`.
##
## This is what turns *walking* into an event. Before it, `player_reached` was fed by hand;
## the P6-04 verification note said so plainly:
##
##     Steps 1, 3 and 6 are fed as `player_reached` events because there is no spatial
##     trigger volume; a player walking to the gate does not yet produce that event.
##
## That is the difference between an act that is playable by a script and one a person can
## actually play.
class_name TriggerMap
extends RefCounted

var zones: Dictionary


func _init() -> void:
	zones = {}


func size() -> int:
	return zones.size()


func has(zone_id: String) -> bool:
	return zones.has(zone_id)


func find(zone_id: String) -> TriggerZone:
	if not zones.has(zone_id):
		push_error("unknown trigger zone '%s'" % zone_id)
		return null
	return zones[zone_id]


## Build a zone per anchor, refusing a duplicate id.
##
## `anchors` is a list of `{id, tile_x, tile_y, radius}` dictionaries - the shape
## `worldgen.py` produces. A duplicate anchor id would make one of the two zones
## unreachable, and which one depends on list order.
static func from_anchors(anchors: Array) -> TriggerMap:
	var map := TriggerMap.new()
	for anchor in anchors:
		var zone_id: String = anchor["id"]
		if map.zones.has(zone_id):
			push_error("duplicate anchor id '%s'" % zone_id)
			map.zones.clear()
			return map
		map.zones[zone_id] = TriggerZone.new(anchor)
	return map


## Ids of the zones `body_id` newly entered at `point`.
##
## Checked in a deterministic order (sorted by id) so a player standing on the boundary
## between two zones gets the same event order on every machine. Directory iteration order
## is insertion order, which depends on the content file - not on anything the player did.
func entering(body_id: int, point: Vector2i) -> Array:
	var fired: Array = []
	var zone_ids: Array = zones.keys()
	zone_ids.sort()
	for zone_id in zone_ids:
		if zones[zone_id].enter(body_id, point):
			fired.append(zone_id)
	return fired


func reset(body_id: int = -1) -> void:
	for zone_id in zones:
		zones[zone_id].reset(body_id)


func to_dict() -> Dictionary:
	var out: Dictionary = {}
	var zone_ids: Array = zones.keys()
	zone_ids.sort()
	for zone_id in zone_ids:
		out[zone_id] = zones[zone_id].to_dict()
	return out
