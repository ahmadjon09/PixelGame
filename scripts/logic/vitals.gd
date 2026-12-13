## Health, stamina and the invulnerability window, ported from `tools/aether_sim/vitals.py`.
##
## Ported second, after `vec2i.gd`, because everything that can hurt, heal or tire the
## player goes through it: combat, dash, sprint, the boss sequence and the health bar.
##
## Rules that must not be relaxed:
##
## * **Integer only.** A save that round-trips a float health value is a save that
##   reports 99.99999 HP after a reload.
## * **Damage returns what it actually took.** Callers (combat, the sim) use that number
##   to decide whether to emit `player_damaged`, so returning the *requested* amount
##   instead of the *applied* amount would announce hits that i-frames refused.
## * **i-frames apply after a landed hit, not before.** A hit that lands sets the window;
##   the next hit inside the window is refused and logged.
## * **No `assert` may be the only guard.** GDScript strips `assert()` from release
##   exports, so a check written as `assert(amount >= 0)` protects the editor and nobody
##   else. Every guard is an explicit `if` that logs with `push_error` and returns before
##   touching state; the `assert` sits next to it for editor-time loudness only.
##   `tests/test_vitals_parity.py` re-runs the whole comparison with every `assert`
##   removed, which is what a release build actually is.
## * **A dead player is dead.** `heal` refuses rather than resurrecting; respawn is the
##   caller's job. `take_damage` on a corpse returns 0 and logs, because enemy attacks
##   are allowed to land on a corpse every tick and must not throw.
##
## `tests/test_vitals_parity.py` reads this file rather than a transcription of it, and
## states exactly what that can and cannot prove (the port cannot be executed by Godot
## here: B-01, no binary).
class_name Vitals
extends RefCounted

#: Frames of invulnerability after taking a hit (tick-based).
const I_FRAMES_TICKS: int = 20

#: Stamina drain per tick while sprinting / per dash, and regen per tick.
const SPRINT_DRAIN_PER_TICK: int = 1
const DASH_COST: int = 150
const STAMINA_REGEN_PER_TICK: int = 2

#: A melee swing costs stamina as well as time.
const ATTACK_COST: int = 60

#: Ticks after a swing ends before the next one may start.
const ATTACK_COOLDOWN_TICKS: int = 8

var max_health: int = 100
var health: int = 100
var max_stamina: int = 1000
var stamina: int = 1000
var invulnerable_ticks: int = 0
var alive: bool = true

## Events for the presentation layer from the last mutation, cleared on each call.
##
## Assigned in `_init`, **not** as a class-level `= []`. A GDScript class-level initialiser
## is evaluated once, so every `Vitals` in the game would push into one shared array and a
## fresh player would start with the previous fight's events. Python's
## `field(default_factory=list)` is per-instance; the port must be too. The parity tests
## could not see this, because the translation re-binds the default for every instance -
## it is a real-engine-only defect, of the same family as `World.solids` (P1-06) and
## `MeleeAttack.already_hit` (P1-09).
var events: Array[String]


func _init(
		p_max_health: int = 100,
		p_max_stamina: int = 1000,
		p_invulnerable_ticks: int = 0
) -> void:
	max_health = p_max_health
	max_stamina = p_max_stamina
	invulnerable_ticks = p_invulnerable_ticks
	events = []
	# Mirrors `Vitals.__post_init__`. An out-of-range maximum is a content bug, so it is
	# reported and clamped to the smallest legal value rather than silently accepted.
	if max_health <= 0 or max_stamina <= 0:
		# `push_error` alone, no `assert` beside it. The file's own rule says an assert
		# "sits next to" the explicit check for editor-time loudness - but in a constructor
		# it does more than shout: it aborts the construction, so a caller that *expects*
		# to clamp (this one does, two lines down) can never reach the clamp. The parity
		# harness runs the GDScript through a translator where `assert` raises, which is
		# exactly how a release build would *not* behave - so the guard that tests the
		# rule has to be the only one, or the test is asserting on the wrong program.
		push_error("maximums must be positive")
		max_health = maxi(1, max_health)
		max_stamina = maxi(1, max_stamina)
	health = max_health
	stamina = max_stamina
	alive = health > 0


## Apply damage and return the health actually lost.
##
## Returns 0 while invulnerable or dead: enemy attacks are allowed to land on an
## i-framed player every tick, so refusing here is normal, not an error. The event log
## records why so the presentation layer can flash a shield.
func take_damage(amount: int) -> int:
	events = []
	if amount < 0:
		# A negative amount would *heal* through `maxi()`, so this guard cannot wait for
		# an assert that a release export does not contain.
		push_error("damage must not be negative")
		assert(amount >= 0, "damage must not be negative")
		events.append("damage_refused_negative")
		return 0
	if not alive:
		events.append("damage_ignored_dead")
		return 0
	if invulnerable_ticks > 0:
		events.append("damage_ignored_iframes")
		return 0
	var before: int = health
	health = maxi(0, health - amount)
	invulnerable_ticks = I_FRAMES_TICKS
	events.append("damaged")
	if health == 0:
		alive = false
		events.append("died")
	return before - health


## Heal up to max. Healing a corpse is an error, not a resurrection.
func heal(amount: int) -> int:
	events = []
	if amount < 0:
		push_error("heal must not be negative")
		assert(amount >= 0, "heal must not be negative")
		events.append("heal_refused_negative")
		return 0
	if not alive:
		# Python raises here. GDScript has no exceptions and strips `assert` in release
		# exports, so the refusal is a logged no-op: a corpse cannot be healed by any
		# build, and nothing about the corpse changes.
		push_error("cannot heal a dead player; respawn instead")
		assert(alive, "cannot heal a dead player; respawn instead")
		events.append("heal_refused_dead")
		return 0
	var before: int = health
	health = mini(max_health, health + amount)
	var healed: int = health - before
	if healed != 0:
		events.append("healed")
	return healed


## Spend stamina if available. Returns whether it was spent.
func spend_stamina(amount: int) -> bool:
	events = []
	if amount < 0:
		push_error("stamina cost must not be negative")
		assert(amount >= 0, "stamina cost must not be negative")
		events.append("stamina_refused_negative")
		return false
	if stamina < amount:
		events.append("stamina_empty")
		return false
	stamina -= amount
	events.append("stamina_spent")
	return true


func regen_stamina() -> void:
	if stamina < max_stamina:
		stamina = mini(max_stamina, stamina + STAMINA_REGEN_PER_TICK)


## Advance one tick: i-frames count down, stamina drains or regenerates.
func tick(sprinting: bool = false) -> void:
	if not alive:
		return
	if invulnerable_ticks > 0:
		invulnerable_ticks -= 1
	if sprinting:
		if stamina > 0:
			stamina = maxi(0, stamina - SPRINT_DRAIN_PER_TICK)
	else:
		regen_stamina()


func can_sprint() -> bool:
	return alive and stamina > 0


func to_dict() -> Dictionary:
	return {
		"health": health,
		"max_health": max_health,
		"stamina": stamina,
		"max_stamina": max_stamina,
		"invulnerable_ticks": invulnerable_ticks,
		"alive": alive,
	}


## Percentage 0-100 for a bar. Integer maths; no float drift in a save.
static func scaled_fraction(value: int, maximum: int) -> int:
	if maximum <= 0:
		push_error("maximum must be positive")
		assert(maximum > 0, "maximum must be positive")
		return 0
	return value * 100 / maximum
