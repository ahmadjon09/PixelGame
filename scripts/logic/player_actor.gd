## Player actor state and movement rules, ported from `tools/aether_sim/player.py`.
##
## All numbers are integer milli-units and integer ticks. Speed is therefore expressed as
## **milli-units per tick**, not per second: 60 ticks per second at 1 world unit per second
## is 1000/60 milli per tick, rounded once here so the arithmetic stays exact and
## reproducible in GDScript (which uses ints).
##
## The class is `PlayerActor`, not `Player`, because Phase 1's presentation layer already
## owns that word: a `Player` node will exist with the camera and the sprite. The rule
## this file carries is the *body* - a position, a facing and a speed - and naming it
## after what it is keeps the two from being confused for one another.
##
## Three rules are carried over from Python on purpose and must not be "cleaned up":
##
## * **A dash keeps its direction.** Letting the player steer mid-dash would make it a
##   second, faster walk. `desired_delta` therefore ignores `intent` while dashing.
## * **Only a directional intent may turn the player.** An empty intent during a dash has
##   `axis_sign() == (0, 0)`, which used to wipe the dash direction on its second tick and
##   stop the burst dead after one step. This bug shipped once and is pinned by a test.
## * **`_scale` rounds half away from zero.** A plain `//` biases negative movement, so a
##   left/up walk would be fractionally slower than a right/down one.
class_name PlayerActor
extends RefCounted

## Simulation tick rate. Fixed; never derived from real frame time (C0).
const TICK_RATE: int = 60
const MILLI: int = 1000

## Base walk speed: **100 px/s**, which is 6.25 tiles/s on a 16x16 grid.
##
## History and why this is not 200: the constant used to be `2 * MILLI` (2 px/s) because
## the comment read "2 world units per second" while one world unit here is a *pixel*, not
## a tile. At 2 px/s a single 16 px tile took 8 seconds and the 1600 px island took 13
## minutes - not a walkable world. See `docs/verification/P1-02.md`; the feel still needs
## a playtest (B-02).
const BASE_SPEED_MILLI_PER_SEC: int = 100 * MILLI

## Sprint multiplier, matching the GDScript plan's sprint tuning hook.
const SPRINT_SPEED_MILLI_PER_SEC: int = 150 * MILLI

## Dash tuning (Phase 4 docs: "dash/dodge-roll: i-frames, stamina cost, cooldown").
## A dash covers a fixed distance in fixed ticks, so it is identical in every replay.
## A dash covers ~2.5 tiles: 8 ticks at 3x walk speed (300 px/s = 18.75 tiles/s).
const DASH_TICKS: int = 8
const DASH_SPEED_MILLI_PER_SEC: int = 300 * MILLI
## Ticks of invulnerability granted by a dash. Shorter than the dash itself, so a dash is
## a dodge window and not an escape button.
const DASH_I_FRAMES_TICKS: int = 10
## Ticks before another dash may start.
const DASH_COOLDOWN_TICKS: int = 36

## Position is the bottom-centre of the body, like top-down RPGs.
var pos: Vector2i = Vector2i(40 * MILLI, 40 * MILLI)
var facing: Vector2i = Vector2i(0, 1)
## Half-extent of the collision box in milli-units (a little smaller than the sprite).
var radius: int = 5 * MILLI
var speed_milli_per_sec: int = BASE_SPEED_MILLI_PER_SEC
var moving: bool = false
## Ticks of dash movement still owed, and ticks until another dash is allowed.
var dash_ticks_left: int = 0
var dash_cooldown: int = 0
## True on ticks the player actually spent stamina to move faster.
var sprinting: bool = false

var _valid: bool = true


func _init(p_x: int = 40 * MILLI, p_y: int = 40 * MILLI) -> void:
	pos = Vector2i(p_x, p_y)
	facing = Vector2i(0, 1)
	radius = 5 * MILLI
	speed_milli_per_sec = BASE_SPEED_MILLI_PER_SEC
	moving = false
	dash_ticks_left = 0
	dash_cooldown = 0
	sprinting = false


## Convert milli-units/second to integer milli-units/tick (rounded).
static func speed_per_tick(speed_milli_per_sec: int) -> int:
	return (speed_milli_per_sec + TICK_RATE / 2) / TICK_RATE


func is_dashing() -> bool:
	return dash_ticks_left > 0


func can_dash() -> bool:
	return dash_ticks_left == 0 and dash_cooldown == 0


## Start a dash. Returns false when one is already running or on cooldown.
func begin_dash(intent: Intent) -> bool:
	if not can_dash():
		return false
	# A dash with no movement input still dashes: it goes where the player looks.
	var direction: Vector2i = Vector2i(intent.move_x, intent.move_y)
	if direction.x == 0 and direction.y == 0:
		direction = facing
	# axis_sign() returns a new vector; assigning is what actually turns the player.
	facing = _axis_sign(direction)
	dash_ticks_left = DASH_TICKS
	dash_cooldown = DASH_COOLDOWN_TICKS
	return true


## Count the dash and its cooldown down by one tick.
func tick_dash() -> void:
	if dash_ticks_left > 0:
		dash_ticks_left -= 1
	if dash_cooldown > 0:
		dash_cooldown -= 1


func is_sprinting() -> bool:
	return sprinting


## Velocity for this tick implied by `intent`.
##
## Diagonal movement is normalised so it is not faster than axis movement. Sprinting is a
## movement mode, not an action: the caller decides whether the player can afford it, so
## this stays a pure calculation.
func desired_delta(intent: Intent, p_sprinting: bool = false) -> Vector2i:
	if is_dashing():
		# A dash keeps its direction for its whole duration.
		var dash_step: int = speed_per_tick(DASH_SPEED_MILLI_PER_SEC)
		# `facing` is -1/0/1, not milli-scaled, so multiply directly instead of going
		# through `_scale()` (which expects a milli-unit direction and gave zero for
		# every axis-aligned dash).
		return Vector2i(facing.x * dash_step, facing.y * dash_step)

	var raw: Vector2i = Vector2i(intent.move_x, intent.move_y)
	if raw.x == 0 and raw.y == 0:
		return Vector2i(0, 0)
	var unit: Vector2i = _normalised_milli(raw)
	var speed: int = SPRINT_SPEED_MILLI_PER_SEC if p_sprinting else speed_milli_per_sec
	var step: int = speed_per_tick(speed)
	return Vector2i(_scale(unit.x, step), _scale(unit.y, step))


## Commit the movement that the world resolved as legal.
func apply(intent: Intent, delta: Vector2i) -> void:
	pos = Vector2i(pos.x + delta.x, pos.y + delta.y)
	# Only a *directional intent* may turn the player. See the class docstring.
	var intended: Vector2i = Vector2i(intent.move_x, intent.move_y)
	if intended.x != 0 or intended.y != 0:
		facing = _axis_sign(intended)
	moving = not (delta.x == 0 and delta.y == 0)


func to_dict() -> Dictionary:
	return {
		"pos": {"x": pos.x, "y": pos.y},
		"facing": {"x": facing.x, "y": facing.y},
		"moving": moving,
		"dashing": is_dashing(),
		"dash_cooldown": dash_cooldown,
	}


## Each component clamped to -1, 0 or 1. `Vector2i.sign()` is exactly this.
static func _axis_sign(value: Vector2i) -> Vector2i:
	return Vector2i(signi(value.x), signi(value.y))


## Unit-length vector scaled by MILLI, rounded half away from zero.
##
## Pure integer maths: no floating point anywhere in the simulation. The vector is scaled
## to MILLI *before* the integer square root so that tiny inputs such as (1, 1) keep their
## precision: `isqrt` of an unscaled (1, 1) is 1, which would make a diagonal step sqrt(2)
## times faster than an axis step (regression: BUG-003).
static func _normalised_milli(value: Vector2i) -> Vector2i:
	if value.x == 0 and value.y == 0:
		return Vector2i(0, 0)
	var sx: int = value.x * MILLI
	var sy: int = value.y * MILLI
	var length: int = Vec2i.isqrt_i(sx * sx + sy * sy)
	if length == 0:
		return Vector2i(0, 0)
	return Vector2i(
		Vec2i.div_round(sx * MILLI, length),
		Vec2i.div_round(sy * MILLI, length)
	)


## Multiply a unit vector component by a step length, back to milli-units.
##
## Rounds half away from zero so that positive and negative directions move by the same
## distance (a plain `//` would bias negative movement).
static func _scale(unit_milli: int, step_milli: int) -> int:
	if unit_milli == 0:
		return 0
	var product: int = unit_milli * step_milli
	if product >= 0:
		return (product + MILLI / 2) / MILLI
	return -((-product + MILLI / 2) / MILLI)
