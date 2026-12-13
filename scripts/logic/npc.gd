## A standing person with a name, a spot and a conversation, ported from `Npc` in
## `tools/aether_sim/npc.py`.
##
## Deliberate limits, carried over from the Python module:
##
## * **No movement, no schedule.** NPCs stand where they are placed. A day/night routine is
##   a later concern and inventing one here would be guessing.
## * **Range is the player's reach, not a generous bubble.** The same 20 px that melee uses,
##   because two different "close enough" numbers in one game is how players end up mashing
##   a button that does nothing.
##
## One class per file, so this is separate from `npc_roster.gd`.
class_name Npc
extends RefCounted

## How close the player must be to talk. Matches the melee reach (20 px) on purpose.
const INTERACT_RANGE_MILLI: int = 20 * 1000

var id: String
## Dialogue tree id, e.g. `npc_saro_act1`.
var dialogue_id: String
var pos: Vector2i
var display_name: String

var _valid: bool = true


func _init(
		p_id: String = "",
		p_dialogue_id: String = "",
		p_pos: Vector2i = Vector2i(0, 0),
		p_display_name: String = ""
) -> void:
	id = p_id
	dialogue_id = p_dialogue_id
	pos = p_pos
	display_name = p_display_name
	if p_id != "" or p_dialogue_id != "":
		_validate()


func _validate() -> void:
	if id == "":
		push_error("an NPC needs an id")
		_valid = false
	if dialogue_id == "":
		push_error("NPC '%s' needs a dialogue tree" % id)
		_valid = false
	if pos.x < 0 or pos.y < 0:
		push_error("NPC '%s' is at a negative position %s" % [id, str(pos)])
		_valid = false


func is_valid() -> bool:
	return _valid


## Squared distance, so callers never need a square root to compare.
func distance_to(point: Vector2i) -> int:
	var dx: int = point.x - pos.x
	var dy: int = point.y - pos.y
	return dx * dx + dy * dy


func in_range(point: Vector2i) -> bool:
	# distance_to() is *squared*, so the reach must be squared too. Comparing it against the
	# bare constant made the interact reach 20000^2 milli-pixels - 200 km - which is every
	# NPC on the island: a player could talk to Saro from the far shore. The parity test
	# caught it on the third probe point.
	return distance_to(point) <= INTERACT_RANGE_MILLI * INTERACT_RANGE_MILLI


## Stand an NPC on an anchor's tile, refusing anywhere unwalkable.
##
## An NPC inside a wall can never be talked to and never shows up as a bug - the player just
## presses interact at the wall and nothing happens. `is_solid_tile` is taken as a callable
## `Dictionary`-free form is not possible here: the roster passes the world in, and this
## helper asks it.
static func place_on_anchor(
		world: World, tile_x: int, tile_y: int, npc_id: String, dialogue_id: String,
		display_name: String = ""
) -> Npc:
	if tile_x < 0 or tile_x >= world.width or tile_y < 0 or tile_y >= world.height:
		push_error("NPC '%s' would stand outside the world at (%d, %d)" % [npc_id, tile_x, tile_y])
		var bad := Npc.new(npc_id, dialogue_id, Vector2i(0, 0), display_name)
		bad._valid = false
		return bad
	if world.is_solid_tile(tile_x, tile_y):
		push_error("NPC '%s' would stand inside a wall at (%d, %d)" % [npc_id, tile_x, tile_y])
		var bad2 := Npc.new(npc_id, dialogue_id, Vector2i(0, 0), display_name)
		bad2._valid = false
		return bad2
	var tile: int = World.TILE_MILLI
	return Npc.new(
		npc_id,
		dialogue_id,
		Vector2i(tile_x * tile + tile / 2, tile_y * tile + tile / 2),
		display_name
	)


func to_dict() -> Dictionary:
	return {
		"id": id,
		"dialogue_id": dialogue_id,
		"pos": {"x": pos.x, "y": pos.y},
		"display_name": display_name,
	}
