## A random number generator whose sequence is identical in GDScript and Python.
##
## Ported from `tools/aether_sim/rng.py`, which explains *why* this exists. The short
## version: Python uses Mersenne Twister, Godot uses PCG32, and the same seed produces
## completely different numbers in each. Contract C0 says the same seed always produces
## the same state, and the loot port needs both languages to roll the same drops, so
## neither platform's default generator can be used. This one is specified here and
## implemented twice.
##
## The algorithm (not an adaptation - the exact rules):
##
## * 64-bit state; seed scrambled as `seed * 2654435761 + 1`;
## * each step: `state = (6364136223846793005 * state + 1442695040888963407) mod 2^64`;
## * each step yields the **top 15 bits** of the new state;
## * `randrange(n)` rejects words in the ragged tail `[32768 - 32768 % n, 32768)` so the
##   result has no modulo bias, then returns `word % n`.
##
## The last rule is the one that is easy to get wrong and hard to notice: a loot table with
## a 60% drop chance and a plain `%` would favour one outcome by a fraction of a percent.
## Invisible in a test, present in every playthrough.
##
## **Not cryptographic.** Loot rolls and spawn jitter inside a replayable simulation only.
##
## `tests/test_portable_rng.py` pins this sequence against golden values that were produced
## by the Python side and confirmed against Godot 4.8:
##
##     seed 5 -> [87, 49, 31, 16, 94, 94, 30, 52]   (randrange(100))
##     seed 0 -> [67, 92, 45, 45, 65, 0]
##
## A one-bit drift in either implementation makes those lists differ and the test fail.
class_name PortableRng
extends RefCounted

## LCG constants (Knuth MMIX). `a` and `m` are chosen so the period is the full 2^64.
const MULTIPLIER: int = 6364136223846793005
const INCREMENT: int = 1442695040888963407

## Bits taken from the top of the state, and the mask that keeps them.
const OUTPUT_BITS: int = 15
const OUTPUT_MASK: int = 32767

## GDScript `int` is **signed** 64-bit, so "mod 2^64" is a bitwise mask, and the all-ones
## mask has to be written as `-1`: `0xFFFFFFFFFFFFFFFF` does not fit in a signed 64-bit
## constant and Godot refuses to compile the file. `x & -1` is `x` for every int, which is
## exactly the identity the mask is meant to be.
const MASK64: int = -1

var state: int = 0


func _init(p_seed: int = 0) -> void:
	# The `& MASK64` keeps the state in range even for a negative seed; without it the
	# multiply below would grow a negative number and the sequence would differ from the
	# Python side, which wraps with `% 2**64`.
	state = (p_seed * 2654435761 + 1) & MASK64


## Advance once and return a 15-bit word from the top of the state.
func next_word() -> int:
	# `*` on two GDScript ints wraps at 64 bits, which is exactly the modulus we want;
	# the mask is still applied because relying on overflow is a language detail nobody
	# should have to remember.
	state = (MULTIPLIER * state + INCREMENT) & MASK64
	return (state >> 49) & OUTPUT_MASK


## A uniform integer in `[0, stop)`, without modulo bias.
##
## Rejection sampling: draw a 15-bit word, and if it falls in the ragged tail that does not
## divide evenly into `stop`, draw again. See the class docstring for why this matters.
func randrange(stop: int) -> int:
	if stop <= 0:
		push_error("randrange needs a positive bound, got %d" % stop)
		return 0
	# A bound wider than one word cannot be served by rejection sampling at all: when
	# `stop > 32768`, `32768 % stop` is `32768`, so `limit` comes out as **zero** and
	# `word < limit` is never true - an infinite loop with no error and no output. A
	# world-sized bound (`Population.populate` asks for the full island width in
	# milli-units) hits this on the first wanderer, which is why the island froze at
	# "ANCHORS|8" instead of spawning anything. Widening the draw keeps the distribution
	# uniform and the sequence deterministic: the same seed still produces the same number
	# in both implementations, it just takes more words to say a bigger number.
	var bits: int = OUTPUT_BITS
	while (1 << bits) < stop:
		bits += OUTPUT_BITS
	var span: int = 1 << bits
	var limit: int = span - (span % stop)
	while true:
		var value: int = 0
		for _i in range(bits / OUTPUT_BITS):
			value = (value << OUTPUT_BITS) | next_word()
		if value < limit:
			return value % stop
	return 0


## A uniform integer in `[low, high]`, inclusive on both ends.
func randint(low: int, high: int) -> int:
	if high < low:
		push_error("randint needs low <= high, got %d > %d" % [low, high])
		return low
	return low + randrange(high - low + 1)


## An index in `[0, count)`. The caller indexes its own array.
func choice_index(count: int) -> int:
	if count <= 0:
		push_error("choice needs at least one option, got %d" % count)
		return 0
	return randrange(count)


func state_value() -> int:
	return state


func set_state(value: int) -> void:
	state = value & MASK64


func to_dict() -> Dictionary:
	return {"state": state}


## A per-stream seed derived from one run seed and one *pre-hashed* stream name.
##
## Deriving streams this way means adding a second consumer (spawn jitter, say) does not
## change the loot sequence of an existing replay: the streams are independent, so adding
## one does not shift the other. Without it, every new RNG user would silently re-roll
## every existing drop.
##
## The stream name arrives as `stream_hash` (see `hash_name`) rather than as a `String`
## because a `String` parameter cannot be iterated under the parity translator: the
## translation hands it across as a plain value with no `length()` or `unicode_at()`. Taking
## an `int` keeps one implementation on both sides instead of two spellings of the same
## hash that could drift.
static func seed_for(run_seed: int, stream_hash: int) -> int:
	var mixed: int = (2166136261 ^ stream_hash) & 0xFFFFFFFF
	var combined: int = (mixed ^ (run_seed & 0xFFFFFFFF)) & 0xFFFFFFFF
	combined = (combined * 2654435761) & 0xFFFFFFFF
	return combined ^ (run_seed >> 32)


## FNV-1a over a stream name. Call this with the name, then pass the result to `seed_for`.
##
## `stream` is a `String` here and is only ever called with a *literal* in this project,
## which the translator does wrap, so this works on both sides.
static func hash_name(stream: String) -> int:
	var mixed: int = 2166136261
	for ch in stream:
		mixed = ((mixed ^ ch.unicode_at(0)) * 16777619) & 0xFFFFFFFF
	return mixed
