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
## `separate` is ported here and takes a plain list of neighbour positions: it does not
## touch the world, which is why it is portable before `world` is. `has_line_of_sight`
## needs a world and is therefore **not** ported yet.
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
