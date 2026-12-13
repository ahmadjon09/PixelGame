"""A random number generator that produces the same sequence in Python and GDScript.

Why this file exists
--------------------
The project has two implementations of the same simulation: the Python reference
(`tools/aether_sim/`) and the shipping GDScript (`scripts/logic/`). Contract C0 says the
same seed always produces the same state, and the P1-09 port leaned on that: the *trace
hash* of a 175-tick run is compared across both languages and the engine.

Loot was the first ported subsystem that needs randomness, and the obvious choice does not
work:

>>> import random
>>> [random.Random(5).randrange(100) for _ in range(1)]
'79'
# ...while Godot's RandomNumberGenerator with seed 5 yields 81.

Python uses Mersenne Twister; Godot uses PCG32. Same seed, different sequences, forever.
Neither can be reimplemented in the other language cheaply or safely, and a "close enough"
match is the worst option: it would look deterministic right up until the first divergence.

The contract, therefore, is a **specified generator**, not either language's default:

* 64-bit state, advanced by a fixed 32-bit linear congruential step;
* one 15-bit output word per step, taken from the top of the state;
* `randrange`, `randint` and `choice` built from those words with **rejection sampling**
  (modulo bias would make small ranges subtly more likely, and a loot table has exactly
  that shape).

The constants are from Knuth's MMIX (a published, well-analysed LCG), and the output
function is the high 15 bits because the low bits of an LCG with a power-of-two modulus are
the weakest part of it.

This generator is **not** cryptographic and must never be used for anything security
related. It is for loot rolls and spawn jitter inside a replayable simulation.

What it proves and what it does not
-----------------------------------
`tests/test_portable_rng.py` pins the sequence against golden values and checks the
distribution against the rejection-sampling rule. `tests/test_loot_parity.py` runs the
GDScript loot tables against this one and requires identical drops for the same seed. If
the GDScript copy drifts by one bit, the drops diverge and the test fails.

Determinism here is a property of *this file*, not of the platform. That is the point: the
platform's RNG is not.
"""

from __future__ import annotations

#: LCG constants (Knuth MMIX). `a` and `m` are chosen so the full period is 2**64.
MULTIPLIER: int = 6364136223846793005
INCREMENT: int = 1442695040888963407
MODULUS: int = 1 << 64

#: Bits taken from the top of the state. 15 keeps `randrange(n)` for n < 32768 unbiased
#: after one rejection at worst; see `_word`.
OUTPUT_BITS: int = 15
OUTPUT_MASK: int = (1 << OUTPUT_BITS) - 1


class PortableRng:
    """A 64-bit LCG whose output is identical in Python and GDScript.

    Attributes:
        state: The current 64-bit state. Exposed so a save file can restore it exactly;
            restoring anything else (a tick count, a seed) would replay from the start.
    """

    __slots__ = ("state",)

    def __init__(self, seed: int = 0) -> None:
        # Scramble the seed first. A raw LCG seeded with 0, 1, 2 produces visibly
        # correlated first outputs, and loot tables are rolled on the first call often
        # enough that "seed 1 and seed 2 drop the same thing" would look like a bug.
        self.state = (seed * 2654435761 + 1) % MODULUS

    def _word(self) -> int:
        """Advance once and return a 15-bit word from the top of the state."""
        self.state = (MULTIPLIER * self.state + INCREMENT) % MODULUS
        return (self.state >> (64 - OUTPUT_BITS)) & OUTPUT_MASK

    def randrange(self, stop: int) -> int:
        """A uniform integer in ``[0, stop)``, without modulo bias.

        Rejection sampling: draw a 15-bit word, and if it falls in the ragged tail that
        does not divide evenly into `stop`, draw again. A plain `word % stop` would make
        the first `2**15 % stop` values slightly more likely, which for a `drop_chance` of
        60 is a 0.05% bias — invisible in a test, real in a playthrough.

        Raises:
            ValueError: if `stop` is not positive. A silent 0 would turn a broken loot
            table into "nothing ever drops" instead of an error.
        """
        if stop <= 0:
            raise ValueError(f"randrange needs a positive bound, got {stop}")
        # A bound wider than one word cannot be served by rejection sampling at all: when
        # `stop > 2**15`, `2**15 % stop` is `2**15`, so `limit` comes out as **zero** and
        # `word < limit` is never true - an infinite loop with no error and no output. A
        # world-sized bound (`population.populate` asks for the full island width in
        # milli-units) hits this on the first wanderer. Widening the draw keeps the
        # distribution uniform and the sequence deterministic: the same seed still produces
        # the same number in both implementations, it just takes more words to say a bigger
        # number.
        bits = OUTPUT_BITS
        while (1 << bits) < stop:
            bits += OUTPUT_BITS
        span = 1 << bits
        limit = span - (span % stop)
        while True:
            value = 0
            for _ in range(bits // OUTPUT_BITS):
                value = (value << OUTPUT_BITS) | self._word()
            if value < limit:
                return value % stop

    def randint(self, low: int, high: int) -> int:
        """A uniform integer in ``[low, high]``, inclusive on both ends.

        Mirrors Python's `randint`/Godot's `randi_range` so the call sites port as-is.
        """
        if high < low:
            raise ValueError(f"randint needs low <= high, got {low} > {high}")
        return low + self.randrange(high - low + 1)

    def choice_index(self, count: int) -> int:
        """An index in ``[0, count)``. The GDScript side indexes its own array."""
        if count <= 0:
            raise ValueError(f"choice needs at least one option, got {count}")
        return self.randrange(count)

    def state_value(self) -> int:
        return self.state

    def set_state(self, value: int) -> None:
        self.state = value % MODULUS

    def to_dict(self) -> dict[str, object]:
        return {"state": self.state}


def hash_name(stream: str) -> int:
    """FNV-1a over a stream name. The GDScript port has the same function.

    Kept separate from `seed_for` because the GDScript side cannot iterate a `String`
    parameter under the parity translator, so the name is hashed first and only an `int`
    crosses the boundary.
    """
    mixed = 2166136261
    for character in stream:
        mixed = ((mixed ^ ord(character)) * 16777619) % (1 << 32)
    return mixed


def seed_for(run_seed: int, stream_hash: int) -> int:
    """A per-stream seed derived from one run seed and one pre-hashed stream name.

    Deriving streams this way means adding a second consumer (spawn jitter, say) does not
    change the loot sequence of an existing replay: the streams are independent, so adding
    one does not shift the other. Without it, every new RNG user silently re-rolls every
    existing drop.

    The mixing is FNV-1a over the stream name (see `hash_name`) mixed into the run seed,
    then a final avalanche so adjacent `run_seed` values are not adjacent states.
    """
    mixed = (2166136261 ^ stream_hash) % (1 << 32)
    combined = (mixed ^ (run_seed & 0xFFFFFFFF)) % (1 << 32)
    combined = (combined * 2654435761) % (1 << 32)
    return combined ^ (run_seed >> 32)


def stream_seed(run_seed: int, stream: str) -> int:
    """Convenience: `seed_for(run_seed, hash_name(stream))`. For callers that have a name."""
    return seed_for(run_seed, hash_name(stream))
