## A dialogue tree and the runner that walks it, ported from `DialogueTree` and
## `DialogueRunner` in `tools/aether_sim/dialogue.py`.
##
## The tree is a `Dictionary` (`{id, npc, entry, lines}`) with `lines` an `Array` of line
## dictionaries; the runner is this class. Two rules from the Python module carry all the
## weight, and both were bugs first:
##
## * **A line's own `requires` gates its choices** (BUG-006). Checking only the choice's own
##   flags offered Mira's endgame choice before the guardian had been beaten - the player
##   could take the Act I ending with the boss still alive.
## * **`choose` adds the line to `seen`.** It was missing, so `repeat: "once"` never
##   suppressed a branch node: Mira's `final_choice`, the entire ending, could be offered
##   again on a later visit and `seen` did not record it at all.
##
## The conversation reports *what happened* (`talked_to`) and never imports the quest
## system. `QuestDirector` decides what that is worth - the same split the simulation uses
## for its own events.
class_name DialogueTree
extends RefCounted

## Fields a tree must carry.
const TREE_REQUIRED: Array[String] = ["id", "entry"]

var tree: Dictionary
## Lines keyed by id, in the order the file listed them.
var lines: Dictionary
## World/story flags the runner started with, and updates as lines are shown.
var flags: Dictionary
## Lines the player was actually shown. This is the honest record, and `repeat: "once"`
## consults it.
var seen: Dictionary
var current: String
var finished: bool

var _valid: bool = true


func _init(p_tree: Dictionary = {}) -> void:
	tree = p_tree
	lines = {}
	flags = {}
	seen = {}
	current = ""
	finished = false
	if not p_tree.is_empty():
		_validate()


func is_valid() -> bool:
	return _valid


func _validate() -> void:
	for field in TREE_REQUIRED:
		if not tree.has(field):
			push_error("dialogue tree is missing field '%s'" % field)
			_valid = false
			return
	var tree_id: String = str(tree["id"])
	if not QuestData._is_valid_id(tree_id):
		push_error("dialogue id '%s' must be lowercase a-z, 0-9 and underscore" % tree_id)
		_valid = false
		return
	if not _build_lines(tree_id):
		_valid = false
		return
	if not _validate_links():
		_valid = false
		return

	# A valid tree starts at its entry. Setting `current` here rather than in a separate
	# `start()` keeps the two languages' construction order identical.
	current = str(tree["entry"])


## Parse every line into `lines`, refusing a duplicate id or a missing entry.
##
## Returns false with the reason already logged. Split out of `_validate` because gdlint
## caps a function at six returns and this block alone had four.
func _build_lines(tree_id: String) -> bool:
	var raw_lines: Array = tree["lines"]
	for entry in raw_lines:
		var line := DialogueLine.line_from_dict(entry)
		if line.is_empty():
			return false
		if lines.has(line["id"]):
			push_error("duplicate line id '%s'" % line["id"])
			return false
		lines[line["id"]] = line
	if lines.is_empty():
		push_error("dialogue tree has no lines")
		return false
	var entry_id: String = str(tree["entry"])
	if not lines.has(entry_id):
		push_error("tree '%s' entry '%s' does not exist" % [tree_id, entry_id])
		return false
	return true


## True when every `next_line` and every choice `goto` names a line that exists.
##
## Split out of `_validate` for one reason: gdlint refuses a function with more than six
## return statements, and the entry check plus one return per broken link crossed it. The
## split is not cosmetic - it also names the rule ("links must resolve") that a reader
## looking for content bugs is searching for.
func _validate_links() -> bool:
	for line_id in lines:
		var line: Dictionary = lines[line_id]
		var next_line: String = line["next_line"]
		if next_line != "" and not lines.has(next_line):
			push_error("line '%s' points to missing next_line '%s'" % [line_id, next_line])
			return false
		for choice in line["choices"]:
			if not lines.has(choice["goto"]):
				push_error("choice '%s' points to missing line '%s'" % [choice["id"], choice["goto"]])
				return false
	return true


## Load a tree from the text of a dialogue file.
##
## Envelope: `{"schema_version": 1, "dialogue": { ...tree... }}`.
static func from_json(text: String, label: String = "dialogue.json") -> DialogueTree:
	var parsed: Variant = JSON.parse_string(text)
	if parsed == null:
		push_error("%s is not valid JSON" % label)
		var broken := DialogueTree.new()
		broken._valid = false
		return broken
	if typeof(parsed) != TYPE_DICTIONARY:
		push_error("%s must contain a JSON object" % label)
		var broken2 := DialogueTree.new()
		broken2._valid = false
		return broken2
	var payload: Dictionary = parsed
	if not payload.has("dialogue"):
		push_error("%s has no 'dialogue' key" % label)
		var broken3 := DialogueTree.new()
		broken3._valid = false
		return broken3
	var tree_raw: Variant = payload["dialogue"]
	if typeof(tree_raw) != TYPE_DICTIONARY:
		push_error("%s must contain a 'dialogue' object" % label)
		var broken4 := DialogueTree.new()
		broken4._valid = false
		return broken4
	return DialogueTree.new(tree_raw)


## The runner's view: start a conversation with the given flags already set.
func begin(start_flags: Dictionary) -> void:
	flags = start_flags.duplicate()
	seen = {}
	current = str(tree["entry"])
	finished = false


func current_line() -> Dictionary:
	if finished:
		push_error("dialogue already finished")
		return {}
	if not lines.has(current):
		push_error("current line '%s' does not exist" % current)
		return {}
	return lines[current]


## True when the line's own gate is met and it has not been used up.
func _line_visible(line: Dictionary) -> bool:
	for flag in line["requires"]:
		if not flags.has(flag):
			return false
	if line["repeat"] == "once" and seen.has(line["id"]):
		return false
	return true


## Choices the player may actually pick right now.
##
## A line's own `requires` gates the whole node: if the line is not available, none of its
## choices are. Checking only the choice's requirements is BUG-006.
func visible_choices() -> Array:
	# A finished conversation has no choices. Python raises `DialogueError` here, which is
	# what a test walking a tree must guard against; a port with no exceptions answers "none"
	# so the walk loop reads the same in both languages.
	if finished:
		return []
	var line := current_line()
	if line.is_empty():
		return []
	if not _line_visible(line):
		return []
	var out: Array = []
	for choice in line["choices"]:
		var available: bool = true
		for flag in choice["requires"]:
			if not flags.has(flag):
				available = false
		if available:
			out.append(choice)
	return out


## Show the current line and move to its next line if it is linear.
##
## Returns the line that was shown. A line whose gate is unmet is **skipped** rather than
## shown as an empty box; when a linear line leads on, the next line becomes current.
func advance() -> Dictionary:
	var line := current_line()
	if line.is_empty():
		return {}
	if not _line_visible(line):
		var skipped_next: String = line["next_line"]
		if skipped_next != "":
			current = skipped_next
			return advance()
		# The gate is unmet and there is nowhere else to go: the conversation ends
		# without ever showing this line, so it is not added to `seen`.
		finished = true
		return line
	seen[line["id"]] = true
	for flag in line["sets_flags"]:
		flags[flag] = true
	if not line["choices"].is_empty():
		return line
	var next_line: String = line["next_line"]
	if next_line != "":
		current = next_line
	else:
		finished = true
	return line


## Take a choice. Gated choices are not selectable, only hidden.
func choose(choice_id: String) -> Dictionary:
	var line := current_line()
	if line.is_empty():
		return {}
	var choice := DialogueLine.find_choice(line, choice_id)
	if choice.is_empty():
		push_error("line '%s' has no choice '%s'" % [line["id"], choice_id])
		return {}
	for flag in choice["requires"]:
		if not flags.has(flag):
			push_error("choice '%s' is not available yet" % choice_id)
			return {}
	if not _line_visible(line):
		push_error("line '%s' is not available yet, so its choices cannot be taken" % line["id"])
		return {}
	# Taking a choice proves the player was shown the line. Without this, `repeat: "once"`
	# never suppressed a branch node and Mira's `final_choice` could be offered twice.
	seen[line["id"]] = true
	for flag in line["sets_flags"]:
		flags[flag] = true
	for flag in choice["sets_flags"]:
		flags[flag] = true
	current = choice["goto"]
	return current_line()


## The quest-facing event for this conversation, once it is over.
func completed_event() -> String:
	return "talked_to" if finished else ""


## The objective target this tree satisfies (`npc_saro`, `npc_mira`).
func npc_target() -> String:
	return str(tree["npc"])


func to_dict() -> Dictionary:
	var seen_ids: Array = seen.keys()
	seen_ids.sort()
	var flag_ids: Array = flags.keys()
	flag_ids.sort()
	return {
		"id": tree["id"],
		"current": current,
		"finished": finished,
		"seen": seen_ids,
		"flags": flag_ids,
	}
