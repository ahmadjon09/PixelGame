## The simulation core: the single place where AETHERFALL's rules live.
##
## Ported from `tools/aether_sim/sim.py`, **core scope**: movement, collision, dash and
## sprint, melee combat, enemies, death and corpses. The Python module is the executable
## spec and this file mirrors its step order line for line, because the order *is* the
## rule: dash before sprint, sprint before move, move before the swing, the swing before
## the enemies, and vitals ticking after the player's own attack has landed.
##
## What is deliberately **not** here yet: loot, inventory, NPCs, dialogue, quests,
## triggers and the boss fight. Those are separate modules in Python and each pulls in
## content tables, RNG streams and a director; porting all of it in one change would make
## a review impossible and a failure untraceable. `docs/verification/P1-09.md` records the
## split. The hooks (`award_loot`, `inventory`, `npcs`, `director`, `triggers`, `boss`) are
## absent rather than stubbed as no-ops: a stub that silently pays nothing is the exact
## failure mode that once made the loot module unreachable.
##
## Contracts carried from `docs/HARNESS_SPEC.md` C0-C3:
##
## * no wall-clock, no rendering, no input devices, no network;
## * state advances only through `step(intent)`;
## * the same scenario and seed always produce the same state.
##
## Godot 4.8 parses this file (`--check-only`), but no scenario has been *run* on the
## engine yet; `docs/verification/P1-09.md` states exactly which claims are engine-backed
## and which are translation parity.
class_name Sim
extends RefCounted

## The player's body id. `_player_combatant` builds it with 0.
const PLAYER_BODY_ID: int = 0

## Prefix that turns a trigger event into a `player_reached` quest event.
const REACHED_PREFIX: String = "reached_"
## Prefix that turns a pickup event into a `collected` quest event.
const PICKUP_PREFIX: String = "picked_up_"

var world: World
var player: PlayerActor
var anim: AnimState
var tick: int = 0
## Ordered log of things the presentation layer should react to (`"blocked_x"`,
## `"attacked"`, ...). Data, not calls.
var events: Array[String] = []
## Enemies in the world. Empty means a pure movement scenario.
var enemies: Array[Enemy] = []
## The player's health. Only ticked when there is something that can hurt them.
var vitals: Vitals
## The swing currently in flight, if any.
var swing: MeleeAttack
var has_swing: bool = false
## Ticks left before another swing may start.
var attack_cooldown: int = 0
## Corpses: where and when each enemy fell, `[name, x, y, tick]`.
##
## Dead enemies stay in `enemies` (their loot and death bookkeeping lives there) but they
## are invisible to anything drawing the world. Without a corpse record the presentation
## layer cannot show that a fight happened, and a player who looked away cannot tell
## whether the thing they hit died or walked off.
var corpses: Array = []
## Every hit that has landed on the player: `[source, damage, health_lost, health]`.
## Kept because `player_damaged` on its own names no attacker.
var hits: Array = []
##: Internal books: whose death has already been announced. Python keys this on `id()`;
##: an enemy has no `id()` in GDScript, so the index in `enemies` is the stable handle.
var _death_seen: Array[int] = []

var _valid: bool = true


func _init(p_world: World = null) -> void:
	world = p_world
	player = PlayerActor.new()
	anim = AnimState.new()
	tick = 0
	events = []
	enemies = []
	vitals = Vitals.new()
	has_swing = false
	attack_cooldown = 0
	corpses = []
	hits = []
	_death_seen = []


func is_valid() -> bool:
	return _valid


## Move the player to the centre of a tile. Test/scenario helper only.
##
## Refuses to place the player inside a solid tile: a spawn inside a wall is always a
## mistake, and silently allowing it would make later collision tests lie (found while
## fixing the headless collision scenario).
func place_player_at_tile(tile_x: int, tile_y: int) -> void:
	if world == null:
		push_error("place_player_at_tile needs a world")
		_valid = false
		return
	if world.is_solid_tile(tile_x, tile_y):
		push_error("refusing to spawn inside a solid tile %d,%d" % [tile_x, tile_y])
		_valid = false
		return
	player.pos = Vector2i(
		tile_x * World.TILE_MILLI + World.TILE_MILLI / 2,
		tile_y * World.TILE_MILLI + World.TILE_MILLI / 2
	)


## Whole seconds elapsed. Derived, never used for timing decisions.
func elapsed_seconds() -> int:
	return tick / PlayerActor.TICK_RATE


## Advance exactly one fixed tick and return the events of that tick.
func step(intent: Intent) -> Array[String]:
	events = []
	if not vitals.alive:
		# A dead player does not act. The sim reports the fact once per tick as
		# `player_dead` (not `player_died`, which is the transition and must fire exactly
		# once) and does nothing else: no boss sequence, no enemy swings, no loot, no
		# triggers.
		#
		# This contract is shared with `Encounter`, which has carried it since P3-01 and
		# is what the presentation layer polls with. Two death vocabularies in one project
		# was the actual bug: the sim kept running the fight with a corpse and appended
		# `player_died` 47 times to a 2000-tick boss fight.
		events.append("player_dead")
		tick += 1
		return ["player_dead"]
	if intent.has_action("dash"):
		_try_dash(intent)

	var sprinting: bool = _resolve_sprint(intent)
	var delta: Vector2i = player.desired_delta(intent, sprinting)
	var resolved: Vector2i = _resolve_move(delta)
	player.apply(intent, resolved)

	if intent.has_attack():
		_begin_swing()
	if intent.has_interact():
		_interact()

	player.tick_dash()
	_advance_combat()

	anim.update(1.0 / float(PlayerActor.TICK_RATE), player.moving, player.facing)
	tick += 1
	return events


## `interact` with no NPC roster: report the press rather than a silent no-op.
##
## A button that does nothing is indistinguishable from a broken button, and that was
## exactly the P4 critique of the string-only `"attacked"` event. NPCs arrive with the
## conversation port; until then the honest answer is "you pressed it and there was
## nobody there".
func _interact() -> void:
	events.append("interacted")


## Decide whether this tick is a sprint tick, and charge stamina for it.
##
## A sprint is a *held* mode, unlike dash: the intent says "sprint" every tick the key is
## down. It is denied when the player is standing still (nothing to sprint into),
## dashing, dead, or out of stamina - and the denial is reported so the HUD can flash the
## bar instead of silently ignoring the key.
func _resolve_sprint(intent: Intent) -> bool:
	player.sprinting = false
	if not intent.has_action("sprint"):
		return false
	if intent.move_x == 0 and intent.move_y == 0:
		events.append("sprint_refused_standing_still")
		return false
	if player.is_dashing():
		events.append("sprint_refused_dashing")
		return false
	if not vitals.can_sprint():
		events.append("sprint_refused_stamina")
		return false
	player.sprinting = true
	events.append("sprinting")
	return true


## Start a dash if it is affordable and legal, otherwise say why.
##
## Three separate refusals because they need three different UI reactions: on cooldown
## (wait), out of stamina (rest) and already dashing (ignore). Dash is the only stamina
## consumer today, so the stamina bar finally has a gameplay reason to exist.
func _try_dash(intent: Intent) -> void:
	if player.is_dashing():
		events.append("dash_refused_already_dashing")
		return
	if not player.can_dash():
		events.append("dash_refused_cooldown")
		return
	if not vitals.spend_stamina(Vitals.DASH_COST):
		events.append("dash_refused_stamina")
		return
	if not player.begin_dash(intent):
		# can_dash() was true a moment ago; treat a false here as a bug, not a silent
		# refund, because the stamina has already been taken.
		push_error("begin_dash refused after can_dash() approved it")
		_valid = false
		return
	# Dash i-frames are a dodge window: they overwrite a shorter remaining window but never
	# a longer one, so dashing cannot cancel damage already survived.
	vitals.invulnerable_ticks = maxi(vitals.invulnerable_ticks, PlayerActor.DASH_I_FRAMES_TICKS)
	events.append("dashed")


## Start a melee swing, or report why it did not start.
##
## Refusing silently would be the worst option: the player presses attack and nothing
## happens with no feedback.
func _begin_swing() -> void:
	if has_swing and not swing.is_finished():
		events.append("attack_refused_busy")
		return
	if attack_cooldown > 0:
		events.append("attack_refused_cooldown")
		return
	if vitals.stamina < Vitals.ATTACK_COST:
		events.append("attack_refused_stamina")
		return
	vitals.spend_stamina(Vitals.ATTACK_COST)
	swing = MeleeAttack.new(player.facing)
	has_swing = true
	events.append("attacked")


## The player as a hittable body, built fresh so position is always current.
func _player_combatant() -> Combatant:
	return Combatant.new("player", vitals, player.pos, player.radius, PLAYER_BODY_ID)


## Tick the swing, apply its damage, then let enemies act.
func _advance_combat() -> void:
	if attack_cooldown > 0:
		attack_cooldown -= 1
	if has_swing and swing != null:
		var was_finished: bool = swing.is_finished()
		swing.tick()
		if not was_finished and swing.is_finished():
			# The recovery clock starts when the swing ends, not when it starts, so the
			# real cost is swing + cooldown and chaining cannot skip it.
			attack_cooldown = Vitals.ATTACK_COOLDOWN_TICKS
		if swing.is_active():
			var targets: Array[Combatant] = []
			for enemy in enemies:
				if enemy.vitals.alive:
					targets.append(enemy.as_combatant())
			for hit in swing.resolve_melee(player.pos, targets):
				events.append("hit_" + hit.name)

	if not vitals.alive:
		events.append("player_dead")
		return

	# Vitals must tick on every frame, not only when an enemy exists: stamina regen and
	# i-frames are player systems, and gating them on "is there a monster nearby" would
	# freeze the stamina bar in an empty room.
	vitals.tick(player.sprinting)

	var index: int = 0
	while index < enemies.size():
		var enemy: Enemy = enemies[index]
		if not enemy.vitals.alive:
			# A corpse killed by the player's swing still reports its death, exactly once.
			# The book is separate from the swing's `already_hit` because a death must be
			# announced even when nothing paid loot.
			if not _death_seen.has(index):
				_death_seen.append(index)
				events.append("enemy_died")
				_record_corpse(enemy)
			index += 1
			continue
		var enemy_events: Array[String] = enemy.tick(player.pos, world)
		events.append_array(enemy_events)
		if enemy_events.has("enemy_died"):
			_death_seen.append(index)
			_record_corpse(enemy)
		if enemy_events.has("enemy_attack_lands"):
			var lost: int = vitals.take_damage(enemy.enemy_profile.damage)
			events.append_array(vitals.events)
			# Recorded even when i-frames refused it (lost == 0): "an attack landed and
			# cost nothing" is what i-frames *mean*, and a UI that animates a blocked hit
			# needs to know it happened.
			hits.append([enemy.profile_name(), enemy.enemy_profile.damage, lost, vitals.health])
			if lost > 0:
				events.append("player_damaged")
			if not vitals.alive:
				events.append("player_died")
		index += 1


## Remember where an enemy fell, once.
##
## Guarded on `_death_seen` by every caller, so a corpse is written exactly once - the
## same discipline the death event already uses.
func _record_corpse(enemy: Enemy) -> void:
	corpses.append([enemy.profile_name(), enemy.body_pos.x, enemy.body_pos.y, tick])
	events.append("corpse_" + enemy.profile_name())


## Move per axis, cancelling each axis independently on collision.
##
## Per-axis resolution is what makes sliding along a wall feel normal in top-down games
## and is trivial to port to `move_and_slide` semantics.
func _resolve_move(delta: Vector2i) -> Vector2i:
	var resolved_x: int = 0
	var resolved_y: int = 0

	if delta.x != 0:
		var candidate_x: Vector2i = Vector2i(player.pos.x + delta.x, player.pos.y)
		if _fits(candidate_x):
			resolved_x = delta.x
		else:
			events.append("blocked_x")

	if delta.y != 0:
		var candidate_y: Vector2i = Vector2i(player.pos.x + resolved_x, player.pos.y + delta.y)
		if _fits(candidate_y):
			resolved_y = delta.y
		else:
			events.append("blocked_y")

	return Vector2i(resolved_x, resolved_y)


func _fits(pos: Vector2i) -> bool:
	if world == null:
		return true
	var bounds: Vector2i = world.bounds_milli()
	var r: int = player.radius
	if pos.x - r < 0 or pos.y - r < 0:
		return false
	if pos.x + r > bounds.x or pos.y + r > bounds.y:
		return false
	return not world.is_solid_at(pos, r)


## Read-only view of the whole simulation state (C2).
##
## The key set and the value types are the port's oracle: `trace_hash` serialises exactly
## this dictionary, so a difference here is a difference in the hash. Keys are written in
## the same order as the Python one for readability; `JSON.stringify` sorts them, so the
## order is not load-bearing.
func snapshot() -> Dictionary:
	var enemies_alive: int = 0
	for enemy in enemies:
		if enemy.vitals.alive:
			enemies_alive += 1
	return {
		"tick": tick,
		"player": player.to_dict(),
		"anim": anim.to_dict(),
		"events": events.duplicate(),
		"health": vitals.health,
		"alive": vitals.alive,
		"enemies_alive": enemies_alive,
		"stamina": vitals.stamina,
		"pickups_on_ground": 0,
		"corpses": corpses.size(),
		"boss_defeated": false,
	}


## Stable hash of the state, used as the port oracle for GDScript.
##
## `JSON.stringify` with `sort_keys` and no whitespace produces the **same bytes** as
## Python's `json.dumps(..., sort_keys=True, separators=(",", ":"))`; verified on the
## engine before this file was written. That makes the hash a real oracle: if the GDScript
## state differs in any field the digest differs, and the parity test does not have to
## maintain a second copy of the comparison logic.
##
## `pickups_on_ground` and `boss_defeated` are constants in core scope because loot and the
## boss are not ported yet; they stay in the dictionary so the hash covers the same shape
## the Python sim has, and a future port changes a number rather than the payload.
func trace_hash() -> String:
	var payload: String = JSON.stringify(snapshot(), "", true)
	return payload.sha256_text()


func tile_of_player() -> Vector2i:
	if world == null:
		return Vector2i(0, 0)
	return world.tile_at(player.pos)
