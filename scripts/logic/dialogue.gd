## Dialogue content: choices and lines, ported from `Choice` and `Line` in
## `tools/aether_sim/dialogue.py`.
##
## Two classes in Python, one file here, because GDScript allows a single `class_name` per
## file (`quest_data.gd` has the same shape for objectives). A choice and a line are both
## **dictionaries** with the Python field names.
##
## The rules the Python module's docstring states, and which the validation below enforces:
##
## * a line can be shown once, always, or only until a flag is set
## * a choice is only offered when its condition passes - never shown-then-denied
## * consequences are flags, not hidden side effects
class_name DialogueLine
extends RefCounted

## How many times a line may be shown.
const REPEAT_MODES: Array[String] = ["once", "repeat", "until_flag"]

## Fields a choice must carry.
const CHOICE_REQUIRED: Array[String] = ["id", "text_key", "goto"]
## Fields a line must carry.
const LINE_REQUIRED: Array[String] = ["id", "speaker", "text_key"]


## Build a choice dictionary, or an empty one plus a logged reason.
##
## `requires` and `sets_flags` are always present in the result, as arrays, so a caller
## never has to ask whether the field was omitted in the content file.
static func choice_from_dict(raw: Dictionary) -> Dictionary:
	for field in CHOICE_REQUIRED:
		if not raw.has(field):
			push_error("choice is missing field '%s'" % field)
			return {}
	var choice_id: String = str(raw["id"])
	if not QuestData._is_valid_id(choice_id):
		push_error("choice id '%s' must be lowercase a-z, 0-9 and underscore" % choice_id)
		return {}
	var goto: String = str(raw["goto"])
	if goto == "":
		push_error("choice '%s' must go somewhere" % choice_id)
		return {}
	var requires: Array = []
	if raw.has("requires"):
		for flag in raw["requires"]:
			requires.append(str(flag))
	var sets_flags: Array = []
	if raw.has("sets_flags"):
		for flag in raw["sets_flags"]:
			sets_flags.append(str(flag))
	return {
		"id": choice_id,
		"text_key": str(raw["text_key"]),
		"goto": goto,
		"requires": requires,
		"sets_flags": sets_flags,
	}


## Build a line dictionary, or an empty one plus a logged reason.
##
## A line may branch with `choices` or continue with `next_line`, never both: two ways to
## choose where to go next is a content bug with no right answer at runtime.
static func line_from_dict(raw: Dictionary) -> Dictionary:
	for field in LINE_REQUIRED:
		if not raw.has(field):
			push_error("line is missing field '%s'" % field)
			return {}
	var line_id: String = str(raw["id"])
	if not QuestData._is_valid_id(line_id):
		push_error("line id '%s' must be lowercase a-z, 0-9 and underscore" % line_id)
		return {}
	var speaker: String = str(raw["speaker"])
	if speaker == "":
		push_error("line '%s' needs a speaker" % line_id)
		return {}
	var repeat: String = "repeat"
	if raw.has("repeat"):
		repeat = str(raw["repeat"])
	if not REPEAT_MODES.has(repeat):
		push_error("line '%s' has unknown repeat mode '%s'" % [line_id, repeat])
		return {}

	var choices: Array = []
	if raw.has("choices"):
		var raw_choices: Array = raw["choices"]
		for entry in raw_choices:
			var choice := choice_from_dict(entry)
			if choice.is_empty():
				return {}
			choices.append(choice)
	var next_line: String = ""
	if raw.has("next_line"):
		next_line = str(raw["next_line"])
	if not choices.is_empty() and next_line != "":
		push_error("line '%s' cannot have both choices and a next_line" % line_id)
		return {}

	var requires: Array = []
	if raw.has("requires"):
		for flag in raw["requires"]:
			requires.append(str(flag))
	var sets_flags: Array = []
	if raw.has("sets_flags"):
		for flag in raw["sets_flags"]:
			sets_flags.append(str(flag))
	return {
		"id": line_id,
		"speaker": speaker,
		"text_key": str(raw["text_key"]),
		"next_line": next_line,
		"choices": choices,
		"requires": requires,
		"repeat": repeat,
		"sets_flags": sets_flags,
	}


## The choice in `line` with this id, or an empty dictionary.
static func find_choice(line: Dictionary, choice_id: String) -> Dictionary:
	for choice in line["choices"]:
		if choice["id"] == choice_id:
			return choice
	return {}


static func line_to_dict(line: Dictionary) -> Dictionary:
	var choices: Array = []
	for choice in line["choices"]:
		choices.append(choice_to_dict(choice))
	return {
		"id": line["id"],
		"speaker": line["speaker"],
		"text_key": line["text_key"],
		"next_line": line["next_line"],
		"choices": choices,
		"requires": line["requires"].duplicate(),
		"repeat": line["repeat"],
		"sets_flags": line["sets_flags"].duplicate(),
	}


static func choice_to_dict(choice: Dictionary) -> Dictionary:
	return {
		"id": choice["id"],
		"text_key": choice["text_key"],
		"goto": choice["goto"],
		"requires": choice["requires"].duplicate(),
		"sets_flags": choice["sets_flags"].duplicate(),
	}
