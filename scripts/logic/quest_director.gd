## Simulation events to quest progress, ported from `QuestDirector` in
## `tools/aether_sim/progress.py`.
##
## This is the seam the module was written to close. The boss emits `boss_defeated`,
## `v04_guardian` declares a `defeat` objective targeting `boss_forest_guardian`, and
## without this adapter a player could kill the Forest Guardian and the story would not
## move. Nothing else in the codebase connects the two.
##
## The director is deliberately dumb: it recognises a small set of event names and ignores
## everything else, so the simulation can emit whatever the presentation layer needs without
## every new event needing a quest rule.
class_name QuestDirector
extends RefCounted

## Which objective `kind` each event name satisfies. The simulation and the dialogue runner
## both emit plain strings, so the mapping lives here rather than in their code.
##
## A `const` dictionary of string pairs, so the parity translator sees a literal it can
## rebuild as `_GdDictionary({...})`.
const KINDS: Dictionary = {
	"boss_defeated": "defeat",
	"enemy_died": "defeat",
	"player_reached": "reach",
	"arrived_at": "reach",
	"talked_to": "talk_to",
	"collected": "collect",
	"dialogue_finished": "talk_to",
}

var quests: QuestDatabase
var log: QuestLog
## Event names that could not be mapped onto any active objective, kept for debugging.
var ignored: Array


func _init(p_quests: QuestDatabase = null, p_log: QuestLog = null) -> void:
	quests = p_quests
	log = p_log if p_log != null else QuestLog.new()
	ignored = []


## Apply one tick's events. Returns the quests that completed this tick.
##
## `target` names what the event refers to (`boss_forest_guardian`, `slime`, `beacon_panel`).
## Objectives match on it, so a quest asking for "the guardian" is not satisfied by killing
## a slime. An empty target accepts any event of the right kind, which is what an untargeted
## `reach` objective needs.
##
## `amount` is how many units the event is worth: a `collect` event that picked up three
## shards passes 3, not three calls.
func feed(events: Array, target: String = "", amount: int = 1) -> Array:
	var finished_quests: Array = []
	var unmatched: Array = []
	for event in events:
		if not KINDS.has(event):
			unmatched.append(event)
	if not unmatched.is_empty():
		for event in unmatched:
			ignored.append(event)
	# `active` is copied first: completing a quest removes it, and iterating the live array
	# while `_grant` mutates it would skip the next quest in the list.
	var active_snapshot: Array = log.active.duplicate()
	for quest_id in active_snapshot:
		var quest := quests.find(quest_id)
		if quest.is_empty():
			continue
		for objective in quest["objectives"]:
			if not _matches(objective, events, target):
				continue
			_advance(quest, objective["id"], amount)
		# Completion is checked once, after every matching objective has been advanced -
		# not only for the objective that matched *this* tick. The earlier version relied on
		# the last objective to complete the quest, which holds only while both objectives
		# are satisfied in one tick. A player who walked to the gate on one tick and talked
		# to Saro on the next never finished `v01_beacon`: each objective reached its
		# requirement and nothing ever asked whether the quest was done.
		if log.is_complete(quest) and not log.completed.has(quest_id):
			finished_quests.append(quest_id)
			_grant(quest)
	return finished_quests


## True when one of `events` has the objective's kind and the right target.
func _matches(objective: Dictionary, events: Array, target: String) -> bool:
	var wanted_kind: String = objective["kind"]
	var wanted_target: String = objective["target"]
	for event in events:
		if not KINDS.has(event):
			continue
		var kind: String = KINDS[event]
		if kind != wanted_kind:
			continue
		# An empty target accepts any event of the right kind; a named one must match.
		if wanted_target == "":
			return true
		if target != "" and target == wanted_target:
			return true
	return false


## Advance one objective, tolerating a refusal.
##
## Feeding the same event twice must not raise: the director is called every tick with
## whatever the tick produced, and a duplicate is not a caller error worth stopping for.
func _advance(quest: Dictionary, objective_id: String, amount: int = 1) -> bool:
	return log.progress_objective(quest, objective_id, amount)


## Complete the quest and accept its `next_quest` when present.
func _grant(quest: Dictionary) -> void:
	var set_flags := log.complete(quest)
	if set_flags.is_empty():
		# Refused: already granted, already completed, or not active. Logged by `complete`.
		return
	var next_quest: String = quest["next_quest"]
	if next_quest == "":
		return
	var next_data := quests.find(next_quest)
	if next_data.is_empty():
		return
	log.accept(next_data)
