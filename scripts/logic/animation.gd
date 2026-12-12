## Animation state as data, so it can be tested without a renderer (C2).
##
## Ported from `tools/aether_sim/animation.py`. The presentation layer's only job here is
## to draw what the simulation says: which clip to play and which frame. Keeping the
## decision in the simulation means "did the walk animation start?" is a test, not a
## screenshot.
##
## Frame counting is **tick-based**, never frame-count based: the accumulator advances by
## `1.0 / TICK_RATE` per tick, so a replay at any render rate shows the same frame. That
## is why `update` refuses a non-positive `dt` instead of ignoring it - a zero-dt call
## would silently freeze the clock and look like a rendering bug.
class_name AnimState
extends RefCounted

## Sprite sheets are authored 4 directions x N frames, 16x24 px cells.
const DIRECTIONS: Array[String] = ["down", "left", "right", "up"]

## Frames per second for the walk clip. Idle clips hold one frame.
const WALK_FPS: float = 8.0
const IDLE_FPS: float = 1.0
const WALK_FRAME_COUNT: int = 4
const IDLE_FRAME_COUNT: int = 1

var clip: String = "idle_down"
var frame: int = 0
var _accumulator: float = 0.0

var _valid: bool = true


func _init(p_clip: String = "idle_down") -> void:
	clip = p_clip
	frame = 0
	_accumulator = 0.0
	if not is_known_clip(p_clip):
		push_error("unknown clip '%s'" % p_clip)
		_valid = false


func is_valid() -> bool:
	return _valid


## Every clip name the sheet provides, in direction-major order.
static func clips() -> Array[String]:
	var out: Array[String] = []
	for direction in DIRECTIONS:
		out.append("idle_" + direction)
	for direction in DIRECTIONS:
		out.append("walk_" + direction)
	return out


static func is_known_clip(name: String) -> bool:
	return clips().has(name)


## Pick a sprite row from the facing vector.
##
## Horizontal facing wins on diagonals: walking straight down-right should look like
## walking right, not flicker between rows.
static func direction_from_facing(facing: Vector2i) -> String:
	if facing.x == 0 and facing.y == 0:
		return "down"
	if facing.x != 0 and absi(facing.x) >= absi(facing.y):
		if facing.x > 0:
			return "right"
		return "left"
	if facing.y > 0:
		return "down"
	return "up"


## Switch clips. Restarting the same clip is a no-op, so an idle clip does not strobe.
func play(p_clip: String) -> void:
	if not is_known_clip(p_clip):
		push_error("unknown clip '%s'" % p_clip)
		_valid = false
		return
	if p_clip != clip:
		clip = p_clip
		frame = 0
		_accumulator = 0.0


## Advance the clock and choose idle/walk for the current direction.
func update(dt: float, moving: bool, facing: Vector2i) -> void:
	if dt <= 0.0:
		push_error("dt must be positive; animation never uses frame count")
		_valid = false
		return
	var prefix: String = "walk" if moving else "idle"
	play(prefix + "_" + direction_from_facing(facing))

	var fps: float = WALK_FPS if prefix == "walk" else IDLE_FPS
	var frame_count: int = WALK_FRAME_COUNT if prefix == "walk" else IDLE_FRAME_COUNT
	_accumulator += dt
	var frame_duration: float = 1.0 / fps
	while _accumulator >= frame_duration:
		_accumulator -= frame_duration
		frame = (frame + 1) % frame_count


func to_dict() -> Dictionary:
	return {"clip": clip, "frame": frame}
