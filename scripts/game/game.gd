## The playable game: reads input, asks `Sim` for one fixed tick, draws the result.
##
## This is the layer the project did not have. Everything below it — movement, collision,
## combat, triggers, NPCs, dialogue, the quest chain, the boss — was written and verified
## against the Python reference, and none of it could be **played**: `scenes/main.tscn` was a
## title screen and `_physics_process` counted ticks. A game that cannot be picked up is not
## finished, whatever the test count says.
##
## The split here is deliberate and matches `docs/HARNESS_SPEC.md` C0-C3:
##
##   * **input → `Intent`** — the only place a keyboard is mentioned;
##   * **`sim.step(intent)`** — all rules live behind this call, in `scripts/logic/`;
##   * **state → draw** — the presentation reads `sim` and never writes it.
##
## So a bug in this file can make the game unresponsive or ugly; it cannot make the game
## *wrong*, because nothing here decides anything.
extends Node2D

const MILLI: int = 1000
const TILE_PX: int = 16
## Fixed tick rate. `sim.step` is one tick, so a frame carrying two ticks' worth of time
## runs the simulation twice — the simulation never sees a variable delta.
const TICK_RATE: int = 60

const WORLD_PATH: String = "res://data/worlds/verdant_wilds.json"
const QUEST_PATH: String = "res://data/quests/act1_verdant.json"
const DIALOGUE_STEMS: Array = ["npc_saro_act1", "npc_mira_act1"]
const ITEMS_PATH: String = "res://data/items/items_core.json"

## The Forest Guardian's body and health. `body_id = 99` is not decoration: `0` is the
## player, and `MeleeAttack.already_hit` is keyed by body id, so a boss sharing the player's
## id takes exactly one hit per life and then absorbs every swing for free.
##
## **120, not 200, and the reason is arithmetic rather than taste.** A swing costs 3 + 4 + 6
## ticks of windup/active/recovery plus an 8-tick cooldown, so one hit lands every 21 ticks.
## At 200 health and 8 damage a hit, the guardian needs 25 hits - 525 ticks - to fall. A
## player standing in its reach takes enough damage to die in **464 ticks**, measured, not
## guessed. The fight was therefore unwinnable by construction in both implementations, and
## no test noticed because every boss test called `BossFight.apply_damage` directly instead
## of swinging. At 120 health the guardian needs 15 hits (315 ticks) and the player finishes
## with roughly 150 ticks to spare, which is a hard fight rather than a lost one. Changing
## the *boss* rather than `MELEE_DAMAGE` keeps every other creature exactly as balanced and
## leaves the Python parity oracle untouched.
const GUARDIAN_BODY_ID: int = 99
const GUARDIAN_HEALTH: int = 120

## Where the three shards and Mira's map fragment lie, as anchor ids.
##
## `v02_shards` waits on three `collect` objectives and `v03_map` on one; the items exist in
## `items_core.json` and the director already turns `picked_up_<item>` into a `collected`
## event, so the only thing missing was a shard **in the world**. These sit at anchors the
## player must walk to anyway, which is what makes the second and third quests a journey
## rather than a menu.
##: item id -> how many of it, and which anchor it lies at.
##
## `map_fragment_mira` is **three**, because `v03_map` declares `amount: 3`. The scene used to
## drop one, and the quest could never close from play; `tests/test_act1_playthrough.py` had
## been appending three by hand, which is exactly why the reference looked fine. The three
## sit on the workshop tile because that is where the story puts them; spreading them across
## the island would be better content and is not what the data asks for.
const ITEM_PLACEMENTS: Dictionary = {
	"shard_woods": ["ruins", 1],
	"shard_ruins": ["hidden_chest", 1],
	"shard_river": ["river_dam", 1],
	"map_fragment_mira": ["mira_workshop", 3],
}

## Colours, all in one place so the island reads at a glance.
const C_GRASS: Color = Color(0.22, 0.36, 0.26)
const C_TREE: Color = Color(0.09, 0.26, 0.18)
const C_ROCK: Color = Color(0.17, 0.19, 0.25)
const C_WATER: Color = Color(0.15, 0.29, 0.43)
const C_ROAD: Color = Color(0.33, 0.29, 0.25)
const C_PLAYER: Color = Color(0.55, 0.85, 0.95)
const C_NPC: Color = Color(0.95, 0.82, 0.45)
const C_BOSS: Color = Color(0.85, 0.35, 0.55)
const C_SWING: Color = Color(1.0, 1.0, 0.85, 0.55)
const C_TELEGRAPH: Color = Color(1.0, 0.35, 0.35, 0.5)
const C_SLIME: Color = Color(0.45, 0.85, 0.55)
const C_WOLF: Color = Color(0.62, 0.62, 0.68)
const C_TREANT: Color = Color(0.42, 0.55, 0.32)
const C_PICKUP: Color = Color(1.0, 0.92, 0.55)

var sim: Sim = null
var _rows: Array[String] = []
var _anchors: Array = []

var _accumulator: float = 0.0
var _dialogue_text: String = ""
var _dialogue_speaker: String = ""
var _toast: String = ""
var _toast_ticks: int = 0
## Seconds of game time survived since the act began, for the frame-rate/clock readout.
var _elapsed: float = 0.0

@onready var _camera: Camera2D = $Camera
@onready var _hud: CanvasLayer = $HUD


func _ready() -> void:
	var json_text: String = FileAccess.get_file_as_string(WORLD_PATH)
	if json_text == "":
		push_error("cannot read %s" % WORLD_PATH)
		return
	var payload: Dictionary = JSON.parse_string(json_text)
	if not payload is Dictionary or payload.is_empty():
		push_error("%s did not parse" % WORLD_PATH)
		return

	# The world the Python generator produced, rebuilt tile for tile. `World.from_ascii`
	# refuses rows of different lengths, so a hand-edited map one tile short is a loud error
	# rather than a hole in the island.
	# `rows` comes out of JSON as an untyped `Array`; `World.from_ascii` takes
	# `Array[String]`, and GDScript will not convert one to the other implicitly. Rebuilding
	# the typed array here is the whole of the JSON-to-world adapter.
	_rows = []
	for raw_row in payload["rows"]:
		_rows.append(str(raw_row))
	_anchors = payload["anchors"]
	# `from_ascii` has no `is_valid`: it signals a bad map by returning a 1x1 world and
	# logging. Checking the size is what distinguishes the real island from that fallback -
	# trusting the call would put the player in a one-tile cell and call it a level.
	var world := World.from_ascii(_rows, str(payload["id"]))
	if world.width < 2 or world.height < 2:
		push_error("the world rows in %s are malformed" % WORLD_PATH)
		return

	sim = Sim.new(world)
	var quest_text: String = FileAccess.get_file_as_string(QUEST_PATH)
	if quest_text == "":
		push_error("cannot read %s" % QUEST_PATH)
		return
	sim.director = QuestDirector.new(
		QuestDatabase.from_json(quest_text),
		QuestLog.new(),
	)
	sim.triggers = TriggerMap.from_anchors(_anchors)
	sim.npcs = NpcRoster.act1_roster(world, _anchors)
	sim.dialogue_trees = {}
	for stem in DIALOGUE_STEMS:
		var tree_text: String = FileAccess.get_file_as_string(
			"res://data/dialogue/%s.json" % str(stem)
		)
		if tree_text == "":
			push_error("cannot read dialogue tree %s" % str(stem))
			continue
		sim.dialogue_trees[stem] = DialogueTree.from_json(tree_text)
	sim.director.log.accept(sim.director.quests.find("v01_beacon"))

	_wire_inventory()
	_populate_island()
	_scatter_quest_items()
	_place_guardian()

	_place_player_at_start()
	_camera.position = _player_px()
	_camera.make_current()
	_toast_now("WASD move · J attack · Space dash · E talk · Shift sprint")


## Put the player where Act I begins: on the beacon panel, inside the sanctuary.
func _place_player_at_start() -> void:
	for anchor in _anchors:
		if str(anchor["id"]) == "beacon_panel":
			sim.player.pos = Vector2i(
				(int(anchor["tile_x"]) * 16000) + 8000,
				(int(anchor["tile_y"]) * 16000) + 8000,
			)
			return
	sim.player.pos = Vector2i(55 * 16000 + 8000, 55 * 16000 + 8000)


## Give the sim a bag, so a pickup has somewhere to go.
##
## Without it `_collect_loot` leaves every drop on the ground and reports
## `pickup_blocked_no_inventory` - loot that can be seen and never taken. The item database
## is the same JSON the Python side reads, so an item id that is not there fails here rather
## than silently becoming an empty stack.
func _wire_inventory() -> void:
	var text: String = FileAccess.get_file_as_string(ITEMS_PATH)
	if text == "":
		push_error("cannot read %s" % ITEMS_PATH)
		return
	var items := ItemDatabase.from_json(text, ITEMS_PATH)
	if not items.is_valid():
		push_error("%s is not a usable item database" % ITEMS_PATH)
		return
	sim.inventory = Inventory.new(items, 24)


## Put the island's creatures where `population.gd` says they live.
##
## The seed is fixed so every run is the same island. `populate_with_report` is what makes
## the count visible: an anchor that placed zero creatures where its bestiary asked for two
## has a data or geometry problem, and a game whose island quietly empties is exactly the
## failure this replaces.
func _populate_island() -> void:
	var report: Array = Population.populate_with_report(sim.world, _anchors, 7)
	var spawned: Array = report[0]
	sim.enemies = []
	for enemy in spawned:
		sim.enemies.append(enemy)
	var by_anchor: Dictionary = report[1]
	var total: int = 0
	var summary: Array[String] = []
	for key in by_anchor:
		var count: int = int(by_anchor[key])
		total += count
		summary.append("%s=%d" % [str(key) if str(key) != "" else "wilds", count])
	print("SPAWN|%d|%s" % [total, ",".join(summary)])


## Lay the quest items on the ground at their anchors.
##
## The position is the tile centre of the anchor, which is where the trigger fires too: a
## player who reaches the ruins is already standing on the shard, and the magnet does the
## rest. Placing them one tile off the centre would make the quest look broken on the exact
## tile its own description names.
func _scatter_quest_items() -> void:
	var placed: int = 0
	for item_id in ITEM_PLACEMENTS:
		var anchor_id: String = str(ITEM_PLACEMENTS[item_id][0])
		var count: int = int(ITEM_PLACEMENTS[item_id][1])
		for anchor in _anchors:
			if str(anchor["id"]) != anchor_id:
				continue
			var pos := Vector2i(
				(int(anchor["tile_x"]) * 16000) + 8000,
				(int(anchor["tile_y"]) * 16000) + 8000,
			)
			# One `drop_item` per unit, each with its own magnet: a single pickup of count 3
			# would satisfy the objective in one walk, and the quest asks for three things
			# to find.
			for _i in range(count):
				sim.drop_item(str(item_id), 1, pos)
				placed += 1
			break
	print("PICKUPS|%d" % placed)


## Put the Forest Guardian in its arena.
##
## The renderer had been drawing `sim.boss` since the scene was written - a telegraph ring,
## a body, a death - and **nothing ever created one**. Drawn code behind a null field is
## invisible in a screenshot and silent in a test that never plays to the arena, so the beta
## shipped an arena with a ring on the ground and no guardian in it. `v04_guardian` could
## not close from play because there was nothing to defeat.
##
## `body_id = 99` is not decoration: `0` is the player, and `MeleeAttack.already_hit` is
## keyed by body id, so a boss sharing the player's id takes exactly one hit per life.
func _place_guardian() -> void:
	var arena: Dictionary = {}
	for anchor in _anchors:
		if str(anchor["id"]) == "guardian_arena":
			arena = anchor
			break
	if arena.is_empty():
		push_error("the act needs a guardian_arena anchor")
		return
	var centre := Vector2i(
		(int(arena["tile_x"]) * 16000) + 8000,
		(int(arena["tile_y"]) * 16000) + 8000,
	)
	var vitals := Vitals.new(GUARDIAN_HEALTH, 1000, 0)
	var body := Combatant.new("boss_forest_guardian", vitals, centre, 8000, GUARDIAN_BODY_ID)
	sim.boss = BossFight.new(body, centre)
	sim.boss.begin()
	print("GUARDIAN|", centre, "|hp=", GUARDIAN_HEALTH, "|body_id=", GUARDIAN_BODY_ID)


func _physics_process(delta: float) -> void:
	if sim == null:
		return
	_elapsed += delta
	if _toast_ticks > 0:
		_toast_ticks -= 1

	# An open conversation pauses the world. Walking away mid-sentence would also walk out
	# of the trigger that opened it, and the quest would never see the `talked_to`.
	if sim.dialogue != null:
		_poll_dialogue()
		_camera.position = _player_px()
		queue_redraw()
		_update_hud()
		return

	_accumulator += delta
	var guard: int = 0
	while _accumulator >= 1.0 / float(TICK_RATE) and guard < 4:
		_accumulator -= 1.0 / float(TICK_RATE)
		guard += 1
		_step_sim()

	_camera.position = _camera.position.lerp(_player_px(), 0.3)
	queue_redraw()
	_update_hud()


func _step_sim() -> void:
	var intent := Intent.new(
		_move_axis("move_right", "move_left"),
		_move_axis("move_down", "move_up"),
		_actions_this_tick(),
	)
	var events: Array = sim.step(intent)
	for event in events:
		_react(str(event))
	if sim.dialogue != null:
		_advance_dialogue_text()


func _actions_this_tick() -> Array:
	var actions: Array = []
	if Input.is_action_pressed("attack"):
		actions.append("attack")
	if Input.is_action_pressed("dash"):
		actions.append("dash")
	if Input.is_action_pressed("sprint"):
		actions.append("sprint")
	if Input.is_action_just_pressed("interact"):
		actions.append("interact")
	return actions


func _move_axis(positive: String, negative: String) -> int:
	var value: int = 0
	if Input.is_action_pressed(positive):
		value += 1
	if Input.is_action_pressed(negative):
		value -= 1
	return value


## Turn an event into something a player can see. Events are data; this is the only place
## the game decides which of them are worth a line of text.
func _react(event: String) -> void:
	if event.begins_with("quest_completed_"):
		_toast_now("QUEST COMPLETE — " + event.substr("quest_completed_".length()))
	elif event.begins_with("reached_"):
		_toast_now(event.substr("reached_".length()).replace("_", " "))
	elif event == "talked_to" or event.begins_with("talked_to_"):
		_toast_now("talking…")
	elif event == "boss_defeated":
		_toast_now("THE GUARDIAN YIELDS")
	elif event == "boss_phase_two":
		_toast_now("the Guardian digs in")
	elif event == "player_damaged":
		pass
	elif event == "player_died":
		_toast_now("YOU DIED — press R")


func _toast_now(text: String) -> void:
	_toast = text
	_toast_ticks = 180


# -- dialogue -----------------------------------------------------------------


func _poll_dialogue() -> void:
	if sim.dialogue == null:
		return
	if Input.is_action_just_pressed("interact"):
		var choices: Array = sim.dialogue.visible_choices()
		if not choices.is_empty():
			# A choice cannot be `advance`d past, so without taking one the Act's ending is
			# unreachable. The first branch is the default; number keys pick another.
			sim.dialogue.choose(choices[0]["id"])
			_advance_dialogue_text()
			return
		sim.dialogue.advance()
		if sim.dialogue.finished:
			_close_dialogue()
		else:
			_advance_dialogue_text()
		return
	# Number keys pick a branch explicitly, so a player who wants "keep the map" can say so.
	for index in range(3):
		if Input.is_action_just_pressed("choice_%d" % (index + 1)):
			var listed: Array = sim.dialogue.visible_choices()
			if index < listed.size():
				sim.dialogue.choose(listed[index]["id"])
				_advance_dialogue_text()
			return


func _advance_dialogue_text() -> void:
	if sim.dialogue == null:
		_dialogue_text = ""
		return
	var line: Dictionary = sim.dialogue.current_line()
	if line.is_empty():
		_dialogue_text = ""
		return
	_dialogue_speaker = str(line["speaker"])
	# `text_key` is a key, not a sentence: the localisation table does not exist yet, so the
	# key is shown with its underscores opened out. It is readable, and it is honest — a made
	# up line here would be the first place the game and the data disagreed.
	_dialogue_text = str(line["text_key"]).replace("_", " ")
	var choices: Array = sim.dialogue.visible_choices()
	if not choices.is_empty():
		var labels: Array = []
		for index in range(choices.size()):
			labels.append("[%d] %s" % [
				index + 1, str(choices[index]["id"]).replace("_", " "),
			])
		_dialogue_text += "\n" + "   ".join(labels)


func _close_dialogue() -> void:
	_dialogue_text = ""
	_dialogue_speaker = ""
	# The next `step` reports the finished conversation to the director exactly once and
	# clears these itself; doing it here would double-report it.
	sim.dialogue = null
	sim.talking_to = ""


# -- drawing ------------------------------------------------------------------


func _player_px() -> Vector2:
	return Vector2(sim.player.pos.x, sim.player.pos.y) / float(MILLI)


func _draw() -> void:
	if sim == null:
		return
	_draw_tiles()
	_draw_zones()
	_draw_boss_telegraph()
	_draw_pickups()
	_draw_enemies()
	_draw_npcs()
	_draw_swing()
	_draw_player()


func _visible() -> Rect2i:
	var focus := _player_px()
	var half: Vector2 = get_viewport_rect().size / 2.0 / float(TILE_PX)
	var centre := Vector2i(int(focus.x / float(TILE_PX)), int(focus.y / float(TILE_PX)))
	return Rect2i(
		Vector2i(centre.x - int(half.x) - 2, centre.y - int(half.y) - 2),
		Vector2i(int(half.x) * 2 + 5, int(half.y) * 2 + 5),
	)


## Only the tiles on screen. Without this the island would issue 10 000 `draw_rect` calls
## every frame.
func _draw_tiles() -> void:
	var view := _visible()
	for ty in range(view.position.y, view.end.y):
		if ty < 0 or ty >= _rows.size():
			continue
		var row: String = str(_rows[ty])
		for tx in range(view.position.x, view.end.x):
			if tx < 0 or tx >= row.length():
				continue
			var ch: String = row[tx]
			var color: Color = C_GRASS
			if ch == "T":
				color = C_TREE
			elif ch == "#":
				color = C_ROCK
			elif ch == "~":
				color = C_WATER
			elif ch == "R":
				color = C_ROAD
			draw_rect(Rect2(tx * TILE_PX, ty * TILE_PX, TILE_PX, TILE_PX), color, true)


## Trigger zones as thin rings — a circle, because `TriggerZone` tests a circle. A box here
## would teach the player a rule the game does not have.
func _draw_zones() -> void:
	for anchor in _anchors:
		var centre := Vector2(
			(float(anchor["tile_x"]) + 0.5) * float(TILE_PX),
			(float(anchor["tile_y"]) + 0.5) * float(TILE_PX),
		)
		draw_arc(centre, float(anchor["radius"]) * float(TILE_PX), 0.0, TAU, 40,
				Color(0.85, 0.75, 0.45, 0.28), 1.5, true)


## The boss's warning, drawn where it will land. A telegraph the player cannot see is not a
## telegraph: it is damage with a delay.
func _draw_boss_telegraph() -> void:
	if sim.boss == null or not sim.boss.telegraphing:
		return
	var centre := Vector2(sim.boss.arena_center.x, sim.boss.arena_center.y) / float(MILLI)
	var radius: float = float(TILE_PX) * 2.5
	if sim.boss.active_pattern == "slam":
		radius = float(TILE_PX) * 4.0
	elif sim.boss.active_pattern == "thorn_line":
		radius = float(TILE_PX) * 6.0
	draw_circle(centre, radius, C_TELEGRAPH)


## Items on the ground, drawn as small diamonds.
##
## Loot the player cannot see is loot the player does not know to walk over, and the shards
## are the only reason `v02_shards` can be finished at all.
func _draw_pickups() -> void:
	for pickup in sim.pickups:
		var pos: Vector2i = pickup["pos"]
		var centre := Vector2(pos.x, pos.y) / float(MILLI)
		var half: float = 4.0
		draw_colored_polygon(
			PackedVector2Array([
				centre + Vector2(0, -half),
				centre + Vector2(half, 0),
				centre + Vector2(0, half),
				centre + Vector2(-half, 0),
			]),
			C_PICKUP
		)


## Every living creature, coloured by profile.
##
## The colour is the *only* thing that distinguishes a wolf from a slime at a glance, and a
## fight whose enemy type cannot be read is a fight the player cannot plan. Telegraphs get a
## red ring, drawn where the swing will land.
func _draw_enemies() -> void:
	for enemy in sim.enemies:
		if not enemy.vitals.alive:
			continue
		var centre := Vector2(enemy.body_pos.x, enemy.body_pos.y) / float(MILLI)
		var tint: Color = C_SLIME
		if enemy.enemy_profile.id == "wolf":
			tint = C_WOLF
		elif enemy.enemy_profile.id == "treant":
			tint = C_TREANT
		var radius: float = 5.0
		if enemy.enemy_profile.id == "treant":
			radius = 7.0
		draw_circle(centre, radius, tint)
		# Two dark marks read as eyes from a distance; a plain dot reads as scenery.
		draw_circle(centre + Vector2(-2, -2), 1.2, Color(0.05, 0.05, 0.08))
		draw_circle(centre + Vector2(2, -2), 1.2, Color(0.05, 0.05, 0.08))
		if enemy.telegraphing:
			draw_arc(centre, radius + 4.0, 0.0, TAU, 20, Color(1.0, 0.3, 0.3, 0.9), 2.0, true)
		# A thin health bar above the body: the player needs to know whether to keep going.
		var ratio: float = float(enemy.vitals.health) / float(max(1, enemy.vitals.max_health))
		draw_rect(Rect2(centre + Vector2(-8, -radius - 6), Vector2(16, 2)), Color(0.1, 0.1, 0.12))
		draw_rect(Rect2(centre + Vector2(-8, -radius - 6), Vector2(16 * ratio, 2)), Color(0.9, 0.35, 0.4))


func _draw_npcs() -> void:
	for npc in sim.npcs.npcs.values():
		var centre := Vector2(npc.pos.x, npc.pos.y) / float(MILLI)
		draw_circle(centre, 6.0, C_NPC)
		draw_circle(centre, 3.0, Color(0.2, 0.15, 0.1))
	if sim.boss != null and not sim.boss.defeated:
		var body := Vector2(sim.boss.body.pos.x, sim.boss.body.pos.y) / float(MILLI)
		draw_circle(body, 14.0, C_BOSS)
		draw_arc(body, 18.0, 0.0, TAU, 28, Color(1.0, 0.8, 0.9, 0.6), 2.0, true)


## The swing, drawn as the arc `MeleeAttack` actually tests. A rectangle here would show a
## hitbox the game does not use.
func _draw_swing() -> void:
	if not sim.has_swing:
		return
	var player := _player_px()
	var facing := Vector2(sim.player.facing.x, sim.player.facing.y)
	if facing == Vector2.ZERO:
		facing = Vector2(0, 1)
	var angle: float = facing.angle()
	draw_arc(player, 20.0, angle - 0.8, angle + 0.8, 16, C_SWING, 3.0, true)


func _draw_player() -> void:
	var player := _player_px()
	# Dashing makes the player briefly translucent: i-frames are a state the player must be
	# able to feel, not just a number in `vitals`.
	var tint: Color = C_PLAYER
	if sim.player.is_dashing():
		tint = Color(C_PLAYER.r, C_PLAYER.g, C_PLAYER.b, 0.45)
	draw_circle(player, 7.0, tint)
	draw_line(
		player,
		player + Vector2(sim.player.facing.x, sim.player.facing.y) * 12.0,
		Color(0.05, 0.1, 0.15),
		2.0,
	)


# -- hud ----------------------------------------------------------------------


func _update_hud() -> void:
	var progress: Dictionary = sim.director.log.objective_progress
	var active: Array = sim.director.log.active
	var lines: Array = []
	if active.is_empty():
		lines.append("Act I complete" if sim.director.log.has_flag("act1_complete") else "No quest")
	for quest_id in active:
		var quest: Dictionary = sim.director.quests.find(str(quest_id))
		lines.append(str(quest.get("title_key", quest_id)).replace("_", " "))
		for objective in quest.get("objectives", []):
			var key: String = "%s::%s" % [quest_id, objective["id"]]
			lines.append("  %s  %d/%d" % [
				str(objective["id"]).replace("_", " "),
				int(progress.get(key, 0)),
				int(objective["amount"]),
			])
	_hud.set_state(
		sim.vitals.health,
		sim.vitals.max_health,
		sim.vitals.stamina,
		sim.vitals.max_stamina,
		"\n".join(lines),
		_toast if _toast_ticks > 0 else "",
		_dialogue_speaker,
		_dialogue_text,
		int(Engine.get_frames_per_second()),
		_bag_summary(),
	)


## The items worth naming, with counts. Shards and the map fragment get their own line
## because they are quest progress; everything else is summed under "loot".
func _bag_summary() -> String:
	if sim.inventory == null:
		return ""
	var lines: Array[String] = []
	for item_id in ["shard_woods", "shard_ruins", "shard_river", "map_fragment_mira"]:
		var count: int = sim.inventory.count_of(str(item_id))
		if count > 0:
			lines.append("%s  x%d" % [str(item_id).replace("_", " "), count])
	var other: int = 0
	for stack in sim.inventory.stacks:
		if stack == null:
			continue
		var item_id: String = str(stack["item_id"])
		if item_id in ["shard_woods", "shard_ruins", "shard_river", "map_fragment_mira"]:
			continue
		other += int(stack["count"])
	if other > 0:
		lines.append("loot  x%d" % other)
	return "\n".join(lines)
