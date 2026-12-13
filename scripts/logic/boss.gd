## The Forest Guardian: a multi-phase boss with telegraphed patterns.
##
## Ported from `tools/aether_sim/boss.py` (Phase 7 there). The design rules are the ones
## the docs demand, not ones invented here:
##
##   * three visible attack patterns, each with a warning the player can read
##   * a phase change at 50% health that changes the *pattern set*, not just the numbers
##   * the arena locks during the fight; losing means retry
##   * the defeat flag is written only on a genuine kill
##   * the Guardian is a protector, not a villain - so it stops at the phase change to
##     show intent rather than only speeding up like a generic boss
##
## Why this is its own class rather than a field on `Enemy`: the Guardian has phases, a
## pattern cycle and arena ownership. An enemy has a profile and a patrol. Sharing one
## type would mean `if is_boss:` at every branch.
class_name BossFight
extends RefCounted

const MILLI: int = 1000

## Arena size. Ten tiles: big enough to dodge in, small enough that the player cannot
## simply walk away from the fight the quest declares.
const DEFAULT_ARENA_RADIUS: int = 10 * 16 * MILLI

## Health percentage at which the Guardian changes phase.
const PHASE_CHANGE_AT: int = 50

## Phase names, as data rather than an enum. GDScript enums are ints and the parity
## translator cannot follow them across a `.gd` boundary; strings compare the same way in
## both languages and print readably in a verification log.
const PHASE_AWAKENING: String = "awakening"
const PHASE_ROOTS: String = "roots"
const PHASE_STORM: String = "storm"
const PHASE_DEFEATED: String = "defeated"

## The three readable attacks. Each maps to a different safe response:
##   slam        - area around the Guardian: step away
##   thorn_line  - a line along the facing axis: step aside
##   bank_claim  - three lanes, one gap: find the gap
const SLAM: String = "slam"
const THORN_LINE: String = "thorn_line"
const BANK_CLAIM: String = "bank_claim"

var body: Combatant
var arena_center: Vector2i
var arena_radius: int = DEFAULT_ARENA_RADIUS
var phase: String = PHASE_AWAKENING
var pattern_index: int = 0
var phase_ticks: int = 0
## The pending warning, or null. `combat.Telegraph`, ported here as a small inner type
## would need its own file; the two fields say the same thing without one.
var telegraph_ticks: int = 0
var telegraph_damage: int = 0
var telegraphing: bool = false
var active_pattern: String = ""
var arena_locked: bool = false
##: Set once, only on a genuine kill.
var defeated: bool = false
var events: Array = []

var _valid: bool = true


func _init(
		p_body: Combatant = null,
		p_arena_center: Vector2i = Vector2i(0, 0),
		p_arena_radius: int = DEFAULT_ARENA_RADIUS
) -> void:
	body = p_body
	arena_center = p_arena_center
	arena_radius = p_arena_radius
	if arena_radius <= 0:
		push_error("arena radius must be positive, got %d" % arena_radius)
		_valid = false
	if body == null:
		push_error("boss needs a body")
		_valid = false
	elif body.vitals == null or body.vitals.max_health <= 0:
		push_error("boss needs health")
		_valid = false


func is_valid() -> bool:
	return _valid


# -- lifecycle ---------------------------------------------------------------


## Lock the arena and start the fight. Idempotent.
func begin() -> void:
	if phase == PHASE_DEFEATED:
		push_error("cannot begin a defeated fight")
		return
	if arena_locked:
		return
	arena_locked = true
	phase = PHASE_ROOTS
	events = ["boss_arena_locked", "boss_fight_started"]


## Advance one tick of the fight and return the events to display.
func tick(player_pos: Vector2i) -> Array:
	events = []
	if phase == PHASE_DEFEATED:
		return events
	if not arena_locked:
		push_error("tick() called before begin()")
		return events
	if not body.vitals.alive:
		_on_death()
		return events

	phase_ticks += 1
	_maybe_enter_phase_two()

	# Keep the arena honest: the player cannot leave during a fight.
	var dx: int = player_pos.x - arena_center.x
	var dy: int = player_pos.y - arena_center.y
	if dx * dx + dy * dy > arena_radius * arena_radius:
		events.append("player_outside_arena")

	if not telegraphing:
		if phase_ticks % _pattern_breather() == 0:
			_start_pattern()
	else:
		telegraph_ticks -= 1
		if telegraph_ticks <= 0:
			events.append("boss_attack_" + active_pattern)
			telegraphing = false
			active_pattern = ""
	return events


# -- internals ---------------------------------------------------------------


## Ticks between attacks. Phase two is faster but never frantic.
func _pattern_breather() -> int:
	if phase == PHASE_ROOTS:
		return 40
	return 30


## Pattern cycle per phase, built fresh each call.
##
## A class-level const array in GDScript is shared and mutable - `P1-06` already lost a
## day to that with `World.solids` - so the cycle is returned as a new literal rather than
## stored. Nothing here can alias it, and it reads the same as the Python tuple.
func _current_cycle() -> Array:
	if phase == PHASE_ROOTS:
		return [SLAM, THORN_LINE]
	return [SLAM, THORN_LINE, BANK_CLAIM]


func _start_pattern() -> void:
	var cycle := _current_cycle()
	active_pattern = cycle[pattern_index % cycle.size()]
	pattern_index += 1

	var stats := _pattern_stats(active_pattern)
	telegraph_damage = stats[0]
	telegraph_ticks = stats[1]
	telegraphing = true
	events.append("boss_telegraph_" + active_pattern)


## Returns `[damage, telegraph_ticks]`.
func _pattern_stats(pattern: String) -> Array:
	var base: int = 10
	if phase != PHASE_ROOTS:
		base = 14
	if pattern == SLAM:
		return [base, 24 if phase == PHASE_ROOTS else 18]
	if pattern == THORN_LINE:
		return [base - 2, 18 if phase == PHASE_ROOTS else 14]
	# BANK_CLAIM is phase two only: big damage, long warning - the gap has to be findable.
	return [base + 4, 26]


func _maybe_enter_phase_two() -> void:
	if phase != PHASE_ROOTS:
		return
	var percent: int = (body.vitals.health * 100) / body.vitals.max_health
	if percent <= PHASE_CHANGE_AT:
		phase = PHASE_STORM
		phase_ticks = 0
		telegraphing = false
		telegraph_ticks = 0
		active_pattern = ""
		events.append("boss_phase_two")
		events.append("boss_shows_intent")


func _on_death() -> void:
	if defeated:
		return
	defeated = true
	phase = PHASE_DEFEATED
	arena_locked = false
	events.append("boss_defeated")
	events.append("boss_arena_unlocked")


# -- queries -----------------------------------------------------------------


## Which of the three BANK_CLAIM lanes is safe. Deterministic per attempt.
func safe_gap() -> int:
	return pattern_index % 3


func to_dict() -> Dictionary:
	return {
		"phase": phase,
		"health": body.vitals.health,
		"arena_locked": arena_locked,
		"defeated": defeated,
		"active_pattern": active_pattern,
	}


## Damage the boss through one path so the defeat flag cannot be duplicated.
##
## A free function in Python; a `static` here for the same reason `place_on_anchor` is:
## the fight it damages has to be the fight that reports the death.
static func apply_damage(fight: BossFight, amount: int) -> Array:
	if amount <= 0:
		push_error("damage must be positive, got %d" % amount)
		return []
	fight.body.vitals.take_damage(amount)
	return fight.tick(fight.arena_center)
