## A single item definition, ported from `ItemData` in `tools/aether_sim/content.py`.
##
## `id` is the only thing code references. Names and descriptions are *keys* into a
## translation table, never display text: a save file that stored "Memory Potion" would
## break the day the game is translated, and the same string is what the UI looks up.
##
## One class per file, which is why this is separate from `item_database.gd`.
class_name ItemData
extends RefCounted

## Allowed item categories. Keeps UI grouping and save data predictable.
const ITEM_TYPES: Array[String] = [
	"potion", "shard", "food", "key", "weapon", "material", "cosmetic",
]

var id: String
var name_key: String
var type: String
var description_key: String
var value: int
var stack_max: int
var icon: String

var _valid: bool = true


func _init(
		p_id: String = "",
		p_name_key: String = "",
		p_type: String = "",
		p_description_key: String = "",
		p_value: int = 0,
		p_stack_max: int = 1,
		p_icon: String = ""
) -> void:
	id = p_id
	name_key = p_name_key
	type = p_type
	description_key = p_description_key
	value = p_value
	stack_max = p_stack_max
	icon = p_icon
	# Validation runs only when the caller supplied something. `from_dict` builds an
	# empty instance and fills it in, which is the normal path for content loading; an
	# empty `ItemData.new()` is a deliberate blank, not an error.
	if p_id != "" or p_name_key != "" or p_type != "":
		_validate()


func _validate() -> void:
	if id == "":
		push_error("item needs an id")
		_valid = false
	if name_key == "":
		push_error("item '%s' needs a name_key" % id)
		_valid = false
	if not ITEM_TYPES.has(type):
		push_error("item '%s' has unknown type '%s'" % [id, type])
		_valid = false
	if value < 0:
		push_error("item '%s' has negative value" % id)
		_valid = false
	if stack_max < 1:
		push_error("item '%s' must stack at least once" % id)
		_valid = false


func is_valid() -> bool:
	return _valid


## Read a validated item from a JSON dictionary.
##
## Refuses a missing required field rather than substituting a default: a content file
## with a typo must fail at load, not produce an item with an empty name that nobody
## notices until it is drawn.
func from_dict(raw: Dictionary) -> void:
	for required in ["id", "name_key", "type"]:
		if not raw.has(required):
			push_error("item is missing field '%s'" % required)
			_valid = false
			return
	id = str(raw["id"])
	name_key = str(raw["name_key"])
	type = str(raw["type"])
	description_key = ""
	if raw.has("description_key"):
		description_key = str(raw["description_key"])
	value = 0
	if raw.has("value"):
		value = int(raw["value"])
	stack_max = 1
	if raw.has("stack_max"):
		stack_max = int(raw["stack_max"])
	icon = ""
	if raw.has("icon"):
		icon = str(raw["icon"])
	_validate()


static func from_dict_new(raw: Dictionary) -> ItemData:
	var item := ItemData.new()
	item.from_dict(raw)
	return item


func to_dict() -> Dictionary:
	return {
		"id": id,
		"name_key": name_key,
		"type": type,
		"description_key": description_key,
		"value": value,
		"stack_max": stack_max,
		"icon": icon,
	}
