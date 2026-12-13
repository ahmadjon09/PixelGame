## A validated, read-only collection of quests keyed by id, ported from `QuestDatabase`
## in `tools/aether_sim/content.py`.
##
## Cross-references are checked **at load**, not at completion. A `next_quest` that names a
## quest nobody wrote is a content bug that would otherwise surface as a story that stops
## after the player has already spent twenty minutes on it.
class_name QuestDatabase
extends RefCounted

var quests: Dictionary

var _valid: bool = true


func _init() -> void:
	quests = {}


func is_valid() -> bool:
	return _valid


## Look a quest up, or report the miss.
##
## Named `find`, not `get`, for the reason recorded in `item_database.gd`: `Object.get()`
## already exists and Godot refuses a same-named override with a different signature.
func find(quest_id: String) -> Dictionary:
	if not quests.has(quest_id):
		push_error("unknown quest id '%s'" % quest_id)
		return {}
	return quests[quest_id]


func has(quest_id: String) -> bool:
	return quests.has(quest_id)


func size() -> int:
	return quests.size()


## Every quest id, in the order the content file listed them.
func ids() -> Array:
	return quests.keys()


## Build a database from a list of raw dictionaries, validating every one.
static func from_list(raw_quests: Array) -> QuestDatabase:
	var db := QuestDatabase.new()
	for raw in raw_quests:
		var quest := QuestData.quest_from_dict(raw)
		if quest.is_empty():
			db._valid = false
			return db
		if db.quests.has(quest["id"]):
			push_error("duplicate quest id '%s'" % quest["id"])
			db._valid = false
			return db
		db.quests[quest["id"]] = quest
	if db.quests.is_empty():
		push_error("quest database is empty")
		db._valid = false
		return db
	# Cross-reference validation: a dangling next_quest is a design bug, and a self-loop is
	# a quest that can never be followed by anything.
	for quest_id in db.quests:
		var quest: Dictionary = db.quests[quest_id]
		var next_quest: String = quest["next_quest"]
		if next_quest == "":
			continue
		if not db.quests.has(next_quest):
			push_error("quest '%s' points to unknown next_quest '%s'" % [quest_id, next_quest])
			db._valid = false
			return db
		if next_quest == quest_id:
			push_error("quest '%s' points to itself" % quest_id)
			db._valid = false
			return db
	return db


## Build a database from the text of a content file.
##
## The envelope is `{"schema_version": 1, "quests": [...]}`, the same one the Python loader
## checks.
static func from_json(text: String, label: String = "quests.json") -> QuestDatabase:
	var parsed: Variant = JSON.parse_string(text)
	if parsed == null:
		push_error("%s is not valid JSON" % label)
		var broken := QuestDatabase.new()
		broken._valid = false
		return broken
	if typeof(parsed) != TYPE_DICTIONARY:
		push_error("%s must contain a JSON object" % label)
		var broken2 := QuestDatabase.new()
		broken2._valid = false
		return broken2
	var payload: Dictionary = parsed
	if not payload.has("quests"):
		push_error("%s has no 'quests' key" % label)
		var broken3 := QuestDatabase.new()
		broken3._valid = false
		return broken3
	return from_list(payload["quests"])


## Every `collect`/`deliver` target must be a real item id.
##
## Catches the classic content bug: a quest asks for an item that was renamed, and the
## player can never finish it. Kept separate from `from_list` because it needs the item
## database, and the quest file does not know about items.
func validate_item_references(items: ItemDatabase) -> bool:
	for quest_id in quests:
		var quest: Dictionary = quests[quest_id]
		for objective in quest["objectives"]:
			var kind: String = objective["kind"]
			if kind != "collect" and kind != "deliver":
				continue
			var target: String = objective["target"]
			if not items.has(target):
				push_error(
					"quest '%s' objective '%s' targets unknown item '%s'"
					% [quest_id, objective["id"], target]
				)
				return false
	return true


func to_dict() -> Dictionary:
	var out: Dictionary = {}
	for quest_id in quests:
		out[quest_id] = QuestData.quest_to_dict(quests[quest_id])
	return out
