## A validated, read-only collection of items keyed by id.
##
## Ported from `ItemDatabase` in `tools/aether_sim/content.py`. Two rules that matter:
##
## * **Duplicate ids are an error.** Two items with the same id would make `get` return
##   whichever loaded last, and which one that is depends on file order.
## * **An empty database is an error.** A save that loads zero items is a broken content
##   path, and silently accepting it turns "the file moved" into "every drop is unknown".
class_name ItemDatabase
extends RefCounted

var items: Dictionary

var _valid: bool = true


func _init() -> void:
	items = {}


func is_valid() -> bool:
	return _valid


## Look an item up, or report the miss.
##
## Named `find`, not `get`: `Object.get()` already exists on every GDScript object with a
## different signature (`get(StringName) -> Variant`), and Godot refuses to compile a
## `get(String) -> ItemData` override - it reports "The function signature doesn't match
## the parent" and treats the shadowing warning as an error. This is the same class of
## defect as B-01's `var profile` / `func profile`: a name that is free in Python and
## taken in GDScript. The engine found both; `gdlint` found neither.
##
## Python raises `ContentError`; GDScript has no exceptions, so this logs and returns
## `null`. Every caller in this project checks for null, and `tests/test_loot_parity.py`
## asserts the refusal happened rather than trusting a caller to remember.
func find(item_id: String) -> ItemData:
	if not items.has(item_id):
		push_error("unknown item id '%s'" % item_id)
		return null
	return items[item_id]


func has(item_id: String) -> bool:
	return items.has(item_id)


func size() -> int:
	return items.size()


## Build a database from a list of raw dictionaries, validating every one.
##
## The list arrives as an `Array` of `Dictionary` - that is what `JSON.parse_string`
## produces for a JSON array, so the shape is the same on both sides.
static func from_list(raw_items: Array) -> ItemDatabase:
	var db := ItemDatabase.new()
	for raw in raw_items:
		var item := ItemData.from_dict_new(raw)
		if not item.is_valid():
			db._valid = false
			return db
		if db.items.has(item.id):
			push_error("duplicate item id '%s'" % item.id)
			db._valid = false
			return db
		db.items[item.id] = item
	if db.items.is_empty():
		push_error("item database is empty")
		db._valid = false
	return db


## Build a database from the text of a content file.
##
## The envelope is `{"schema_version": 1, "items": [...]}`, the same one the Python loader
## checks. A malformed envelope is a content bug, so it is refused rather than skipped.
static func from_json(text: String, label: String = "items.json") -> ItemDatabase:
	var parsed: Variant = JSON.parse_string(text)
	if parsed == null:
		push_error("%s is not valid JSON" % label)
		var broken := ItemDatabase.new()
		broken._valid = false
		return broken
	if typeof(parsed) != TYPE_DICTIONARY:
		push_error("%s must contain a JSON object" % label)
		var broken2 := ItemDatabase.new()
		broken2._valid = false
		return broken2
	var payload: Dictionary = parsed
	if not payload.has("items"):
		push_error("%s has no 'items' key" % label)
		var broken3 := ItemDatabase.new()
		broken3._valid = false
		return broken3
	return from_list(payload["items"])


func to_dict() -> Dictionary:
	var out: Dictionary = {}
	for item_id in items:
		out[item_id] = items[item_id].to_dict()
	return out
