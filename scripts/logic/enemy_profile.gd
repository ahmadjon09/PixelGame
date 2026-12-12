## One enemy's tunable numbers, separate from its behaviour on purpose.
##
## Ported from `tools/aether_sim/enemy.py`. A profile is shared by every enemy of a
## type, so a patrol route is stored as **offsets from the spawn point** rather than
## absolute positions: absolute waypoints would march every slime on the island to the
## same corner of the map.
##
## Godot has never run this file (B-01). `tests/test_enemy_parity.py` translates its
## text and runs that; the numbers are compared against the reference field by field.
class_name EnemyProfile
extends RefCounted

const THOUSANDTHS: int = 1000
const MILLI: int = 1000
const TILE_MILLI: int = 16 * MILLI

## The player's melee reach: an enemy outranging it can never be traded with, which is
## not a difficulty setting — it is an unwinnable fight.
const PLAYER_REACH_MILLI: int = 20 * MILLI

var id: String
var sight_milli: int
var attack_range_milli: int
var chase_speed_milli: int
var damage: int
var telegraph_ticks: int
var attack_cooldown_ticks: int
var recover_ticks: int
## Patrol route as **offsets from the spawn point**, walked in order and reversed at the
## ends. Empty means "stand still and look around".
var patrol: Array

var _valid: bool = true


func _init(
		p_id: String = "",
		p_sight_milli: int = 1,
		p_attack_range_milli: int = 1,
		p_chase_speed_milli: int = 1,
		p_damage: int = 1,
		p_telegraph_ticks: int = 1,
		p_attack_cooldown_ticks: int = 1,
		p_recover_ticks: int = 1,
		p_patrol: Array = []
	) -> void:
	id = p_id
	sight_milli = p_sight_milli
	attack_range_milli = p_attack_range_milli
	chase_speed_milli = p_chase_speed_milli
	damage = p_damage
	telegraph_ticks = p_telegraph_ticks
	attack_cooldown_ticks = p_attack_cooldown_ticks
	recover_ticks = p_recover_ticks
	patrol = p_patrol

	if id.is_empty():
		push_error("profile needs an id")
		_valid = false
	if patrol.size() == 1:
		push_error("%s: a patrol needs at least two waypoints" % id)
		_valid = false
	if sight_milli <= 0 or attack_range_milli <= 0:
		push_error("%s: ranges must be positive" % id)
		_valid = false
	if attack_range_milli > sight_milli:
		push_error("%s: attack range cannot exceed sight range" % id)
		_valid = false
	if telegraph_ticks < 1:
		push_error("%s: telegraph must last at least one tick" % id)
		_valid = false
	if damage <= 0:
		push_error("%s: damage must be positive" % id)
		_valid = false
	if attack_range_milli > PLAYER_REACH_MILLI + TILE_MILLI / 2:
		push_error(
			"%s: attack range %d is beyond the player's reach (%d); the enemy would hit "
			% [id, attack_range_milli, PLAYER_REACH_MILLI]
			+ "without ever being hittable"
		)
		_valid = false


## Whether every rule above held. `push_error` is a log, not an exception: a Godot
## build has to keep running, so the caller checks this instead of catching.
func is_valid() -> bool:
	return _valid


## The single fairness rule, in one place: the player must be able to hit back.
func is_fair() -> bool:
	return attack_range_milli <= PLAYER_REACH_MILLI + TILE_MILLI / 2
