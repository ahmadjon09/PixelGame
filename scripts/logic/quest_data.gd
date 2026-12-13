## Quest content: objectives and quests, ported from `ObjectiveData` and `QuestData` in
## `tools/aether_sim/content.py`.
##
## Two classes in Python, one file here, because GDScript allows a single `class_name` per
## file and the parity translator cannot follow a nested class (`inventory.gd` already uses
## the same shape for `Stack`). Objectives are **dictionaries** with the Python field names,
## built and checked by `objective_from_dict`; a quest is a dictionary whose `objectives`
## entry is an `Array` of them.
##
## Validation matters more than it looks. A quest whose id is not lowercase snake_case ends
## up as a save-file key and a translation key; an objective with an unknown `kind` can never
## be satisfied, so the quest is unwinnable and nothing says so.
class_name QuestData
extends RefCounted

## The objective kinds the director can map events onto. `progress.gd` maps event strings
## to these; a kind that is not in this list has no event that can ever satisfy it.
const OBJECTIVE_KINDS: Array[String] = [
	"talk_to", "collect", "reach", "defeat", "deliver",
]

## The fields every objective must carry. Named constants rather than inline array literals
## because the parity translator splits a multi-line literal into string segments and cannot
## iterate the result; a `const` is a plain name in both languages.
const OBJECTIVE_REQUIRED: Array[String] = ["id", "kind", "target"]
const QUEST_REQUIRED: Array[String] = ["id", "title_key", "objectives"]


## One entry per character an id may use, because the check removes them one at a time.
const _ID_ALLOWED: Array[String] = [
	"a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m",
	"n", "o", "p", "q", "r", "s", "t", "u", "v", "w", "x", "y", "z",
	"0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "_",
]


## Ids are lowercase snake_case: safe in GDScript, JSON and file names.
##
## Duplicated from `item_data.gd` rather than shared, because this project has one class
## per file and a shared validator would need a class of its own. The two copies are held
## together by `tests/test_quest_parity.py`, which checks both refuse the same ids.
##
## Implemented by *removing* every allowed character and requiring nothing to be left.
## `value[i]` and `for ch in value` are both unavailable to a port: the parity translator
## hands a `String` parameter over as a plain Python `str`, which has no `.length()` and no
## `.unicode_at()`. `replace` and `==` are the operations that survive, so the check is
## built from them. This is the third time that limitation has shaped a port.
static func _is_valid_id(value: String) -> bool:
	if value == "":
		return false
	for ch in _ID_ALLOWED:
		value = value.replace(ch, "")
	return value == ""


## Build an objective dictionary, or return an empty one and report why.
##
## An empty dictionary is the "invalid" sentinel: it has no `id`, which every caller checks.
## `_error_bag` is unused state kept out of the object on purpose - the reason is pushed to
## the engine log immediately, exactly as the other ports do.
static func objective_from_dict(raw: Dictionary) -> Dictionary:
	for field in OBJECTIVE_REQUIRED:
		if not raw.has(field):
			push_error("objective is missing field '%s'" % field)
			return {}
	var objective_id: String = str(raw["id"])
	var kind: String = str(raw["kind"])
	var target: String = str(raw["target"])
	if not _is_valid_id(objective_id):
		push_error("objective id '%s' must be lowercase a-z, 0-9 and underscore" % objective_id)
		return {}
	if not OBJECTIVE_KINDS.has(kind):
		push_error("objective '%s' has unknown kind '%s'" % [objective_id, kind])
		return {}
	if target == "":
		push_error("objective '%s' needs a target" % objective_id)
		return {}
	var amount: int = 1
	if raw.has("amount"):
		amount = int(raw["amount"])
	if amount < 1:
		push_error("objective '%s' needs amount >= 1" % objective_id)
		return {}
	var description_key: String = ""
	if raw.has("description_key"):
		description_key = str(raw["description_key"])
	return {
		"id": objective_id,
		"kind": kind,
		"target": target,
		"amount": amount,
		"description_key": description_key,
	}


## Build a quest dictionary, or return an empty one and report why.
##
## `objectives` is stored as an `Array` of objective dictionaries, in declaration order:
## order is the player's checklist and is never sorted.
static func quest_from_dict(raw: Dictionary) -> Dictionary:
	for field in QUEST_REQUIRED:
		if not raw.has(field):
			push_error("quest is missing field '%s'" % field)
			return {}
	var quest_id: String = str(raw["id"])
	if not _is_valid_id(quest_id):
		push_error("quest id '%s' must be lowercase a-z, 0-9 and underscore" % quest_id)
		return {}
	var title_key: String = str(raw["title_key"])
	if title_key == "":
		push_error("quest '%s' needs a title_key" % quest_id)
		return {}
	var act: int = 1
	if raw.has("act"):
		act = int(raw["act"])
	if act < 1:
		push_error("quest '%s' needs act >= 1" % quest_id)
		return {}

	var raw_objectives: Variant = raw["objectives"]
	if typeof(raw_objectives) != TYPE_ARRAY:
		push_error("quest '%s' needs an objectives array" % quest_id)
		return {}
	if raw_objectives.is_empty():
		push_error("quest '%s' needs at least one objective" % quest_id)
		return {}
	var objectives: Array = []
	var seen: Dictionary = {}
	for entry in raw_objectives:
		var objective := objective_from_dict(entry)
		if objective.is_empty():
			return {}
		if seen.has(objective["id"]):
			push_error("quest '%s' repeats objective id '%s'" % [quest_id, objective["id"]])
			return {}
		seen[objective["id"]] = true
		objectives.append(objective)

	var sets_flags: Array = []
	if raw.has("sets_flags"):
		for flag in raw["sets_flags"]:
			sets_flags.append(str(flag))
	var next_quest: String = ""
	if raw.has("next_quest"):
		next_quest = str(raw["next_quest"])
	var repeatable: bool = false
	if raw.has("repeatable"):
		repeatable = bool(raw["repeatable"])
	return {
		"id": quest_id,
		"title_key": title_key,
		"act": act,
		"objectives": objectives,
		"sets_flags": sets_flags,
		"next_quest": next_quest,
		"repeatable": repeatable,
	}


## The objective in `quest` with this id, or an empty dictionary.
##
## Named `find_objective`, not `find`: `Object` has no `find`, but `ItemDatabase.find` set
## the precedent that a lookup here is spelled out. A quest has few objectives, so the scan
## is the whole implementation.
static func find_objective(quest: Dictionary, objective_id: String) -> Dictionary:
	for objective in quest["objectives"]:
		if objective["id"] == objective_id:
			return objective
	return {}


## The field-for-field form used by parity tests against the Python dataclass.
static func objective_to_dict(objective: Dictionary) -> Dictionary:
	return {
		"id": objective["id"],
		"kind": objective["kind"],
		"target": objective["target"],
		"amount": int(objective["amount"]),
		"description_key": objective["description_key"],
	}


static func quest_to_dict(quest: Dictionary) -> Dictionary:
	var objectives: Array = []
	for objective in quest["objectives"]:
		objectives.append(objective_to_dict(objective))
	return {
		"id": quest["id"],
		"title_key": quest["title_key"],
		"act": int(quest["act"]),
		"objectives": objectives,
		"sets_flags": quest["sets_flags"].duplicate(),
		"next_quest": quest["next_quest"],
		"repeatable": bool(quest["repeatable"]),
	}
