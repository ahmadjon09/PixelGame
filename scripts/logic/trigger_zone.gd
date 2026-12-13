## An anchor plus the set of bodies currently inside it, ported from `TriggerZone` in
## `tools/aether_sim/triggers.py`.
##
## The rule that matters, and it was learned the hard way: **firing is edge-triggered, not
## once-per-lifetime.** The lifetime model was the first version and a playthrough caught it
## — `v05_binding` asks the player to *return* to the beacon, but they had already been there
## during `v01_beacon`, so a once-per-body zone never fired again and the act could not be
## finished.
##
## Edge detection is also the honest reading of "reached": a player idling inside the arena
## is not reaching it sixty times a second.
class_name TriggerZone
extends RefCounted

## The anchor this zone covers: `{id, tile_x, tile_y, radius}`.
var anchor: Dictionary

## Body ids currently inside the zone. Id 0 is the player in this codebase, so 0 is a valid
## body; only negatives are rejected.
var inside: Dictionary


func _init(p_anchor: Dictionary = {}) -> void:
	anchor = p_anchor
	inside = {}


func zone_id() -> String:
	return anchor["id"]


## The zone's centre in milli-units. An anchor's tile position is in tiles, the player's
## position is in milli-units, and the conversion lives right here so callers never mix the
## two - a class of bug that has bitten this project before (BUG-007).
func center() -> Vector2i:
	return Vector2i(int(anchor["tile_x"]) * World.TILE_MILLI, int(anchor["tile_y"]) * World.TILE_MILLI)


func radius_milli() -> int:
	return int(anchor["radius"]) * World.TILE_MILLI


## True when `point` is inside the zone. Circle test, squared to avoid a square root.
func contains(point: Vector2i) -> bool:
	var dx: int = point.x - center().x
	var dy: int = point.y - center().y
	var radius: int = radius_milli()
	return dx * dx + dy * dy <= radius * radius


## True on the tick `body_id` crosses from outside to inside.
##
## Standing still returns false every subsequent tick; leaving and coming back returns true
## again. Duplicate quest progress is prevented by `QuestLog.progress_objective`, which
## clamps to the objective's amount - not by refusing to notice that the player came back.
func enter(body_id: int, point: Vector2i) -> bool:
	if body_id < 0:
		push_error("body id must not be negative, got %d" % body_id)
		return false
	if not contains(point):
		inside.erase(body_id)
		return false
	if inside.has(body_id):
		return false
	inside[body_id] = true
	return true


## Forget occupancy. `body_id` of -1 means "everyone", which is why the default is a
## sentinel rather than `null`: GDScript's typed parameters cannot carry a null default
## through the parity translator.
func reset(body_id: int = -1) -> void:
	if body_id < 0:
		inside.clear()
	else:
		inside.erase(body_id)


func to_dict() -> Dictionary:
	var bodies: Array = inside.keys()
	bodies.sort()
	return {"id": zone_id(), "inside": bodies}
