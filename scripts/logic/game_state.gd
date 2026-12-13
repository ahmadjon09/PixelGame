## Everything that must survive a reload, ported from `GameState` in `tools/aether_sim/state.py`.
##
## The version gate is the point of this file. A save written by a build that stored a quest
## shape this build does not understand must be **refused**, not half-loaded: a half-loaded
## save is a player who loses their bag but keeps their quests, and nobody can tell which
## part went wrong. `SAVE_VERSION` is bumped only with a migration, and `from_save` accepts
## exactly one version - the one this build writes.
class_name GameState
extends RefCounted

## Save format version for this envelope. Bumped with a migration when the shape changes.
const SAVE_VERSION: int = 1

var quest_log: QuestLog
var version: int


func _init(p_quest_log: QuestLog = null, p_version: int = SAVE_VERSION) -> void:
	quest_log = p_quest_log if p_quest_log != null else QuestLog.new()
	version = p_version


func to_save() -> Dictionary:
	return {"version": version, "quest_log": quest_log.to_dict()}


## Read a save document, or report why it cannot be read.
##
## Returns an empty `GameState` with `version` set to 0 on refusal - a version no valid save
## ever carries, so `version == 0` is the sentinel a caller checks. Named `from_save` to
## match the Python classmethod.
static func from_save(raw: Dictionary) -> GameState:
	var broken := GameState.new(QuestLog.new(), 0)
	if not raw.has("version"):
		push_error("save is missing its version")
		return broken
	var save_version: int = int(raw["version"])
	if save_version != SAVE_VERSION:
		push_error(
			"unsupported save version %s; expected %d" % [str(save_version), SAVE_VERSION]
		)
		return broken
	if not raw.has("quest_log"):
		push_error("save is missing quest_log")
		return broken
	var log_raw: Variant = raw["quest_log"]
	if typeof(log_raw) != TYPE_DICTIONARY:
		push_error("save is missing quest_log")
		return broken
	return GameState.new(QuestLog.from_dict(log_raw), save_version)
