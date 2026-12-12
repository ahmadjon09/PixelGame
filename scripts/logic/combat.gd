## Combat rules, ported from `tools/aether_sim/combat.py`.
##
## A melee swing is a **timeline**, not an event: windup, then the ticks it can hit on,
## then recovery. `resolve_melee` applies the damage; this class only answers "is the
## target inside the arc, at reach, on an active tick".
##
## Godot has never run this file (B-01: the binary cannot be downloaded in this
## environment). `tests/test_combat_parity.py` translates its text and runs that, which
## proves the arithmetic but not that the engine loads it.
##
## Two rules are carried over from Python on purpose:
##
## * **One hit per swing per body.** `already_hit` is keyed by body id, because a 4-tick
##   active window would otherwise deal four times the damage.
## * **Every angle test is integer.** The arc is compared through a millionths-scale
##   cosine table rather than trigonometry, so a replay on the engine lands the same hits
##   as the harness. `_cos_thousandths` intentionally clamps above 90 degrees.
##
## The port needs *no* `assert`-only guards: every refusal is an explicit branch, because
## GDScript strips `assert()` from release exports (see P1-03).
class_name MeleeAttack
extends RefCounted

enum Phase { WINDUP, ACTIVE, RECOVERY }

## `Phase` as names, for the one caller that needs to compare against Python's string
## enum values rather than an ordinal.
const PHASE_NAMES: Dictionary = {0: "windup", 1: "active", 2: "recovery"}

## Position scale: 1 unit = 1 pixel, 1 tile = 16 units. Declared first because the
## melee range below is written in terms of it, and GDScript resolves constants in the
## order they appear.
const THOUSANDTHS: int = 1000

#: Tick timings for the Warden's basic melee.
const MELEE_WINDUP_TICKS: int = 3
const MELEE_ACTIVE_TICKS: int = 4
const MELEE_RECOVERY_TICKS: int = 6
const MELEE_RANGE_MILLI: int = 20 * THOUSANDTHS
const MELEE_ARC_DEGREES: int = 100
const MELEE_DAMAGE: int = 8


## cos(degrees) at 0.001 resolution, 5-degree steps. See `cos_thousandths`.
const COS_TABLE: Dictionary = {
	0: 1000, 5: 996, 10: 985, 15: 966, 20: 940, 25: 906, 30: 866,
	35: 819, 40: 766, 45: 707, 50: 643, 55: 574, 60: 500, 65: 423,
	70: 342, 75: 259, 80: 174, 85: 87, 90: 0,
}



var facing: Vector2i
var phase: Phase = Phase.WINDUP
var ticks_in_phase: int = 0
var damage: int = MELEE_DAMAGE
var range_milli: int = MELEE_RANGE_MILLI
var arc_degrees: int = MELEE_ARC_DEGREES
## Bodies already struck by **this** swing. Assigned in `_init`, never as a class-level
## initialiser: a `var already_hit: Array[int] = []` in GDScript is evaluated once for the
## class, so every swing in the game would share one array and a body hit by any previous
## swing could never be hit again. Python's `field(default_factory=list)` does the right
## thing; the port has to do it by hand. Found by the P1-09 sim parity run - the same bug
## class as `World.solids` (P1-06).
var already_hit: Array[int]
var _valid: bool = true


func _init(p_facing: Vector2i) -> void:
	facing = p_facing
	if facing.x == 0 and facing.y == 0:
		# A swing with no direction would have to hit everything or nothing; refuse it.
		push_error("a melee attack needs a facing direction")
		_valid = false
	damage = MELEE_DAMAGE
	already_hit = []


func is_valid() -> bool:
	return _valid


func is_active() -> bool:
	return phase == Phase.ACTIVE


func is_finished() -> bool:
	return phase == Phase.RECOVERY and ticks_in_phase >= MELEE_RECOVERY_TICKS


## Advance one tick through windup -> active -> recovery.
func tick() -> void:
	ticks_in_phase += 1
	if phase == Phase.WINDUP and ticks_in_phase >= MELEE_WINDUP_TICKS:
		phase = Phase.ACTIVE
		ticks_in_phase = 0
	elif phase == Phase.ACTIVE and ticks_in_phase >= MELEE_ACTIVE_TICKS:
		phase = Phase.RECOVERY
		ticks_in_phase = 0


## True when the target lies inside the arc and at reach on this tick.
func can_hit(attacker: Vector2i, target: Vector2i, target_radius: int) -> bool:
	if not is_active():
		return false
	var dx: int = target.x - attacker.x
	var dy: int = target.y - attacker.y
	var distance_sq: int = dx * dx + dy * dy
	var reach: int = range_milli + target_radius
	if distance_sq > reach * reach:
		return false
	if distance_sq == 0:
		return true
	# cos(angle) >= cos(half_arc), in integer form.
	var dot: int = dx * facing.x + dy * facing.y
	if dot <= 0:
		return false
	var cos_num: int = cos_thousandths(arc_degrees / 2)
	var cos_den: int = THOUSANDTHS
	var offset_len: int = isqrt_i(distance_sq)
	var facing_len: int = isqrt_i(facing.x * facing.x + facing.y * facing.y)
	return dot * cos_den >= cos_num * offset_len * facing_len


## One hit per body per swing: returns true the first time a body is recorded.
func register_hit(body_id: int) -> bool:
	if already_hit.has(body_id):
		return false
	already_hit.append(body_id)
	return true


func already_hit_count() -> int:
	return already_hit.size()


## Integer square root (Newton's method), no float rounding error.
static func isqrt_i(value: int) -> int:
	if value <= 0:
		return 0
	var current: int = value
	var next: int = (current + 1) / 2
	while next < current:
		current = next
		next = (current + value / current) / 2
	return current


## cos at 0.001 resolution from a fixed table, clamped above 90 degrees.
##
## The table is what makes the arc test identical in the harness and on the engine.
## Reading it as a range of values rather than calling trigonometry is the point.
static func cos_thousandths(degrees: int) -> int:
	if degrees < 0 or degrees > 180:
		push_error("arc half-angle must be between 0 and 180 degrees")
		return 0
	var half: int = degrees
	if half > 90:
		half = 90
	var nearest: int = 0
	for key in COS_TABLE:
		if abs(key - half) < abs(nearest - half):
			nearest = key
	return COS_TABLE[nearest]


## Spells and dashes share one affordability rule; false means "do not cast".
static func spell_cost_check(stamina_or_mana: int, cost: int) -> bool:
	if cost < 0:
		push_error("cost must not be negative")
		return false
	return stamina_or_mana >= cost


## Apply an active melee swing to every eligible target once.
##
## Ported from `resolve_melee` in `tools/aether_sim/combat.py`. Returns the targets that
## actually lost health this tick; a target already hit by this swing, a corpse, and a
## target outside the arc all stay out of the list.
##
## The `lost == 0` case is deliberate and is *not* an error: an enemy that is still inside
## its own i-frame window takes the swing and shrugs it off. Only a hit that drew blood is
## recorded in `already_hit`, so a swing that lands on an i-framed body can still land
## again on a later active tick - which is what makes i-frames a real defensive window
## rather than a free miss.
func resolve_melee(attacker_pos: Vector2i, targets: Array) -> Array[Combatant]:
	var hits: Array[Combatant] = []
	if not is_active():
		return hits
	for target in targets:
		if already_hit.has(target.body_id):
			continue
		if not target.vitals.alive:
			continue
		if not can_hit(attacker_pos, target.pos, target.radius):
			continue
		var lost: int = target.vitals.take_damage(damage)
		if lost != 0:
			already_hit.append(target.body_id)
			hits.append(target)
	return hits
