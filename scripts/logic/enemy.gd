## Enemy AI as a deterministic state machine, ported from `tools/aether_sim/enemy.py`.
##
## Six states, one tick at a time: idle, patrol, chase, attack, recover, dead. All
## decisions are integer tick counters, so given the same start state and the same player
## positions the enemy does exactly the same thing — the only way an AI can be
## regression-tested at all.
##
## The one rule that is not negotiable: damage never lands before a telegraph has
## completed. An enemy that hits without warning is not hard, it is unreadable.
##
## Enemy profiles live in `enemy_profile.gd`: one class per file, which keeps this one
## readable and keeps the parity translator honest.
##
## Godot has never run this file (B-01). `tests/test_enemy_parity.py` translates its text
## and runs that; the state machine is compared tick by tick, the engine load is not.
class_name Enemy
extends RefCounted

enum AiState { IDLE, PATROL, CHASE, ATTACK, RECOVER, DEAD }

const STATE_NAMES: Dictionary = {
	AiState.IDLE: "idle",
	AiState.PATROL: "patrol",
	AiState.CHASE: "chase",
	AiState.ATTACK: "attack",
	AiState.RECOVER: "recover",
	AiState.DEAD: "dead",
}

const THOUSANDTHS: int = 1000
const MILLI: int = 1000
const TILE_MILLI: int = 16 * MILLI

## How many ticks a patrolling enemy stands at each waypoint before moving on.
const PATROL_PAUSE_TICKS: int = 30

## Ticks an enemy idles with nothing to do before it starts walking its route.
const IDLE_TICKS_BEFORE_PATROL: int = 60

## The player's melee reach: an enemy outranging it can never be traded with.
const PLAYER_REACH_MILLI: int = 20 * MILLI

var enemy_profile: EnemyProfile
var body_pos: Vector2i
var body_radius: int
var body_id: int
var vitals: Vitals
var state: AiState = AiState.IDLE
var state_ticks: int = 0
var cooldown: int = 0
## Ticks until the winding-up attack lands; 0 means no attack in progress.
var telegraph_ticks_left: int = 0
var telegraph_damage: int = 0
var telegraphing: bool = false
## Last position where the player was seen; used to keep chasing briefly.
var last_known: Vector2i
## Index of the waypoint the enemy is walking toward.
var patrol_index: int = 0
## +1 walks the route forward, -1 walks it back (ping-pong).
var patrol_direction: int = 1
## Ticks spent waiting at a waypoint before moving on.
var patrol_pause: int = 0
## Where this body started, so patrol offsets can be resolved per instance.
var spawn_pos: Vector2i
var has_spawn_pos: bool = false


func _init(
		p_profile: EnemyProfile,
		p_pos: Vector2i,
		p_body_id: int,
		p_radius: int = 5 * MILLI
	) -> void:
	enemy_profile = p_profile
	body_pos = p_pos
	body_id = p_body_id
	body_radius = p_radius
	spawn_pos = p_pos
	has_spawn_pos = true
	vitals = Vitals.new()
	vitals.events = []
	last_known = Vector2i(0, 0)
	if body_id <= 0:
		push_error("enemy body_id must be a positive, player-distinct id")


## Create an enemy of `profile_id` at `pos` with its patrol anchored there.
##
## `body_id` is required: defaulting it to 0 made every spawned enemy share the player's
## id, and "one hit per swing" bookkeeping then ignores the real target.
static func spawn(profile_id: String, pos: Vector2i, p_body_id: int) -> Enemy:
	if p_body_id <= 0:
		push_error("enemy body_id must be a positive, player-distinct id")
	return Enemy.new(profile_for(profile_id), pos, p_body_id)


## The three Island 1 enemies. Numbers are placeholders, not tuned.
##
## Ranges are in **tiles** converted with TILE_MILLI so they read against the 16x16 grid.
## Speeds are *milli per tick* (already divided by 60).
static func profile_for(profile_id: String) -> EnemyProfile:
	if profile_id == "slime":
		return EnemyProfile.new(
			"slime",
			6 * TILE_MILLI,
			1 * TILE_MILLI,
			1 * MILLI,
			4, 10, 40, 15,
			[
				Vector2i(0, 0),
				Vector2i(2 * TILE_MILLI, 0),
				Vector2i(2 * TILE_MILLI, 2 * TILE_MILLI),
				Vector2i(0, 2 * TILE_MILLI),
			]
		)
	if profile_id == "wolf":
		# A wolf is faster than a walk but slower than a sprint, so it *can* be left
		# behind by a player who spends stamina. At 3 * MILLI it outran the player's
		# 100 px/s walk outright, which made it an unavoidable death.
		return EnemyProfile.new(
			"wolf",
			10 * TILE_MILLI,
			1 * TILE_MILLI,
			2 * MILLI / 3,
			7, 6, 30, 10,
			[
				Vector2i(0, 0),
				Vector2i(6 * TILE_MILLI, 0),
				Vector2i(6 * TILE_MILLI, 3 * TILE_MILLI),
			]
		)
	if profile_id == "treant":
		return EnemyProfile.new(
			"treant",
			5 * TILE_MILLI,
			1 * TILE_MILLI + TILE_MILLI / 2,
			1 * MILLI,
			14, 20, 60, 30,
			[Vector2i(0, 0), Vector2i(3 * TILE_MILLI, 0)]
		)
	push_error("unknown enemy profile %s" % profile_id)
	return EnemyProfile.new("invalid", 1, 1, 1, 1, 1, 1, 1, [])


## Advance one tick. Returns the events the presentation layer must show.
##
## `world` may be null: when it is omitted, aggro is radius-only, which is what the
## tests that do not model geometry expect.
func tick(player_pos: Vector2i, world: World = null) -> Array[String]:
	var events: Array[String] = []
	if not vitals.alive:
		if state != AiState.DEAD:
			state = AiState.DEAD
			events.append("enemy_died")
		return events

	if not has_spawn_pos:
		spawn_pos = body_pos
		has_spawn_pos = true

	# The body owns the same `Vitals` as the player, so it gains i-frames when hit.
	# Nobody ticked them, which meant one hit granted permanent immunity: an enemy
	# could be struck once and never damaged again. Ticking here is what makes a
	# second hit possible.
	vitals.tick()

	state_ticks += 1
	if cooldown > 0:
		cooldown -= 1

	var dx: int = player_pos.x - body_pos.x
	var dy: int = player_pos.y - body_pos.y
	var distance_sq: int = dx * dx + dy * dy

	var can_see: bool = distance_sq <= enemy_profile.sight_milli * enemy_profile.sight_milli
	if can_see and world != null:
		can_see = Sight.has_line_of_sight(world, body_pos, player_pos)

	if state == AiState.IDLE or state == AiState.PATROL:
		if can_see:
			_enter(AiState.CHASE)
			last_known = player_pos
			events.append("enemy_spotted_player")
		elif state == AiState.IDLE and state_ticks > IDLE_TICKS_BEFORE_PATROL:
			_enter(AiState.PATROL)
			_begin_patrol()
			events.append("enemy_patrolling")
		elif state == AiState.PATROL:
			# Walk the route only when the player has not been spotted.
			events.append_array(_walk_patrol(world))

	elif state == AiState.CHASE:
		last_known = player_pos
		if distance_sq <= enemy_profile.attack_range_milli * enemy_profile.attack_range_milli:
			_enter(AiState.ATTACK)
			# A telegraph is created *now*; damage only after it completes.
			telegraph_ticks_left = enemy_profile.telegraph_ticks
			telegraph_damage = enemy_profile.damage
			telegraphing = true
			events.append("enemy_winding_up")
		else:
			var step: int = enemy_profile.chase_speed_milli
			if step <= 0:
				step = 1
			var move := Vector2i(_clamp(dx, step), _clamp(dy, step))
			body_pos = Vector2i(body_pos.x + move.x, body_pos.y + move.y)
			var lost: bool = distance_sq > (enemy_profile.sight_milli * 2) * (enemy_profile.sight_milli * 2)
			if not lost and world != null:
				lost = not Sight.has_line_of_sight(world, body_pos, player_pos)
			if lost:
				_enter(AiState.IDLE)
				events.append("enemy_lost_player")

	elif state == AiState.ATTACK:
		if not telegraphing:
			push_error("attack state without a telegraph")
			_enter(AiState.IDLE)
			return events
		telegraph_ticks_left -= 1
		if telegraph_ticks_left <= 0:
			events.append("enemy_attack_lands")
			telegraphing = false
			_enter(AiState.RECOVER)
			cooldown = enemy_profile.attack_cooldown_ticks

	elif state == AiState.RECOVER:
		if state_ticks >= enemy_profile.recover_ticks:
			var in_sight: bool = distance_sq <= enemy_profile.sight_milli * enemy_profile.sight_milli
			_enter(AiState.CHASE if in_sight else AiState.IDLE)

	return events


## The profile's offsets resolved against this body's spawn point.
func patrol_route() -> Array[Vector2i]:
	var origin := spawn_pos
	if not has_spawn_pos:
		origin = body_pos
	var route: Array[Vector2i] = []
	for offset in enemy_profile.patrol:
		route.append(Vector2i(origin.x + offset.x, origin.y + offset.y))
	return route


## Start walking from the *next* waypoint, not the one under our feet.
##
## An enemy usually spawns on its first waypoint. Without this it would announce
## "reached waypoint" on the tick it starts patrolling and then stand still for a
## pause it never earned.
func _begin_patrol() -> void:
	var route: Array[Vector2i] = patrol_route()
	if route.size() < 2:
		return
	var nearest: int = 0
	var best: int = -1
	var i: int = 0
	while i < route.size():
		var odx: int = route[i].x - body_pos.x
		var ody: int = route[i].y - body_pos.y
		var d: int = odx * odx + ody * ody
		if best < 0 or d < best:
			best = d
			nearest = i
		i += 1
	patrol_index = (nearest + 1) % route.size()
	if nearest == route.size() - 1:
		patrol_direction = -1


## Move one step along the route. Never steps into a solid tile.
func _walk_patrol(world: World = null) -> Array[String]:
	var events: Array[String] = []
	var route: Array[Vector2i] = patrol_route()
	if route.size() < 2:
		return events

	if patrol_pause > 0:
		patrol_pause -= 1
		return events

	var target: Vector2i = route[patrol_index % route.size()]
	var ox: int = target.x - body_pos.x
	var oy: int = target.y - body_pos.y
	var step: int = enemy_profile.chase_speed_milli
	if step == 0:
		step = 1

	if ox * ox + oy * oy <= step * step:
		# Close enough: snap to the waypoint, then pause and pick the next.
		body_pos = target
		patrol_pause = PATROL_PAUSE_TICKS
		var last: int = route.size() - 1
		if patrol_index >= last:
			patrol_direction = -1
		elif patrol_index <= 0:
			patrol_direction = 1
		patrol_index += patrol_direction
		events.append("enemy_reached_waypoint")
		return events

	var move := Vector2i(_clamp(ox, step), _clamp(oy, step))
	var candidate := Vector2i(body_pos.x + move.x, body_pos.y + move.y)
	if world != null:
		if world.is_solid_at(candidate, body_radius):
			# Blocked: skip to the next waypoint instead of grinding a wall.
			patrol_index = (patrol_index + 1) % route.size()
			events.append("enemy_patrol_blocked")
			return events
	body_pos = candidate
	return events


func _enter(p_state: AiState) -> void:
	state = p_state
	state_ticks = 0


func to_dict() -> Dictionary:
	return {
		"profile": enemy_profile.id,
		"state": STATE_NAMES[state],
		"cooldown": cooldown,
		"telegraphing": telegraphing,
	}


static func _clamp(value: int, limit: int) -> int:
	if value > limit:
		return limit
	if value < -limit:
		return -limit
	return value


## This enemy as a hittable body.
##
## The Python `Enemy` owns a `Combatant`; the port keeps the same fields flat on the enemy
## (`body_pos`, `body_radius`, `body_id`, `vitals`) because a nested object would have to be
## kept in sync on every position write, and the AI writes `body_pos` in three places. This
## accessor is the bridge, built fresh so the position is always the current one - exactly
## what `_player_combatant` does for the player, and for the same reason.
func as_combatant() -> Combatant:
	return Combatant.new(profile_name(), vitals, body_pos, body_radius, body_id)


## The profile id, which is what Python's `Enemy.body.name` holds.
func profile_name() -> String:
	if enemy_profile == null:
		return ""
	return enemy_profile.id
