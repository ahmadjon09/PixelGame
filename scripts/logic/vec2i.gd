## Integer world coordinates, ported from `tools/aether_sim/vec.py`.
##
## Why this exists: the Python simulation is the fallback engine (`docs/FALLBACK_ENGINE.md`).
## The shipping build is GDScript, and until the rules exist in GDScript the game cannot
## actually run on Godot (B-01). This is the first module ported because everything else
## is built on it: positions, ranges, speeds and collision all compare `Vec2i` values.
##
## Rules that must not be relaxed in the port:
##
## * **Integer only.** Float positions diverge between two runs of the same replay;
##   `THOUSANDTHS` (1 world unit = 1000 milli) is the smallest unit in the whole game.
## * **Scale before `isqrt`.** `normalized_milli` multiplies by `THOUSANDTHS` *before*
##   the integer square root. Doing it after loses precision on tiny vectors such as
##   (1, 1), where `isqrt(2) == 1` would make a diagonal move sqrt(2) times cheaper than
##   an axis move. That bug shipped once (BUG-003) and is pinned by a test.
## * **Round half away from zero.** Integer division in both languages truncates; a
##   normalised vector built with truncation drifts one unit per call.
##
## `tests/test_vec_parity.py` runs both implementations over the same inputs and
## compares every field, so a drift in either language is a test failure.
class_name Vec2i
extends RefCounted

## 1 world unit = 1000 milli. A tile is 16 units (`world.TILE_MILLI`).
const THOUSANDTHS: int = 1000

var x: int = 0
var y: int = 0


func _init(px: int = 0, py: int = 0) -> void:
	x = px
	y = py


## New vector with both components converted from plain ints.
static func of(px: int, py: int) -> Vec2i:
	return Vec2i.new(px, py)


func _to_string() -> String:
	return "Vec2i(%d, %d)" % [x, y]


func add(other: Vec2i) -> Vec2i:
	return Vec2i.new(x + other.x, y + other.y)


func sub(other: Vec2i) -> Vec2i:
	return Vec2i.new(x - other.x, y - other.y)


func is_zero() -> bool:
	return x == 0 and y == 0


func length_sq() -> int:
	return x * x + y * y


## Each component clamped to -1, 0 or 1.
func axis_sign() -> Vec2i:
	return Vec2i.new(signi(x), signi(y))


## Unit-length vector scaled by THOUSANDTHS, rounded half away from zero.
##
## Pure integer maths; the vector is scaled before the sqrt so small inputs keep
## their precision (see the class docstring / BUG-003).
func normalized_milli() -> Vec2i:
	if is_zero():
		return Vec2i.new(0, 0)
	var sx: int = x * THOUSANDTHS
	var sy: int = y * THOUSANDTHS
	var length: int = isqrt_i(sx * sx + sy * sy)
	if length == 0:
		return Vec2i.new(0, 0)
	return Vec2i.new(
		div_round(sx * THOUSANDTHS, length),
		div_round(sy * THOUSANDTHS, length)
	)


func to_dict() -> Dictionary:
	return {"x": x, "y": y}


## Integer square root without float rounding error (Newton's method).
##
## Mirrors the Python `_isqrt` exactly, including the `value <= 0` shortcut: `sqrt()`
## in GDScript returns a float, and a float square root of a large int loses the exact
## result the simulation depends on.
static func isqrt_i(value: int) -> int:
	if value <= 0:
		return 0
	var current: int = value
	var next: int = idiv(current + 1, 2)
	while next < current:
		current = next
		next = idiv(current + idiv(value, current), 2)
	return current


## Integer division that is explicit about truncating toward zero.
##
## GDScript's `/` between two ints returns an int, but a port that leans on a language
## detail nobody on the team remembers is one refactor away from silently returning a
## float. The floor is spelled out here instead. `denominator` must be positive:
## `isqrt` and `div_round` only ever divide by positive numbers.
static func idiv(numerator: int, denominator: int) -> int:
	if denominator <= 0:
		push_error("idiv needs a positive denominator, got %d" % denominator)
		return 0
	if numerator >= 0:
		return numerator / denominator
	# Truncate toward zero, matching Python's int() on a positive-canonical value.
	return -(-numerator / denominator)


## Integer division rounding half away from zero; `denominator` must be positive.
static func div_round(numerator: int, denominator: int) -> int:
	if denominator <= 0:
		push_error("div_round needs a positive denominator, got %d" % denominator)
		return 0
	if numerator >= 0:
		return idiv(numerator + idiv(denominator, 2), denominator)
	return -idiv(-numerator + idiv(denominator, 2), denominator)
