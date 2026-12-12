## World geometry, ported from `tools/aether_sim/world.py`.
##
## A grid of solid and walkable tiles, nothing more. Collision is deliberately
## axis-aligned and tile-based because that is what `CharacterBody2D` + tile collisions
## do on the engine; keeping the harness to the same model is what makes the two agree.
##
## Ported before `enemy` and `sim` because both need it: `has_line_of_sight` walks tiles,
## and every enemy asks `is_solid_at` before it moves.
##
## Godot has never run this file (B-01). `tests/test_world_parity.py` translates its text
## and runs that; the arithmetic is checked, the engine load is not.
class_name World
extends RefCounted

## Tile edge length in milli-units: 16 source pixels at 1 px = 1 world unit.
const THOUSANDTHS: int = 1000
const TILE_MILLI: int = 16 * THOUSANDTHS


## Terrain kinds that block movement.
## Water is walkable at this layer: swimming is a movement rule, not a collision one.
const SOLID_CHARS: String = "#TR"
const WALKABLE_CHARS: String = ".,*~"

var width: int
var height: int
## Solid tiles, keyed by a `Vector2i`. **Assigned in `_init`, never as an initialiser**:
## a class-level `var solids: Dictionary = {}` in GDScript is created once for the class,
## so every World would share one grid and the second map in a level would inherit the
## first one's walls. Python's dataclass default factory does this correctly; the port
## has to do it by hand.
var solids: Dictionary
var name: String = "test_world"


func _init(p_width: int, p_height: int, p_name: String = "test_world") -> void:
	width = p_width
	height = p_height
	name = p_name
	solids = {}
	if width <= 0 or height <= 0:
		push_error("world must have positive dimensions")
		width = maxi(1, width)
		height = maxi(1, height)


## Record a solid tile. Out-of-bounds tiles are refused, not clamped: a wall outside the
## map is a generation bug that would otherwise become an invisible extra wall.
func add_solid(tx: int, ty: int) -> bool:
	if not (0 <= tx and tx < width and 0 <= ty and ty < height):
		push_error("solid tile out of bounds: %d,%d" % [tx, ty])
		return false
	solids[Vector2i(tx, ty)] = true
	return true


func is_solid_tile(tx: int, ty: int) -> bool:
	return solids.has(Vector2i(tx, ty))


## True when the AABB of `pos` +- `radius_milli` overlaps a solid tile.
func is_solid_at(pos: Vector2i, radius_milli: int) -> bool:
	var min_cell: Vector2i = tile_at(Vector2i(pos.x - radius_milli, pos.y - radius_milli))
	var max_cell: Vector2i = tile_at(Vector2i(pos.x + radius_milli, pos.y + radius_milli))
	var tx: int = min_cell.x
	while tx <= max_cell.x:
		var ty: int = min_cell.y
		while ty <= max_cell.y:
			if is_solid_tile(tx, ty):
				return true
			ty += 1
		tx += 1
	return false


## Tile coordinate containing `pos`. Floors, so negative positions stay in the right cell.
func tile_at(pos: Vector2i) -> Vector2i:
	return Vector2i(floori(pos.x / TILE_MILLI), floori(pos.y / TILE_MILLI))


func bounds_milli() -> Vector2i:
	return Vector2i(width * TILE_MILLI, height * TILE_MILLI)


## Build a world from ASCII art. Returns an empty world if the rows are unusable.
##
## Solid: `#` rock, `T` tree, `R` ruin wall. Walkable: `.` grass, `,` path, `*` flower,
## `~` water.
static func from_ascii(rows: Array[String], p_name: String = "ascii_world") -> World:
	if rows.is_empty():
		push_error("ascii world needs at least one row")
		return World.new(1, 1, p_name)
	var w: int = rows[0].length()
	var result: World = World.new(w, rows.size(), p_name)
	var ty: int = 0
	for row in rows:
		if row.length() != w:
			push_error("ragged ascii world at row %d" % ty)
			return World.new(1, 1, p_name)
		var tx: int = 0
		while tx < w:
			var ch: String = row.substr(tx, 1)
			if SOLID_CHARS.contains(ch):
				result.add_solid(tx, ty)
			elif not WALKABLE_CHARS.contains(ch):
				push_error("unknown tile char %s at %d,%d" % [ch, tx, ty])
				return World.new(1, 1, p_name)
			tx += 1
		ty += 1
	return result
