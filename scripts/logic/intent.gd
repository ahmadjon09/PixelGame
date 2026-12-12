## Player intent: the only way the simulation receives commands.
##
## Ported from `tools/aether_sim/intent.py`. An `Intent` is **data, never a key press**.
## The input adapter (keyboard today, network packets in Phase 13) produces intents; the
## simulation only consumes them. This is contract C1 in `docs/HARNESS_SPEC.md`.
##
## Why this is a class and not a `Dictionary`: an unknown action is a *data error*, not a
## silent no-op. The constructor refuses it, so a typo in the input adapter fails at the
## seam instead of producing an action that quietly never fires.
##
## Port note: Python is frozen and hashable (`frozen=True, slots=True`). GDScript has no
## frozen objects, so the discipline is by convention: nothing in the logic layer writes
## to an `Intent` after it is built. What the port *can* enforce - the -1/0/1 range and
## the known-action set - is enforced in `_init`, with `push_error` rather than only
## `assert`, because GDScript strips `assert()` from release exports.
class_name Intent
extends RefCounted

## Actions the simulation understands. Kept tiny on purpose.
## The six actions, as a `const`. Read it through `known_actions()` in code that must
## also run under the parity translator: a `const` is a *class* attribute in the port and
## a module-level name in the translation, and only the accessor gives the same answer
## in both.
const KNOWN_ACTIONS: Array[String] = ["interact", "attack", "dash", "inventory", "pause", "sprint"]

var move_x: int = 0
var move_y: int = 0
## Edge-triggered actions: they fire on the tick they appear and are not held.
var actions: Array[String] = []

## Set by `_init` when the intent is unusable. Callers that care check `is_valid()`.
var _valid: bool = true


func _init(p_move_x: int = 0, p_move_y: int = 0, p_actions: Array = []) -> void:
	move_x = p_move_x
	move_y = p_move_y
	actions = []
	for action in p_actions:
		actions.append(str(action))

	if move_x != -1 and move_x != 0 and move_x != 1:
		push_error("move_x must be -1/0/1, got %d" % move_x)
		_valid = false
	if move_y != -1 and move_y != 0 and move_y != 1:
		push_error("move_y must be -1/0/1, got %d" % move_y)
		_valid = false
	for action in actions:
		if not known_actions().has(action):
			push_error("unknown action(s): " + action)
			_valid = false


## The known actions as a plain array. See `KNOWN_ACTIONS`.
func known_actions() -> Array[String]:
	return KNOWN_ACTIONS


## True while nothing in this intent was refused. Python raises instead; see the class
## docstring for why the port logs and flags.
func is_valid() -> bool:
	return _valid


func has_action(action: String) -> bool:
	return actions.has(action)


func has_attack() -> bool:
	return actions.has("attack")


func has_interact() -> bool:
	return actions.has("interact")


## A stable, human-readable form. `actions` is sorted so two intents built with the same
## actions in a different order print identically - the harness diffs these strings.
func to_dict() -> Dictionary:
	var sorted_actions: Array[String] = []
	for action in actions:
		sorted_actions.append(action)
	sorted_actions.sort()
	return {
		"move_x": move_x,
		"move_y": move_y,
		"actions": sorted_actions,
	}


## Build from the same shape `to_dict` produces, so a recorded replay round-trips.
static func from_dict(raw: Dictionary) -> Intent:
	if raw == null:
		push_error("intent dict is null")
		return Intent.new()
	var raw_actions: Array = []
	if raw.has("actions"):
		raw_actions = raw["actions"]
	var move_x_value: int = 0
	if raw.has("move_x"):
		move_x_value = int(raw["move_x"])
	var move_y_value: int = 0
	if raw.has("move_y"):
		move_y_value = int(raw["move_y"])
	return Intent.new(move_x_value, move_y_value, raw_actions)


## The neutral intent: stand still, do nothing. The zero value of the whole contract.
static func neutral() -> Intent:
	return Intent.new()
