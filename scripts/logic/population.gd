class_name Population
extends RefCounted
## Who lives where, ported from `tools/aether_sim/population.py`.
##
## `generate_verdant` builds terrain and names eight anchors, and nothing lived on it: the
## Act I walk from the beacon to the arena went through an empty world. This module answers
## "who lives where" from the data that already exists - each anchor gets a small,
## deterministic population drawn from `Enemy.profile_for`. Placement is seeded, so the same
## island always produces the same inhabitants; an island that reshuffles its monsters on
## every load is worse than an empty one, because the player cannot learn it.
##
## Rules, each for a reason:
##- **Never near a safe anchor.** The village clearing, Mira's workshop and the beacon are
##  places the player stands still and talks; a wolf there makes conversation impossible.
##- **Never on a solid tile.** A treant inside a rock cannot be fought or walked around.
##- **Body ids are stable and positive**, because `0` is the player and duplicate ids make
##  two enemies share hit bookkeeping (one of them becomes immortal).

const MILLI: int = 1000
const TILE_MILLI: int = 16 * MILLI

##: Anchors where the player is meant to be safe.
const SAFE_ANCHORS: Array[String] = ["village_clearing", "mira_workshop", "beacon_panel"]

##: Clear ground left around a safe anchor, in tiles.
const SAFE_MARGIN_TILES: int = 3

##: Which creatures belong to which kind of place. `""` is the open wilds.
const BESTIARY: Dictionary = {
	"": [["slime", 1], ["wolf", 1]],
	"ruins": [["treant", 2], ["slime", 1]],
	"river_dam": [["slime", 2]],
	"guardian_arena": [["treant", 1]],
	"hidden_chest": [["wolf", 2]],
	"verdant_gate": [["slime", 1]],
}

##: Guards posted inside the boss arena itself. Few, because the boss is the fight.
const ARENA_GUARD_COUNT: int = 2

##: Wanderers scattered in the open. Sprinkling, not a horde.
const WANDERERS: int = 6


static func _tile_centre(tile_x: int, tile_y: int) -> Vector2i:
	return Vector2i(tile_x * TILE_MILLI + TILE_MILLI / 2, tile_y * TILE_MILLI + TILE_MILLI / 2)


static func _too_close_to_safe_anchor(pos: Vector2i, anchors: Array) -> bool:
	for anchor in anchors:
		var anchor_id: String = String(anchor.get("id", ""))
		if not SAFE_ANCHORS.has(anchor_id):
			continue
		var radius: int = int(anchor.get("radius", 0))
		var limit: int = (radius + SAFE_MARGIN_TILES) * TILE_MILLI
		var dx: int = pos.x - int(anchor.get("tile_x", 0)) * TILE_MILLI
		var dy: int = pos.y - int(anchor.get("tile_y", 0)) * TILE_MILLI
		if dx * dx + dy * dy <= limit * limit:
			return true
	return false


## Place the island's creatures deterministically.
##
## Walks the anchors in their declared order, places each anchor's bestiary around it, then
## scatters a few wanderers in the open wilds. Everything is driven by one `PortableRng`, so
## the layout is reproducible tick-for-tick with the Python reference.
##
## Returns the enemies. `by_anchor` is filled in for the caller so a probe can say how many
## creatures each place got - a count of zero where the bestiary asked for two is the
## signature of a placement rule silently rejecting everything.
static func populate(world: World, anchors: Array, seed_value: int = 0) -> Array[Enemy]:
	return populate_with_report(world, anchors, seed_value)[0]


## `populate` plus the per-anchor counts. Returns `[enemies, by_anchor]`.
static func populate_with_report(world: World, anchors: Array, seed_value: int = 0) -> Array:
	var rng := PortableRng.new(seed_value)
	var result: Array[Enemy] = []
	var by_anchor: Dictionary = {}
	var next_body_id: int = 1  # 0 is the player throughout this codebase.

	for anchor in anchors:
		var anchor_id: String = String(anchor.get("id", ""))
		if SAFE_ANCHORS.has(anchor_id):
			by_anchor[anchor_id] = 0
			continue
		var wanted: Array = BESTIARY.get(anchor_id, [])
		var radius: int = int(anchor.get("radius", 0))
		# The arena guards are placed inside the ring, tighter than the open radius.
		var spread: int = min(radius, 3) if anchor_id == "guardian_arena" else radius + 2
		var placed: int = 0
		for entry in wanted:
			var profile_id: String = String(entry[0])
			var count: int = int(entry[1])
			for _i in range(count):
				var found: bool = false
				for _attempt in range(60):
					var offset_x: int = rng.randrange(2 * spread + 1) - spread
					var offset_y: int = rng.randrange(2 * spread + 1) - spread
					var pos: Vector2i = _tile_centre(
						int(anchor.get("tile_x", 0)) + offset_x,
						int(anchor.get("tile_y", 0)) + offset_y
					)
					if _place(world, anchors, result, profile_id, pos, next_body_id):
						next_body_id += 1
						placed += 1
						found = true
						break
				if not found:
					# An anchor that cannot hold its bestiary is a data problem the caller
					# must see. Returning a short list here is how an arena ends up with no
					# guard and a quest that cannot be finished.
					push_error("could not place a %s near %s: no walkable ground" % [profile_id, anchor_id])
		by_anchor[anchor_id] = placed

	var placed_wanderers: int = 0
	for _attempt in range(WANDERERS * 20):
		if placed_wanderers >= WANDERERS:
			break
		var pos: Vector2i = Vector2i(
			rng.randrange(world.width * TILE_MILLI),
			rng.randrange(world.height * TILE_MILLI)
		)
		var options: Array = BESTIARY[""]
		var profile_id: String = String(options[rng.choice_index(options.size())][0])
		if _place(world, anchors, result, profile_id, pos, next_body_id):
			next_body_id += 1
			placed_wanderers += 1
	by_anchor[""] = placed_wanderers

	return [result, by_anchor]


static func _place(
	world: World,
	anchors: Array,
	collector: Array[Enemy],
	profile_id: String,
	pos: Vector2i,
	body_id: int
) -> bool:
	var tile: Vector2i = Vector2i(pos.x / TILE_MILLI, pos.y / TILE_MILLI)
	if tile.x < 0 or tile.y < 0 or tile.x >= world.width or tile.y >= world.height:
		return false
	if world.is_solid_tile(tile.x, tile.y):
		return false
	if _too_close_to_safe_anchor(pos, anchors):
		return false
	collector.append(Enemy.spawn(profile_id, pos, body_id))
	return true
