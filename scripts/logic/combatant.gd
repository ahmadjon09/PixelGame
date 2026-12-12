## Anything that can be hit: a player, an enemy or the training dummy.
##
## Ported from `tools/aether_sim/combat.py`, where `Combatant` is a dataclass beside
## `MeleeAttack`. GDScript allows one `class_name` per file, so it lives here and
## `combat.gd` keeps only the swing timeline.
##
## Why it is not a `Dictionary`: `body_id` is the key for "one hit per swing". A typo in a
## dictionary key would silently give every target id 0, and a four-tick active window
## would then hit the same enemy four times while looking correct. A typed field makes that
## mistake a parse error instead of a balance bug.
class_name Combatant
extends RefCounted

const MILLI: int = 1000

var name: String
var vitals: Vitals
var pos: Vector2i
var radius: int
## Stable id used by the "one hit per swing" set.
var body_id: int

var _valid: bool = true


func _init(
		p_name: String = "",
		p_vitals: Vitals = null,
		p_pos: Vector2i = Vector2i(0, 0),
		p_radius: int = 5 * MILLI,
		p_body_id: int = 0
) -> void:
	name = p_name
	vitals = p_vitals
	pos = p_pos
	radius = p_radius
	body_id = p_body_id
	# `== ""` rather than `is_empty()`: a parameter arrives as a plain value, and the
	# parity translator only gives `String` methods to *literals* it wrapped. Both spellings
	# are the same test in GDScript.
	if name == "":
		push_error("combatant needs a name")
		_valid = false
	if vitals == null:
		push_error("combatant needs vitals")
		_valid = false


func is_valid() -> bool:
	return _valid


func is_alive() -> bool:
	if vitals == null:
		return false
	return vitals.alive


func to_dict() -> Dictionary:
	return {
		"name": name,
		"pos": {"x": pos.x, "y": pos.y},
		"radius": radius,
		"body_id": body_id,
		"alive": is_alive(),
	}
