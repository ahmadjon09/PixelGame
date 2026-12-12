## Line of sight and separation steering, ported from `tools/aether_sim/sight.py`.
##
## Two rules the docs ask for that radius-only aggro cannot express:
##
## * **Line of sight** — a wall between enemy and player breaks aggro, otherwise enemies
##   chase through stone and the world stops feeling physical.
## * **Separation** — three wolves must not stack into one sprite with three health bars.
##
## Both are integer grid walks on purpose, so that the version the harness runs and the
## version the engine runs cannot disagree on a rounding edge (see P7-02/BUG-003).
##
## Both halves are ported. `separate` takes plain neighbour positions and does not touch
## the world; `has_line_of_sight` walks a `World` grid with Bresenham and stops at the
## first solid tile it crosses.
##
## Godot has never run this file (B-01). `tests/test_sight_parity.py` translates the text
## and runs that; it proves the arithmetic, not that the engine loads the class.
class_name Sight
extends RefCounted

const THOUSANDTHS: int = 1000

## Default nudge distance for two bodies that overlap exactly.
const DEFAULT_PUSH_MILLI: int = 250


## Push a body away from overlapping neighbours.
##
## Returns `{ "offset": Vector2i, "crowded": bool }` — a dictionary because GDScript
## cannot return a small value record without allocating a class for it, and this is
## called once per enemy per tick.
##
## Only *overlapping* bodies push: enemies at a comfortable distance never feel the force,
## so patrol paths stay stable. Exactly stacked bodies get one deterministic nudge rather
## than a random one, because a random direction would make replays diverge.
static func separate(
		pos: Vector2i,
		neighbours: Array[Vector2i],
		radius_milli: int,
		push_milli: int = 250
) -> Dictionary:
	if radius_milli <= 0:
		push_error("radius must be positive")
		return {"offset": Vector2i(0, 0), "crowded": false, "refused": true}
	if push_milli < 0:
		push_error("push must not be negative")
		return {"offset": Vector2i(0, 0), "crowded": false, "refused": true}

	var total_x: int = 0
	var total_y: int = 0
	var crowded: bool = false
	var min_distance: int = radius_milli * 2

	for other in neighbours:
		var dx: int = pos.x - other.x
		var dy: int = pos.y - other.y
		var distance_sq: int = dx * dx + dy * dy
		if distance_sq == 0:
			total_x += push_milli
			crowded = true
			continue
		if distance_sq >= min_distance * min_distance:
			continue
		crowded = true
		# Integer normalisation: scale by push / distance, truncating like Python's `//`.
		var length: int = isqrt_i(distance_sq)
		total_x += idiv(dx * push_milli, length)
		total_y += idiv(dy * push_milli, length)

	# Clamp the total so a crowd cannot launch a body across the map.
	var max_push: int = push_milli * 2
	total_x = clampi(total_x, -max_push, max_push)
	total_y = clampi(total_y, -max_push, max_push)
	return {"offset": Vector2i(total_x, total_y), "crowded": crowded, "refused": false}


## Bresenham walk between two points; false if any solid tile is crossed.
##
## The walk samples tile centres, which is enough for 16x16 tiles and avoids fractional
## stepping entirely. The start tile is exempt: an enemy standing *in* a wall must still
## be able to see out of it, otherwise a body that spawns slightly inside geometry is
## blind forever and the bug looks like an AI problem.
##
## The loop is bounded. A pure Bresenham walk is `while true:` and relies on the step
## direction being right; if `sx`/`sy` ever disagree with `x1`/`y1` the walk never
## arrives and the enemy hangs the frame instead of misbehaving visibly. The bound is
## `dx + dy + 2` steps, which is the most a correct walk can take, plus one. Measured
## with a deliberately flipped `sx`: without the bound the mutant loops forever; with
## it, the mutant returns a wrong-but-finite answer and the parity test fails.
static func has_line_of_sight(world: World, start: Vector2i, end: Vector2i) -> bool:
	var from_cell: Vector2i = world.tile_at(start)
	var to_cell: Vector2i = world.tile_at(end)
	var x0: int = from_cell.x
	var y0: int = from_cell.y
	var x1: int = to_cell.x
	var y1: int = to_cell.y
	var dx: int = absi(x1 - x0)
	var dy: int = absi(y1 - y0)
	var sx: int = 1 if x0 < x1 else -1
	var sy: int = 1 if y0 < y1 else -1
	var err: int = dx - dy
	var steps_left: int = dx + dy + 2

	var x: int = x0
	var y: int = y0
	while steps_left > 0:
		steps_left -= 1
		if (x != x0 or y != y0) and world.is_solid_tile(x, y):
			return false
		if x == x1 and y == y1:
			return true
		var e2: int = 2 * err
		if e2 > -dy:
			err -= dy
			x += sx
		if e2 < dx:
			err += dx
			y += sy
	push_error("line of sight walk did not terminate")
	return false


## Integer square root (Newton's method).
static func isqrt_i(value: int) -> int:
	if value <= 0:
		return 0
	var current: int = value
	var next: int = (current + 1) / 2
	while next < current:
		current = next
		next = (current + value / current) / 2
	return current


## Floor division for a positive denominator.
##
## Python's `//` floors; GDScript's `/` between two ints truncates toward zero. For a
## negative numerator those differ by one, and the separation push is signed, so the
## difference would show up as a body drifting the wrong way near an axis.
static func idiv(numerator: int, denominator: int) -> int:
	if denominator <= 0:
		push_error("idiv needs a positive denominator")
		return 0
	if numerator >= 0:
		return numerator / denominator
	return -((-numerator + denominator - 1) / denominator)
