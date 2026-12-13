## The simulation core: the single place where AETHERFALL's rules live.
##
## Ported from `tools/aether_sim/sim.py`, **core scope**: movement, collision, dash and
## sprint, melee combat, enemies, death and corpses. The Python module is the executable
## spec and this file mirrors its step order line for line, because the order *is* the
## rule: dash before sprint, sprint before move, move before the swing, the swing before
## the enemies, and vitals ticking after the player's own attack has landed.
##
## What is deliberately **not** here yet: loot tables, inventory and the crafting
## envelope. Those pull in content tables and RNG streams; `docs/verification/P1-09.md`
## records the split. The hooks are absent rather than stubbed as no-ops: a stub that
## silently pays nothing is the exact failure mode that once made the loot module
## unreachable.
##
## The **boss fight** was in that list until P1-13. `boss.gd` now lives here too, because
## `v04_guardian` cannot be completed without it: the quest asks for
## `boss_forest_guardian` to be defeated, and nothing in GDScript could defeat it.
##
## **What was added by P1-12**, and why it matters: `npcs`, `dialogue_trees`, `director`
## and `triggers`. Until they were here, `_interact` appended `"interacted"` and checked
## nothing, and `REACHED_PREFIX` was a constant nobody used - so a player could walk to the
## arena and nothing happened, and could press interact next to Mira and nothing happened.
## Three modules produced the events the quest director was waiting for and none of them
## was wired in. These fields are that wiring, and `_feed_director` is the only place the
## simulation talks about quests.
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
## Prefix of a boss pattern landing. Used to find the attack frame in a tick's events.
const BOSS_ATTACK_PREFIX: String = "boss_attack_"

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
## People standing in the world. When set, `interact` finds the nearest one in range and
## opens their conversation instead of only logging `"interacted"`.
var npcs: NpcRoster = null
## Dialogue trees by id, so `interact` can open the conversation the NPC points at without
## a caller wiring a runner first.
var dialogue_trees: Dictionary = {}
## The conversation that is currently open, if any. Its completion is what satisfies
## `talk_to` objectives.
var dialogue: DialogueTree = null
## The NPC the player is currently talking to, if any.
var talking_to: String = ""
## Spatial triggers. When set, walking into an anchor fires `reached_<anchor>` once per
## crossing instead of a test feeding that event by hand.
var triggers: TriggerMap = null
## The quest adapter. When set, this tick's events are handed to it and completed quests
## are appended as `quest_completed_<id>`.
var director: QuestDirector = null
## The boss fight, when this sim is a boss arena. Ticked just before the director so a
## genuine kill is fed as `boss_defeated` in the same batch as everything else.
var boss: BossFight = null

##: Items lying on the ground, as `{item_id, count, pos: Vector2i, magnet_radius}`.
##
## Loot is a *magnet*: the player does not press a key to pick something up, they walk
## close enough. The radius is one tile - the Python module shipped `2 * MILLI` (two
## pixels) for a while, which is smaller than the player's own body, so loot fell one tile
## away from every real fight and was never collected (see `loot.py`).
var pickups: Array[Dictionary] = []

##: The player's bag. Without it a pickup has nowhere to go and every drop would be
## deleted on contact, so loot stays on the ground when this is null.
var inventory: Inventory = null
## Whether a boss kill pays out its loot table. False until the item database and the
## portable RNG are wired into this file - see `_step_boss`. Python defaults this to True
## and raises without an item table; here it is False and honest, because there is no
## table to raise about.
var award_loot: bool = false
##: Internal books: whose death has already been announced. Python keys this on `id()`;
##: an enemy has no `id()` in GDScript, so the index in `enemies` is the stable handle.
var _death_seen: Array[int] = []
##: True once the boss's death has been reported. Python guards the same payout with
##: `_loot_awarded`; `BossFight.defeated` stays true forever, so the report needs its own
##: latch or every later tick would announce the kill again.
var _boss_death_seen: bool = false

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
	npcs = null
	dialogue_trees = {}
	dialogue = null
	talking_to = ""
	triggers = null
	director = null
	boss = null
	award_loot = false
	_death_seen = []
	_boss_death_seen = false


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
	# After the move, before the director sees this tick's batch: a shard the player just
	# walked onto must satisfy its `collect` objective on *this* tick, not the next one.
	_collect_loot()
	_advance_combat()
	# The boss after ordinary combat: its patterns land on the player the same tick they
	# resolve, and `boss_defeated` is then in `events` before the director sees the batch.
	_step_boss()
	# Triggers after the move, so the position checked is the one the player just
	# arrived at. Feeding the director last means every event this tick - a boss death,
	# a pickup, a trigger, a conversation - is handed over in one batch.
	_check_triggers()
	_feed_director()

	anim.update(1.0 / float(PlayerActor.TICK_RATE), player.moving, player.facing)
	tick += 1
	return events


## Drop an item on the ground at a world position.
##
## Positions are in milli-units, the same space the player occupies; callers usually have
## a tile centre to hand (`tile * TILE_MILLI + TILE_MILLI / 2`).
func drop_item(item_id: String, count: int, pos: Vector2i) -> void:
	if count < 1:
		push_error("pickup count must be positive")
		return
	pickups.append({
		"item_id": item_id,
		"count": count,
		"pos": pos,
		"magnet_radius": World.TILE_MILLI,
	})


## Collect every pickup within its magnet radius of the player.
##
## Nothing is deleted into a full bag: a drop the player cannot carry stays on the ground
## and reports `pickup_blocked_full_inventory`, because silently losing the item the story
## needs is worse than leaving it visible. That is the exact bug `inventory.py` was written
## to prevent.
func _collect_loot() -> void:
	if pickups.is_empty():
		return
	var player_pos: Vector2i = player.pos
	var remaining: Array[Dictionary] = []
	for pickup in pickups:
		var pos: Vector2i = pickup["pos"]
		var radius: int = int(pickup["magnet_radius"])
		var dx: int = pos.x - player_pos.x
		var dy: int = pos.y - player_pos.y
		if dx * dx + dy * dy > radius * radius:
			remaining.append(pickup)
			continue
		if inventory == null:
			remaining.append(pickup)
			events.append("pickup_blocked_no_inventory")
			continue
		if not inventory.add(String(pickup["item_id"]), int(pickup["count"])):
			remaining.append(pickup)
			events.append("pickup_blocked_full_inventory")
			continue
		events.append(PICKUP_PREFIX + String(pickup["item_id"]))
	pickups = remaining


## Find the nearest NPC in range and open their conversation.
##
## A roster that is absent or has nobody in range emits `interacted_with_nothing` rather
## than a silent no-op: a button that does nothing is indistinguishable from a broken
## button, and that was the P4 critique of the string-only `"attacked"` event.
##
## The range is the melee reach (20 px), not a generous bubble. Two different "close
## enough" numbers in one game is how players end up mashing a button that does nothing.
func _interact() -> void:
	if npcs == null:
		events.append("interacted")
		return
	var npc: Npc = npcs.nearest(player.pos)
	if npc == null:
		events.append("interacted_with_nothing")
		return
	talking_to = npc.id
	events.append("talked_to_" + npc.id)
	_open_dialogue(npc)


## Open the NPC's conversation, if the trees were supplied.
##
## Kept separate and tolerant: a sim that has NPCs but no trees is a legitimate
## configuration (the roster is still useful for pacing and collision). What it must not do
## is silently pretend a conversation started.
func _open_dialogue(npc: Npc) -> void:
	if dialogue_trees.is_empty():
		return
	if not dialogue_trees.has(npc.dialogue_id):
		events.append("dialogue_missing_" + npc.dialogue_id)
		return
	var tree: DialogueTree = dialogue_trees[npc.dialogue_id]
	# The runner starts with the quest log's flags, so a line gated on `met_saro` behaves
	# the same whether the player just met him or met him an hour ago.
	var start_flags: Dictionary = {}
	if director != null:
		start_flags = director.log.flags.duplicate()
	dialogue = tree
	dialogue.begin(start_flags)


## Emit `reached_<anchor>` when the player walks into an anchor.
##
## The event carries the anchor id, which is also the quest target, so `_feed_director` can
## hand it over without a lookup table. Firing is edge-triggered: walking out and back in
## fires again, because `v05_binding` asks the player to *return* to the beacon.
func _check_triggers() -> void:
	if triggers == null:
		return
	for zone_id in triggers.entering(PLAYER_BODY_ID, player.pos):
		events.append(REACHED_PREFIX + zone_id)


## Hand this tick's events to the quest adapter, if one is attached.
##
## The target is inferred from the event that fired, because the simulation should not have
## to know quest ids. `boss_defeated` means the guardian; `picked_up_<item>` becomes a
## `collected` event for that item; `reached_<anchor>` becomes `player_reached` for that
## anchor; and a finished conversation becomes `talked_to` for the NPC it was with.
func _feed_director() -> void:
	if director == null:
		return
	var feed: Array = []
	for event in events:
		if event == "boss_defeated":
			feed.append([event, "boss_forest_guardian", 1])
		elif event.begins_with(PICKUP_PREFIX):
			feed.append(["collected", event.substr(PICKUP_PREFIX.length()), 1])
		elif event.begins_with(REACHED_PREFIX):
			feed.append(["player_reached", event.substr(REACHED_PREFIX.length()), 1])
	if dialogue != null:
		var dialogue_event: String = dialogue.completed_event()
		if dialogue_event != "":
			feed.append([dialogue_event, dialogue.npc_target(), 1])
			# Report the conversation exactly once, then close it. `completed_event`
			# returns "talked_to" for as long as `finished` stays true, so every tick the
			# conversation stayed open re-fed the same event.
			dialogue = null
			talking_to = ""
	# One event at a time, because each carries its own target: a tick that produced both a
	# boss death and a trigger would otherwise be fed to the director as one target-less
	# batch and satisfy nothing.
	var single: Array = []
	for entry in feed:
		single = []
		single.append(entry[0])
		var completed: Array = director.feed(single, entry[1], int(entry[2]))
		for quest_id in completed:
			events.append("quest_completed_" + quest_id)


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
	# A swing that has finished is **not** busy. Testing `has_swing` alone refused every
	# attack after the first one: `has_swing` is only ever cleared at `reset()`, and
	# `is_finished()` becomes true on a later tick than the one the button is pressed on -
	# `_begin_swing` runs before `_advance_combat`, so the tick a swing ends in still sees
	# the old object. The player got exactly one hit per life and every later press said
	# `attack_refused_busy`, which reads as a dead button rather than a rule.
	if has_swing and swing != null and not swing.is_finished():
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
## Advance the boss and let a landed pattern hit the player.
##
## Same rule as P7-07 (and the Python `_step_boss`): the damage is read from the telegraph
## *before* ticking, because `BossFight.tick` clears it on the frame the attack lands. A
## port that read it afterwards would deal 0 damage to a player who never left the arena
## and the fight would be unlosable - which reads as "the boss is too easy", not as a bug.
##
## **Loot is not paid here, and the sim says so.** `_award_boss_loot` needs the item
## database, the portable RNG and the inventory; P1-10 ported those but wiring them into
## the sim is a separate phase. Python's `Sim` has an `award_loot` flag for this exact
## situation and raises when loot would be paid without an item table - "a boss that dies
## and drops nothing is indistinguishable from a bug". The GDScript equivalent is
## `award_loot = false` with a comment, not a silent skip: `boss_defeated` still fires,
## which is what `v04_guardian` waits for, and the missing payout is a named gap in
## `docs/verification/P1-13.md` rather than something a player would report as "the boss
## drops nothing".
func _step_boss() -> void:
	if boss == null:
		return
	# The boss's own vitals must tick. `Vitals.take_damage` sets 20 ticks of i-frames on
	# every hit, and only `Vitals.tick` ever decrements them - so a body whose vitals are
	# never ticked becomes permanently invulnerable after the **first** hit it takes. That
	# was the guardian: one swing landed, and every swing after it did nothing forever.
	# The player's vitals tick in `_advance_combat`; the boss has no such line, and an
	# enemy's vitals are ticked inside `Enemy.tick`. This is the missing third case, and it
	# is invisible to any test that kills the boss by calling `apply_damage` once with a
	# number larger than its health pool.
	boss.body.vitals.tick(false)
	# Read the pending damage first: `tick` is what clears the telegraph.
	var pending: int = 0
	if boss.telegraphing:
		pending = boss.telegraph_damage
	# The boss's own `events` is wiped at the top of `tick`, so anything `begin()` or a
	# kill between steps put there is gone by the time we ask. `defeated` is the durable
	# fact: it has a single writer (`BossFight._on_death`) and never clears. Reporting the
	# death from that flag is the GDScript equivalent of Python's `_award_boss_loot`,
	# which re-emits the two events from `boss.defeated` rather than trusting the array.
	var kill_frame: bool = boss.defeated and not _boss_death_seen
	var boss_events: Array = boss.tick(player.pos)
	if kill_frame:
		_boss_death_seen = true
		boss_events.append("boss_defeated")
		boss_events.append("boss_arena_unlocked")
	# The prefix is tested on the array the boss returned, not on a copy appended to
	# `events`: `events` is `Array[String]` and re-wraps each element as it goes in, which
	# strips the `String` methods the parity translator gives array elements (B-13, fifth
	# appearance). The boss's own array keeps them.
	var landed: bool = false
	for boss_event in boss_events:
		events.append(boss_event)
		if boss_event.begins_with(BOSS_ATTACK_PREFIX):
			landed = true
	if not landed:
		return
	if pending <= 0:
		push_error("a boss attack landed with no telegraph damage; damage must be read before tick()")
		return
	var lost: int = vitals.take_damage(pending)
	for vital_event in vitals.events:
		events.append(str(vital_event))
	hits.append([boss.body.name, pending, lost, vitals.health])
	if lost > 0:
		events.append("player_damaged")
	if not vitals.alive:
		events.append("player_died")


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
			# The boss is **not** in `enemies`: it lives in its own field, because its
			# patterns and phases are a different machine from a wandering slime. That
			# split is right, but it meant a swing only ever looked at ordinary creatures -
			# the guardian could be stood next to and hit forever without losing a point of
			# health, and `v04_guardian` could never close from play. The Python reference
			# has the same hole for the same reason, which is why 975 tests did not see it:
			# every boss test called `BossFight.apply_damage` directly instead of swinging.
			if boss != null and boss.body != null and boss.body.vitals.alive:
				targets.append(boss.body)
			# `resolve_melee` applies the damage itself, to whatever body it is handed, so
			# adding the boss here is the whole fix: no second `apply_damage` call, which
			# would have hit for double.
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
		"pickups_on_ground": pickups.size(),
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
