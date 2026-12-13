## Quest progress, ported from `QuestLog` in `tools/aether_sim/state.py`.
##
## The load-bearing rule in this class is the **double-grant guard**: `complete` refuses to
## run twice for the same quest. Without it, a UI that fires the completion callback twice -
## or a player who finds the dialogue retrigger - collects the reward again. In Python this
## is an exception; GDScript has none, so `complete` returns an empty array and logs.
##
## Progress is also **clamped** to the objective's requirement, so a `collect 3` objective
## finished by picking up five shards does not bank two for the quest after it.
class_name QuestLog
extends RefCounted

## Quest ids in acceptance order.
var active: Array
## Quest ids in completion order.
var completed: Array
## `{"quest_id::objective_id": count}` - the flattened key keeps this JSON- and
## Dictionary-friendly, which a tuple key would not be.
var objective_progress: Dictionary
## Story/world flags set by completing quests.
var flags: Dictionary
## Quest ids whose rewards were already granted. The double-grant guard.
var granted_rewards: Dictionary


func _init() -> void:
	active = []
	completed = []
	objective_progress = {}
	flags = {}
	granted_rewards = {}


## The key an objective's progress is stored under. One function, so the write in
## `progress_objective` and the read in `is_complete` cannot disagree.
static func _progress_key(quest_id: String, objective_id: String) -> String:
	return "%s::%s" % [quest_id, objective_id]


# -- lifecycle ---------------------------------------------------------------


## Start a quest. Accepting an already-visible quest is a no-op, not an error: the
## director accepts a chain's next quest every time the previous one completes, and a
## repeat call must not duplicate the entry.
func accept(quest: Dictionary) -> void:
	var quest_id: String = quest["id"]
	if active.has(quest_id) or completed.has(quest_id):
		return
	active.append(quest_id)


## Record progress on one objective.
##
## Returns `true` when the quest is now complete. Logs and returns `false` when the quest
## is not active or the objective is unknown - both are caller bugs, but the director feeds
## events in bulk and must not abort a whole tick for one.
func progress_objective(quest: Dictionary, objective_id: String, amount: int = 1) -> bool:
	var quest_id: String = quest["id"]
	if not active.has(quest_id):
		push_error("quest '%s' is not active" % quest_id)
		return false
	var objective := QuestData.find_objective(quest, objective_id)
	if objective.is_empty():
		push_error("quest '%s' has no objective '%s'" % [quest_id, objective_id])
		return false
	if amount < 1:
		push_error("progress amount must be positive")
		return false
	var key := _progress_key(quest_id, objective_id)
	var current: int = int(objective_progress.get(key, 0))
	var required: int = int(objective["amount"])
	# Clamp to the requirement so overflow cannot be banked.
	objective_progress[key] = mini(current + amount, required)
	return is_complete(quest)


## True when every objective has met its requirement.
func is_complete(quest: Dictionary) -> bool:
	for objective in quest["objectives"]:
		var key := _progress_key(quest["id"], objective["id"])
		if int(objective_progress.get(key, 0)) < int(objective["amount"]):
			return false
	return true


## Finish a quest exactly once and return the flags it set.
##
## Returns an empty array on refusal. Four separate refusals, kept separate because they
## mean different things to a caller reading the log: rewards already granted (a bug
## upstream), already completed (a duplicate call), not active (a race with the director),
## and objectives not finished (data the UI did not update).
func complete(quest: Dictionary) -> Array:
	var quest_id: String = quest["id"]
	if granted_rewards.has(quest_id):
		push_error("rewards for quest '%s' were already granted" % quest_id)
		return []
	if completed.has(quest_id):
		push_error("quest '%s' is already completed" % quest_id)
		return []
	if not active.has(quest_id):
		push_error("quest '%s' is not active" % quest_id)
		return []
	if not is_complete(quest):
		push_error("quest '%s' objectives are not finished" % quest_id)
		return []

	active.erase(quest_id)
	completed.append(quest_id)
	granted_rewards[quest_id] = true
	var set_flags: Array = []
	for flag in quest["sets_flags"]:
		flags[flag] = true
		set_flags.append(flag)
	return set_flags


func has_flag(flag: String) -> bool:
	return flags.has(flag)


func is_active(quest_id: String) -> bool:
	return active.has(quest_id)


# -- serialisation -----------------------------------------------------------


## The dictionary a save stores.
##
## `objective_progress` is emitted **sorted by key** and the two id lists keep their order.
## Sorted keys matter because a Dictionary in GDScript preserves insertion order, and
## insertion order here is whichever objective happened to advance first - not reproducible
## across a replay, which would make two identical saves compare unequal.
func to_dict() -> Dictionary:
	var sorted_progress: Dictionary = {}
	var keys: Array = objective_progress.keys()
	keys.sort()
	for key in keys:
		sorted_progress[key] = objective_progress[key]
	var sorted_flags: Array = flags.keys()
	sorted_flags.sort()
	var sorted_granted: Array = granted_rewards.keys()
	sorted_granted.sort()
	return {
		"active": active.duplicate(),
		"completed": completed.duplicate(),
		"objective_progress": sorted_progress,
		"flags": sorted_flags,
		"granted_rewards": sorted_granted,
	}


static func from_dict(raw: Dictionary) -> QuestLog:
	var log := QuestLog.new()
	if raw.has("active"):
		for entry in raw["active"]:
			log.active.append(str(entry))
	if raw.has("completed"):
		for entry in raw["completed"]:
			log.completed.append(str(entry))
	if raw.has("objective_progress"):
		var progress: Dictionary = raw["objective_progress"]
		for key in progress:
			log.objective_progress[str(key)] = int(progress[key])
	if raw.has("flags"):
		for entry in raw["flags"]:
			log.flags[str(entry)] = true
	if raw.has("granted_rewards"):
		for entry in raw["granted_rewards"]:
			log.granted_rewards[str(entry)] = true
	return log


## Walk a linear chain of quests, satisfying each objective fully.
##
## Used by tests and the headless smoke run. It refuses to skip: a chain that cannot be
## walked in order is a content bug, not a test bug, so a quest that is not in the database
## stops the walk with a logged error.
func run_chain(quests: QuestDatabase, quest_ids: Array) -> void:
	for quest_id in quest_ids:
		var quest := quests.find(quest_id)
		if quest.is_empty():
			return
		accept(quest)
		for objective in quest["objectives"]:
			progress_objective(quest, objective["id"], int(objective["amount"]))
		complete(quest)
