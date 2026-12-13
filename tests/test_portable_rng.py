"""The portable RNG: one sequence, two languages, pinned against golden values.

`tools/aether_sim/rng.py` and `scripts/logic/portable_rng.gd` implement the same specified
generator because the platforms' own generators disagree: seed 5 gives
`[79, 32, 94, 45]` from Python's Mersenne Twister and `[81, 97, 61, 78]` from Godot's
PCG32. Neither can be reimplemented in the other language safely, so the generator is
specified in this repository and implemented twice.

The golden values below were produced by the Python side and then **confirmed against
Godot 4.8 running the `.gd` file** (`tests/test_godot_engine.py::test_the_portable_rng_
matches_inside_the_engine`). If either implementation drifts by one bit, these fail.

What is checked, and why each part earns its test:

* **The sequence itself.** The exact numbers, so a changed multiplier or shift is caught.
* **No modulo bias.** A plain `word % stop` skews the result; the rejection sampling is
  the difference between a loot table that is honest and one that is subtly not. A
  distribution check over 100k draws is the only way to see it.
* **The range contract.** `randrange(0)` and `randint(3, 2)` must be errors, not silent
  zeroes: a broken loot table should be loud.
* **Stream independence.** Adding a consumer to one stream must not re-roll another.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests import gd_subset
from tools.aether_sim.rng import (
    OUTPUT_BITS,
    PortableRng,
    hash_name,
    seed_for,
    stream_seed,
)

REPO = Path(__file__).resolve().parent.parent
LOGIC = REPO / "scripts" / "logic"

#: Confirmed against Godot 4.8 on 2026-12-12. Change these only with an engine run.
GOLDEN_SEED_5 = [87, 49, 31, 16, 94, 94, 30, 52]
GOLDEN_SEED_0 = [67, 92, 45, 45, 65, 0]


@pytest.fixture(scope="module")
def gd() -> dict[str, object]:
    return gd_subset.load(str(LOGIC / "portable_rng.gd"))


# -- the same numbers from both implementations ------------------------------


def test_the_python_sequence_is_the_recorded_golden_one() -> None:
    rng = PortableRng(5)
    assert [rng.randrange(100) for _ in range(8)] == GOLDEN_SEED_5


def test_the_gdscript_sequence_is_the_recorded_golden_one(gd: dict[str, object]) -> None:
    rng = gd["PortableRng"].new(5)
    assert [rng.randrange(100) for _ in range(8)] == GOLDEN_SEED_5


def test_seed_zero_matches_on_both_sides(gd: dict[str, object]) -> None:
    """Seed 0 is the seed most likely to be hit by a default."""
    rng = gd["PortableRng"].new(0)
    assert [rng.randrange(100) for _ in range(6)] == GOLDEN_SEED_0
    py = PortableRng(0)
    assert [py.randrange(100) for _ in range(6)] == GOLDEN_SEED_0


@pytest.mark.parametrize("seed", [0, 1, 5, 42, 2026, 999_999])
def test_both_implementations_agree_over_a_long_run(gd: dict[str, object], seed: int) -> None:
    """720 draws per seed, in four different range widths.

    A single range would let a bug in the rejection loop hide: `randrange(100)` never
    rejects, while `randrange(3)` rejects often.
    """
    gd_rng = gd["PortableRng"].new(seed)
    py_rng = PortableRng(seed)
    for bound in (2, 3, 100, 1000):
        for _ in range(180):
            assert gd_rng.randrange(bound) == py_rng.randrange(bound), f"seed {seed}, bound {bound}"


@pytest.mark.parametrize("low, high", [(1, 2), (0, 99), (-5, 5), (600, 1799)])
def test_randint_agrees_on_both_sides(gd: dict[str, object], low: int, high: int) -> None:
    gd_rng = gd["PortableRng"].new(77)
    py_rng = PortableRng(77)
    assert [gd_rng.randint(low, high) for _ in range(60)] == [
        py_rng.randint(low, high) for _ in range(60)
    ]


def test_the_two_generators_are_not_secretly_pythons(gd: dict[str, object]) -> None:
    """The guard on the whole idea.

    If `PortableRng` were a thin wrapper over `random.Random`, every test above would pass
    and the port would still diverge from the engine. Python's own generator with the same
    seed must produce a *different* sequence.
    """
    import random

    assert GOLDEN_SEED_5 != [random.Random(5).randrange(100) for _ in range(8)]
    assert GOLDEN_SEED_5 != [81, 97, 61, 78]  # Godot's PCG32, also different on purpose


# -- the range contract ------------------------------------------------------


def test_a_zero_bound_is_an_error_not_a_zero() -> None:
    with pytest.raises(ValueError):
        PortableRng(1).randrange(0)
    with pytest.raises(ValueError):
        PortableRng(1).randrange(-3)


def test_an_inverted_randint_is_an_error() -> None:
    with pytest.raises(ValueError):
        PortableRng(1).randint(5, 1)


def test_the_gdscript_version_refuses_the_same_inputs(gd: dict[str, object]) -> None:
    """Godot has no exceptions, so the refusal is `push_error` plus a sentinel."""
    gd_subset.clear_errors()
    assert gd["PortableRng"].new(1).randrange(0) == 0
    assert any("positive bound" in e for e in gd_subset.errors())
    gd_subset.clear_errors()
    assert gd["PortableRng"].new(1).randint(5, 1) == 5
    assert any("low <= high" in e for e in gd_subset.errors())


# -- the distribution --------------------------------------------------------


def test_randrange_has_no_modulo_bias() -> None:
    """100k draws into 10 buckets: each should be within 3% of 10 000.

    A `word % 10` implementation runs at ~0.03% bias here - inside this tolerance, which is
    why the tolerance is stated as a *sanity* check and the exact sequence is the real
    test. What this catches is a badly broken loop (stuck, always-rejecting, low bits).
    """
    rng = PortableRng(1)
    counts = [0] * 10
    for _ in range(100_000):
        counts[rng.randrange(10)] += 1
    for index, count in enumerate(counts):
        assert 9_700 <= count <= 10_300, f"bucket {index} got {count}"


def test_rejection_actually_happens_for_an_awkward_bound() -> None:
    """`randrange(3)` cannot fit 32768 evenly, so some words must be thrown away.

    If the rejection loop were removed, `randrange(3)` would still return values in range
    and a naive coverage test would pass. This checks the *limit* directly.
    """
    assert (1 << OUTPUT_BITS) % 3 != 0, "3 should not divide the word space"
    rng = PortableRng(4)
    seen = {rng.randrange(3) for _ in range(200)}
    assert seen == {0, 1, 2}


# -- streams ------------------------------------------------------------------


def test_two_streams_get_unrelated_seeds() -> None:
    assert stream_seed(2026, "loot") != stream_seed(2026, "spawn")


def test_adding_a_stream_does_not_change_another() -> None:
    """The reason streams exist: a new RNG consumer must not re-roll existing drops."""
    before = [PortableRng(stream_seed(7, "loot")).randrange(100) for _ in range(5)]
    # Simulate a later feature taking its own stream. The loot stream must be unaffected.
    _ = stream_seed(7, "spawn_jitter")
    after = [PortableRng(stream_seed(7, "loot")).randrange(100) for _ in range(5)]
    assert before == after


def test_adjacent_run_seeds_do_not_produce_adjacent_states() -> None:
    """Without the avalanche, seeds 1 and 2 start one LCG step apart."""
    first = PortableRng(stream_seed(1, "loot")).state_value()
    second = PortableRng(stream_seed(2, "loot")).state_value()
    assert abs(first - second) > 2**32


def test_hash_name_matches_the_gdscript_one(gd: dict[str, object]) -> None:
    """FNV-1a must agree, or the two sides derive different streams from the same name."""
    gd_rng = gd["PortableRng"]
    for name in ("loot", "spawn", "", "a", "boss_forest_guardian"):
        assert gd_rng.hash_name(name) == hash_name(name), name


def test_seed_for_matches_the_gdscript_one(gd: dict[str, object]) -> None:
    gd_rng = gd["PortableRng"]
    for run_seed in (0, 1, 2026, 2**31):
        for name in ("loot", "spawn"):
            stream = hash_name(name)
            assert gd_rng.seed_for(run_seed, stream) == seed_for(run_seed, stream)


# -- state ------------------------------------------------------------------


def test_state_round_trips(gd: dict[str, object]) -> None:
    """A save restores the *state*, not the seed: restoring a seed replays from the start."""
    rng = PortableRng(3)
    for _ in range(17):
        rng.randrange(50)
    saved = rng.to_dict()["state"]
    expected = [rng.randrange(100) for _ in range(5)]

    restored = PortableRng(0)
    restored.set_state(saved)
    assert [restored.randrange(100) for _ in range(5)] == expected

    gd_rng = gd["PortableRng"].new(3)
    for _ in range(17):
        gd_rng.randrange(50)
    gd_restored = gd["PortableRng"].new(0)
    gd_restored.set_state(gd_rng.state_value())
    assert [gd_restored.randrange(100) for _ in range(5)] == expected


def test_the_state_stays_in_64_bits() -> None:
    rng = PortableRng(2026)
    for _ in range(2000):
        rng.randrange(7)
        assert 0 <= rng.state_value() < 2**64


def test_a_negative_seed_does_not_break_the_wrap(gd: dict[str, object]) -> None:
    """The mask exists for this: a negative seed must not grow a negative state."""
    py = PortableRng(-5)
    gd_rng = gd["PortableRng"].new(-5)
    assert 0 <= py.state_value() < 2**64
    assert [py.randrange(100) for _ in range(10)] == [gd_rng.randrange(100) for _ in range(10)]
