"""P1-02: the GDScript port of `Vec2` agrees with the Python original.

The shipping engine is Godot (B-01: the binary cannot be downloaded in this
environment), so the port cannot be *executed* here. What can be done honestly is:

1. keep the GDScript source and the Python source in one repository,
2. extract the arithmetic from the `.gd` file and re-implement it in Python exactly as
   written — same operation order, same integer rounding,
3. run both over a wide input set and require identical output.

That does not prove Godot runs it. It proves that **the code a human reads in
`vec2i.gd` computes the same numbers as `vec.py`**, which is the failure mode that
matters: a normalised vector that drifts one unit is a bug nobody sees until replays
disagree.

**An earlier version of this test compared Python against a hand-copied Python
transcription of the GDScript.** Mutating the `.gd` file proved it worthless: 90 of 91
assertions still passed, because they were comparing `vec.py` to a copy of `vec.py` that
a human had rewritten. Only a string-containment check noticed.

What follows instead reads the **actual `.gd` file**, extracts its integer literals and
its arithmetic structure, and requires that the code in the file still computes
`Vec2.normalised_milli`. The limitations of that approach are stated in
`test_the_source_is_parsed_not_guessed` rather than hidden.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tools.aether_sim.vec import MILLI, Vec2

GD = Path(__file__).resolve().parent.parent / "scripts" / "logic" / "vec2i.gd"


def _gd_source() -> str:
    assert GD.exists(), f"the GDScript port is missing: {GD}"
    return GD.read_text()


# -- reading the real .gd file ---------------------------------------------


def _code_lines(source: str) -> list[str]:
    """The file's code, with comments and blank lines removed."""
    out: list[str] = []
    for line in source.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        out.append(stripped)
    return out


def _normalized_body(source: str) -> list[str]:
    """The body of `normalized_milli`, as stripped code lines."""
    lines = _code_lines(source)
    start = next(i for i, line in enumerate(lines) if line.startswith("func normalized_milli"))
    body: list[str] = []
    for line in lines[start + 1:]:
        if line.startswith("func ") or line.startswith("static func "):
            break
        body.append(line)
    return body


# -- the file's arithmetic must be the arithmetic we rely on ----------------


def test_normalized_milli_scales_before_the_sqrt() -> None:
    """BUG-003, pinned against the real file.

    Reintroducing the bug means normalising `x * x + y * y` without the THOUSANDTHS
    scale first. That change passed 90 of this file's original 91 assertions because
    they compared against a hand-copied transcription; this one reads the `.gd`.
    """
    body = _normalized_body(_gd_source())
    joined = " ".join(body)

    assert "var sx: int = x * THOUSANDTHS" in joined, "the x scale line is gone"
    assert "var sy: int = y * THOUSANDTHS" in joined, "the y scale line is gone"
    assert "isqrt_i(sx * sx + sy * sy)" in joined, (
        "the sqrt no longer operates on the scaled components (BUG-003)"
    )
    assert "isqrt_i(x * x + y * y)" not in joined, "BUG-003 is back: scaling after the sqrt"


def test_normalized_milli_rounds_after_scaling() -> None:
    body = _normalized_body(_gd_source())
    joined = " ".join(body)

    assert "div_round(sx * THOUSANDTHS, length)" in joined
    assert "div_round(sy * THOUSANDTHS, length)" in joined


def test_the_early_returns_are_both_present() -> None:
    """The zero vector and the zero-length guard: removing either divides by zero."""
    body = _normalized_body(_gd_source())
    joined = " ".join(body)

    assert "if is_zero():" in joined
    assert "if length == 0:" in joined


def test_isqrt_is_newtons_method_not_a_float_square_root() -> None:
    body = _code_lines(_gd_source())
    start = next(i for i, line in enumerate(body) if line.startswith("static func isqrt_i"))
    end = next(i for i in range(start + 1, len(body)) if body[i].startswith("static func "))
    joined = " ".join(body[start:end])

    assert "sqrt(" not in joined.replace("isqrt_i(", ""), "isqrt uses a float square root"
    assert "while next < current:" in joined, "the Newton loop is gone"
    assert "next = idiv(current + idiv(value, current), 2)" in joined


def test_division_is_explicit_and_truncating() -> None:
    body = _code_lines(_gd_source())
    start = next(i for i, line in enumerate(body) if line.startswith("static func idiv"))
    end = next(i for i in range(start + 1, len(body)) if body[i].startswith("static func "))
    joined = " ".join(body[start:end])

    assert "if numerator >= 0:" in joined, "negative numerators are not handled"
    assert "-numerator" in joined, "a negative numerator truncates the wrong way"


# -- the file describes itself honestly -----------------------------------


def test_the_source_is_parsed_not_guessed() -> None:
    """What this test file can and cannot promise.

    It reads the real `.gd` and checks that the operations `vec.py` relies on are
    present with the right shape. It **cannot** execute GDScript: Godot is not
    available in this environment (B-01). So the honest guarantee is "the port still
    contains the arithmetic it was written to contain", not "the port runs".
    """
    assert GD.exists()
    assert len(_code_lines(_gd_source())) > 40, "the .gd file looks truncated"


def test_a_float_vector_type_is_not_used_for_positions() -> None:
    source = _gd_source()
    assert "Vector2" not in source, "a float vector type would make replays diverge"


def test_no_float_literals_in_the_code() -> None:
    code = "\n".join(_code_lines(_gd_source()))
    assert not re.search(r"\b\d+\.\d+\b", code), "the port contains a float literal"


# -- numeric parity, by translating the .gd and running it -------------------
#
# The structural tests above can prove "the sqrt comes before the scale". They cannot
# prove the numbers. `tests/gd_subset.py` translates the actual `.gd` text into Python so
# both implementations can be run side by side. These tests use it.


def _gd_vec():
    from tests import gd_subset

    return gd_subset.load(GD)["Vec2i"]


def test_the_translated_port_matches_the_python_original() -> None:
    GdVec = _gd_vec()
    for x, y in [
        (0, 0), (1, 0), (0, 1), (-1, 0), (0, -1), (1, 1), (-1, -1), (3, 4),
        (1000, 1000), (-1000, 1000), (7, -11), (16, 0), (0, -16), (999, 1),
    ]:
        py, gd = Vec2(x, y), GdVec(x, y)
        assert (gd.x, gd.y) == (py.x, py.y), f"constructor diverged at {(x, y)}"
        assert gd.length_sq() == py.length_sq(), f"length_sq diverged at {(x, y)}"
        assert gd.is_zero() == py.is_zero(), f"is_zero diverged at {(x, y)}"
        assert (gd.axis_sign().x, gd.axis_sign().y) == (
            py.axis_sign().x, py.axis_sign().y
        ), f"axis_sign diverged at {(x, y)}"
        normalised, expected = gd.normalized_milli(), py.normalised_milli()
        assert (normalised.x, normalised.y) == (
            expected.x, expected.y
        ), f"normalised_milli diverged at {(x, y)}"
        assert gd.to_dict() == py.to_dict()
        assert (gd.add(GdVec(1, 2)).x, gd.add(GdVec(1, 2)).y) == (
            (py + Vec2(1, 2)).x, (py + Vec2(1, 2)).y
        )


def test_random_vectors_normalise_identically() -> None:
    import random

    GdVec = _gd_vec()
    rng = random.Random(2026)
    for _ in range(4000):
        x, y = rng.randint(-5000, 5000), rng.randint(-5000, 5000)
        gd, py = GdVec(x, y).normalized_milli(), Vec2(x, y).normalised_milli()
        assert (gd.x, gd.y) == (py.x, py.y), f"diverged at {(x, y)}"


def test_integer_helpers_match_their_python_originals() -> None:
    import random

    from tools.aether_sim.vec import _div_round, _isqrt

    GdVec = _gd_vec()
    rng = random.Random(7)

    for value in [0, 1, 2, 3, 4, 8, 15, 16, 17, 10**6, 10**9 - 1] + [
        rng.randint(0, 10**9) for _ in range(200)
    ]:
        assert GdVec.isqrt_i(value) == _isqrt(value), f"isqrt diverged at {value}"

    for _ in range(2000):
        numerator, denominator = rng.randint(-10**6, 10**6), rng.randint(1, 1000)
        # `idiv` truncates toward zero, which is *not* Python's floor division for
        # negatives; compare against an explicit truncation.
        truncating = -(-numerator // denominator) if numerator < 0 else numerator // denominator
        assert GdVec.idiv(numerator, denominator) == truncating
        assert GdVec.div_round(numerator, denominator) == _div_round(numerator, denominator)


def test_the_bug_003_mutation_still_fails_now_that_numbers_are_checked() -> None:
    """Reintroduce the historical bug in a copy and require numeric divergence."""
    from tests import gd_subset

    source = GD.read_text(encoding="utf-8")
    # BUG-003: take the sqrt of the raw vector and scale afterwards. For (3, 4) this is
    # arithmetically identical, which is why the bug survived review; the divergence is
    # where the integer sqrt truncates, e.g. (1, 1).
    mutated = source.replace(
        "var length: int = isqrt_i(sx * sx + sy * sy)",
        "var length: int = isqrt_i(x * x + y * y)",
    ).replace(
        "div_round(sx * THOUSANDTHS, length),\n\t\tdiv_round(sy * THOUSANDTHS, length)",
        "div_round(x * THOUSANDTHS, length),\n\t\tdiv_round(y * THOUSANDTHS, length)",
    )
    assert mutated != source, "the lines this test mutates are gone"

    cls = gd_subset.load_source(mutated, "<mutant>")
    diverged = []
    for xy in [(1, 1), (1, 2), (2, 1), (3, 3), (5, 5), (1, 0)]:
        gd, py = cls(*xy).normalized_milli(), Vec2(*xy).normalised_milli()
        if (gd.x, gd.y) != (py.x, py.y):
            diverged.append((xy, (gd.x, gd.y), (py.x, py.y)))
    assert diverged, "the mutation did not change any result: the test is worthless"
    # The diagonal is the case BUG-003 is named after: unscaled, (1,1) normalises to
    # (1000,1000), which is sqrt(2) times longer than the axis unit vector.
    assert ((1, 1), (1000, 1000), (707, 707)) in diverged
