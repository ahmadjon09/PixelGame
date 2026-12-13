## Loot tables, drops and pickups, ported from `tools/aether_sim/loot.py`.
##
## Rules:
##   * rolls are deterministic given the same seeded RNG - a run must be replayable. This
##     is why the RNG is `PortableRng` and not the engine's: PCG32 and Python's Mersenne
##     Twister give different numbers for the same seed (see `portable_rng.gd`).
##   * a table's weights must sum sensibly and every entry must name a real item
##   * drop chances are integers in percent, never floats, so they port exactly
##
## `LootEntry`, `LootTable` and `Pickup` are three classes in Python. GDScript allows one
## `class_name` per file and the parity translator cannot handle nested classes, so this
## file holds `LootTable` (the only one with behaviour) and the other two are plain
## dictionaries with the same field names. `LootEntry` has no methods at all in Python, so
## the dictionary is not a downgrade; `Pickup` is built by `make_pickup` below.
class_name LootTable
extends RefCounted

## Tile length in milli-units. The magnet radius is one tile.
const TILE_MILLI: int = 16000

## Island 1 tables. Numbers are placeholders, not balanced.
##
## Kept as data here rather than in JSON because the Python reference keeps them in code:
## both sides must agree on the exact tables for a replay to match, and a JSON file that
## one side loaded and the other did not would be a silent divergence.
const TABLE_IDS: Array[String] = ["slime", "wolf", "treant", "boss_forest_guardian"]

var id: String
## Entries as `{item_id, weight, min_count, max_count}` dictionaries.
var entries: Array
var drop_chance_percent: int
var rolls: int

var _valid: bool = true


func _init(
		p_id: String = "",
		p_entries: Array = [],
		p_drop_chance_percent: int = 100,
		p_rolls: int = 1
) -> void:
	id = p_id
	entries = p_entries
	drop_chance_percent = p_drop_chance_percent
	rolls = p_rolls
	_validate()


func _validate() -> void:
	if id == "":
		push_error("loot table needs an id")
		_valid = false
	if entries.is_empty():
		push_error("loot table '%s' is empty" % id)
		_valid = false
	if drop_chance_percent < 0 or drop_chance_percent > 100:
		push_error("loot table '%s' has an impossible chance" % id)
		_valid = false
	if rolls < 0:
		push_error("loot table '%s' has a negative roll count" % id)
		_valid = false
	var seen: Array[String] = []
	for entry in entries:
		var entry_id: String = str(entry["item_id"])
		if seen.has(entry_id):
			push_error("loot table '%s' lists '%s' twice" % [id, entry_id])
			_valid = false
		seen.append(entry_id)
		if int(entry["weight"]) <= 0:
			push_error("loot entry '%s' needs a positive weight" % entry_id)
			_valid = false
		if int(entry["min_count"]) < 1 or int(entry["max_count"]) < int(entry["min_count"]):
			push_error("loot entry '%s' has an invalid count range" % entry_id)
			_valid = false


func is_valid() -> bool:
	return _valid


## Refuse a table that names an item the database does not have.
func validate_items(items: ItemDatabase) -> bool:
	for entry in entries:
		var entry_id: String = str(entry["item_id"])
		if not items.has(entry_id):
			push_error("loot table '%s' references unknown item '%s'" % [id, entry_id])
			return false
	return true


## Roll the table. Returns an array of `{item_id, count}` dictionaries.
##
## The two-step draw (chance, then weighted pick, then count) is the same order as the
## Python version. Changing the order changes every drop in an existing replay, which is
## why it is spelled out rather than "improved".
func roll(rng: PortableRng) -> Array:
	var results: Array = []
	if rng.randrange(100) >= drop_chance_percent:
		return results
	var roll_index: int = 0
	while roll_index < rolls:
		var total: int = 0
		for entry in entries:
			total += int(entry["weight"])
		var pick: int = rng.randrange(total)
		var cursor: int = 0
		for entry in entries:
			cursor += int(entry["weight"])
			if pick < cursor:
				var count: int = rng.randint(int(entry["min_count"]), int(entry["max_count"]))
				results.append({"item_id": str(entry["item_id"]), "count": count})
				break
		roll_index += 1
	return results


## The four Island 1 tables, built on demand.
##
## A function rather than a class-level dictionary: a GDScript class-level dictionary is
## created once and shared, and a table is data that a test or a mod may want to change.
static func tables() -> Dictionary:
	var out: Dictionary = {}
	out["slime"] = LootTable.new("slime", [
		{"item_id": "wood_bundle", "weight": 70, "min_count": 1, "max_count": 2},
		{"item_id": "potion_small", "weight": 30, "min_count": 1, "max_count": 1},
	], 60, 1)
	out["wolf"] = LootTable.new("wolf", [
		{"item_id": "bread_travel", "weight": 60, "min_count": 1, "max_count": 1},
		{"item_id": "wood_bundle", "weight": 40, "min_count": 1, "max_count": 3},
	], 75, 1)
	out["treant"] = LootTable.new("treant", [
		{"item_id": "wood_bundle", "weight": 50, "min_count": 2, "max_count": 4},
		{"item_id": "potion_memory", "weight": 25, "min_count": 1, "max_count": 1},
		{"item_id": "blade_trainee", "weight": 5, "min_count": 1, "max_count": 1},
	], 100, 1)
	out["boss_forest_guardian"] = LootTable.new("boss_forest_guardian", [
		{"item_id": "potion_memory", "weight": 50, "min_count": 2, "max_count": 3},
		{"item_id": "blade_trainee", "weight": 50, "min_count": 1, "max_count": 1},
	], 100, 2)
	return out


## A dropped item lying in the world, with a magnet radius.
##
## A `Pickup` in Python. One tile is the magnet radius; it used to be `2 * MILLI` (two
## *pixels*), smaller than a tile, so a player had to stand exactly on a drop to collect
## it and loot fell one tile away in every real fight.
static func make_pickup(
		item_id: String, count: int, pos: Vector2i, magnet_radius: int = TILE_MILLI
) -> Dictionary:
	return {
		"item_id": item_id,
		"count": count,
		"pos": {"x": pos.x, "y": pos.y},
		"magnet_radius": magnet_radius,
	}


## True when the player is close enough for the pickup to fly to them.
static func should_attract(pickup: Dictionary, player_pos: Vector2i) -> bool:
	var dx: int = int(pickup["pos"]["x"]) - player_pos.x
	var dy: int = int(pickup["pos"]["y"]) - player_pos.y
	var reach: int = int(pickup["magnet_radius"])
	return dx * dx + dy * dy <= reach * reach


## Roll a table and turn the results into world pickups at the origin.
##
## Refuses an unknown table rather than returning nothing: a misspelled table id is a
## content bug, and "the boss dropped nothing" looks like gameplay, not like an error.
static func roll_for(table_id: String, rng: PortableRng, items: ItemDatabase) -> Array:
	var all_tables: Dictionary = tables()
	if not all_tables.has(table_id):
		push_error("unknown loot table '%s'" % table_id)
		return []
	var table: LootTable = all_tables[table_id]
	if not table.validate_items(items):
		return []
	var out: Array = []
	for drop in table.roll(rng):
		out.append(make_pickup(str(drop["item_id"]), int(drop["count"]), Vector2i(0, 0)))
	return out


## Tick offsets at which spawners respawn enemies.
##
## Kept separate from the table so a spawner can be tested without items.
static func spawn_pickup_steps(rng: PortableRng, count: int) -> Array:
	var out: Array = []
	if count < 0:
		push_error("spawn count must not be negative")
		return out
	var index: int = 0
	while index < count:
		out.append(rng.randint(600, 1799))
		index += 1
	return out
