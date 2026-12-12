"""P1-03: the GDScript `Vitals` port agrees with `tools/aether_sim/vitals.py`.

The parity method is the one `tests/gd_subset.py` exists for: the **text of
`scripts/logic/vitals.gd`** is translated to Python by mechanical syntax rules and then
executed next to the original Python class. Both receive the same randomly generated
sequence of operations, and every return value, every public field and the `events` list
must match after every step.

What that proves: the arithmetic and control flow written in the `.gd` file are the same
as `vitals.py`. Flip a comparison, change a constant, drop an assignment — the two
implementations diverge and a test fails.

What it does not prove: that Godot parses or runs the file (B-01 — no binary). This is
stated again in `test_the_limitations_are_written_down` so the claim is not over-read.

The second half of the suite is the one that found a real defect: **GDScript strips
`assert()` from release exports**, so every guard is re-checked with the asserts deleted.
"""

from __future__ import annotations

import random
import re

import pytest

from tests import gd_subset
from tools.aether_sim import vitals as pyvitals

GD = "scripts/logic/vitals.gd"

#: Operations that take a numeric argument.
_WITH_ARG = ("take_damage", "heal", "spend_stamina")


@pytest.fixture(scope="module")
def GdVitals():
    """The `Vitals` class as *translated from the .gd file*, not as re-implemented."""
    return gd_subset.load(GD)["Vitals"]


def _release(source: str) -> str:
    """The file as a release export runs it: GDScript strips every `assert(...)` line.

    This is not hypothetical. `assert()` is compiled out of release builds, so a guard
    written only as an assert protects the editor and nobody else.
    """
    return "\n".join(
        line for line in source.splitlines() if not re.match(r"^\s*assert\(", line)
    )


@pytest.fixture(scope="module")
def GdVitalsRelease():
    """The same class with every `assert` stripped — what a release export ships."""
    return gd_subset.load_source(_release(open(GD, encoding="utf-8").read()), "<release>")


def _state(v: object) -> tuple[object, ...]:
    return (
        v.health, v.max_health, v.stamina, v.max_stamina,
        v.invulnerable_ticks, v.alive, tuple(v.events),
    )


# -- constants ---------------------------------------------------------------


@pytest.mark.parametrize(
    "name",
    [
        "I_FRAMES_TICKS", "SPRINT_DRAIN_PER_TICK", "DASH_COST",
        "STAMINA_REGEN_PER_TICK", "ATTACK_COST", "ATTACK_COOLDOWN_TICKS",
    ],
)
def test_every_balance_constant_matches(GdVitals, name: str) -> None:
    assert getattr(GdVitals, name) == getattr(pyvitals, name), (
        f"{name} drifted between vitals.py and vitals.gd"
    )


def test_the_constant_set_is_complete() -> None:
    """A constant added to Python but not to the port is a silent divergence."""
    py_consts = {
        n for n in dir(pyvitals)
        if n.isupper() and isinstance(getattr(pyvitals, n), int)
    }
    gd_source = open(GD, encoding="utf-8").read()  # noqa: SIM115
    missing = {n for n in py_consts if f"const {n}" not in gd_source}
    assert not missing, f"constants in vitals.py absent from the port: {sorted(missing)}"


# -- differential fuzz -------------------------------------------------------


def test_a_full_bar_of_attacks_matches(GdVitals) -> None:
    """The P4-08 scenario, run on both implementations."""
    py, gd = pyvitals.Vitals(), GdVitals()

    for _ in range(30):
        for v in (py, gd):
            v.tick()
        assert _state(py) == _state(gd)

    assert py.spend_stamina(pyvitals.ATTACK_COST) == gd.spend_stamina(
        GdVitals.ATTACK_COST
    ) is True


def test_damage_i_frames_and_death_match(GdVitals) -> None:
    py, gd = pyvitals.Vitals(), GdVitals()

    for tick in range(60):
        assert py.take_damage(4) == gd.take_damage(4), f"diverged at tick {tick}"
        assert _state(py) == _state(gd), f"diverged at tick {tick}"
        py.tick()
        gd.tick()
        assert _state(py) == _state(gd)


def test_healing_matches(GdVitals) -> None:
    py, gd = pyvitals.Vitals(), GdVitals()
    py.take_damage(37)
    gd.take_damage(37)

    for amount in (1, 10, 500, 0):
        assert py.heal(amount) == gd.heal(amount)
        assert _state(py) == _state(gd)


def _fuzz(seed: int, GdVitals, ops: int = 80) -> None:
    rng = random.Random(seed)
    py, gd = pyvitals.Vitals(), GdVitals()

    for step in range(ops):
        op = rng.choice(list(_WITH_ARG) + ["tick", "tick", "tick", "regen_stamina"])
        arg = rng.choice([0, 1, 4, 8, 60, 150, 999, 5000])
        sprinting = rng.choice([True, False])

        try:
            if op in _WITH_ARG:
                expected = getattr(py, op)(arg)
            elif op == "tick":
                expected = py.tick(sprinting)
            else:
                expected = getattr(py, op)()
            raised = False
        except pyvitals.VitalsError:
            expected, raised = None, True

        try:
            if op in _WITH_ARG:
                actual = getattr(gd, op)(arg)
            elif op == "tick":
                actual = gd.tick(sprinting)
            else:
                actual = getattr(gd, op)()
            gd_raised = False
        except AssertionError:
            # The debug build's `assert` fires where Python raises. The release build
            # does not have it, which is why refusals must also be state guarantees;
            # `test_release_build_sessions_agree` runs the same fuzz without the asserts.
            actual, gd_raised = None, True

        message = f"seed {seed} step {step} {op}({arg})"

        if raised:
            # Python refused; the port must refuse too, and say why in the event log.
            assert gd_raised or "refused" in " ".join(gd.events), (
                message + " was accepted by the port"
            )
            continue
        assert not gd_raised, message + " was refused by the port but accepted by Python"

        assert expected == actual, message
        # `tick` and `regen_stamina` deliberately leave the event log alone, so compare
        # only the fields for those.
        if op in _WITH_ARG:
            assert _state(py) == _state(gd), message
        else:
            assert _state(py)[:6] == _state(gd)[:6], message


@pytest.mark.parametrize("seed", range(40))
def test_random_sessions_agree(seed: int, GdVitals) -> None:
    _fuzz(seed, GdVitals)


@pytest.mark.parametrize("seed", range(25))
def test_release_build_sessions_agree(seed: int, GdVitalsRelease) -> None:
    """The same comparison with every assert removed: the build players actually run."""
    _fuzz(seed, GdVitalsRelease)


def test_the_fuzz_actually_reaches_death_and_refusals() -> None:
    """A fuzz that never dies or never gets refused proves almost nothing.

    This is the coverage claim behind `test_random_sessions_agree`, measured rather than
    assumed: if the operation mix drifts so deaths stop happening, the fuzz would keep
    passing while silently testing nothing interesting.
    """
    from collections import Counter

    seen: Counter[str] = Counter()
    for seed in range(40):
        rng = random.Random(seed)
        v = pyvitals.Vitals()
        for _ in range(80):
            op = rng.choice(list(_WITH_ARG) + ["tick", "tick", "tick", "regen_stamina"])
            arg = rng.choice([0, 1, 4, 8, 60, 150, 999, 5000])
            try:
                if op in _WITH_ARG:
                    getattr(v, op)(arg)
                else:
                    getattr(v, op)()
            except pyvitals.VitalsError:
                pass
            seen.update(v.events)

    assert seen["died"] > 0, "the fuzz never killed the player"
    assert seen["damage_ignored_iframes"] > 0, "i-frames were never exercised"
    assert seen["damage_ignored_dead"] > 0, "damage never landed on a corpse"
    assert seen["healed"] > 0, "healing was never exercised"
    assert seen["stamina_empty"] > 0, "stamina never ran out"


# -- the specific rules that matter -----------------------------------------


def test_damage_returns_what_was_taken_not_what_was_asked(GdVitals) -> None:
    """health 10, damage 50 -> 10 lost, not 50. `Sim.hits` records health_lost."""
    for cls in (pyvitals.Vitals, GdVitals):
        v = cls()
        v.health = 10
        assert v.take_damage(50) == 10
        assert v.health == 0 and v.alive is False


def test_i_frames_are_set_after_a_landed_hit(GdVitals) -> None:
    for cls in (pyvitals.Vitals, GdVitals):
        v = cls()
        v.take_damage(1)
        assert v.invulnerable_ticks == pyvitals.I_FRAMES_TICKS
        assert v.take_damage(1) == 0
        assert "damage_ignored_iframes" in v.events


def test_a_dead_player_cannot_be_healed_by_any_build(GdVitals, GdVitalsRelease) -> None:
    """Python raises `VitalsError`; the port refuses with a logged no-op.

    GDScript has no exceptions and strips `assert` from release exports, so the refusal
    must be a state guarantee: the corpse stays a corpse in both builds.
    """
    for cls, raises in ((pyvitals.Vitals, True), (GdVitals, True), (GdVitalsRelease, False)):
        v = cls()
        v.health = 1
        v.take_damage(1)
        assert v.alive is False
        if raises:
            with pytest.raises((pyvitals.VitalsError, AssertionError)):
                v.heal(10)
        else:
            assert v.heal(10) == 0
        assert v.alive is False and v.health == 0


def test_negative_damage_cannot_heal_in_a_release_build(GdVitalsRelease) -> None:
    """The guard that matters most: `maxi(0, health - amount)` with a negative amount."""
    v = GdVitalsRelease()
    v.take_damage(30)
    before = v.health
    assert v.take_damage(-50) == 0
    assert v.health == before, "negative damage healed the player"
    assert "damage_refused_negative" in v.events


def test_the_tick_does_nothing_on_a_corpse(GdVitals) -> None:
    for cls in (pyvitals.Vitals, GdVitals):
        v = cls()
        v.health = 1
        v.take_damage(1)
        before = _state(v)
        v.tick()
        v.tick(sprinting=True)
        assert _state(v) == before


def test_scaled_fraction_is_truncating_integer_maths(GdVitals) -> None:
    for value in range(0, 100, 7):
        for maximum in (1, 3, 7, 100, 1000):
            assert GdVitals.scaled_fraction(value, maximum) == pyvitals.scaled_fraction(
                value, maximum
            ), f"diverged at {(value, maximum)}"


def test_to_dict_keys_and_values_match(GdVitals) -> None:
    py, gd = pyvitals.Vitals(), GdVitals()
    py.take_damage(13)
    gd.take_damage(13)
    assert gd.to_dict() == py.to_dict()


# -- the tests have to be able to fail --------------------------------------


def test_the_release_strip_actually_removes_guards() -> None:
    """A negative control: if `_release` removed nothing, the release fuzz proves nothing."""
    source = open(GD, encoding="utf-8").read()  # noqa: SIM115
    stripped = _release(source)
    code_only = "\n".join(
        line for line in source.splitlines() if not line.lstrip().startswith("#")
    )
    assert re.search(r"^\s*assert\(", code_only, re.M), "the file has no guards to strip"
    assert not re.search(r"^\s*assert\(", stripped, re.M), "the strip left guards behind"
    assert stripped.count("\n") < source.count("\n")


def test_the_source_is_read_not_transcribed() -> None:
    """If the `.gd` changes, the translated class changes: prove it by editing a copy."""
    text = open(GD, encoding="utf-8").read()  # noqa: SIM115
    mutated = text.replace("const I_FRAMES_TICKS: int = 20", "const I_FRAMES_TICKS: int = 21")
    assert mutated != text, "the constant this test mutates is no longer in the file"
    cls = gd_subset.load_source(mutated, "<mutant>")
    assert cls.I_FRAMES_TICKS == 21
    assert cls.I_FRAMES_TICKS != pyvitals.I_FRAMES_TICKS


def test_the_limitations_are_written_down() -> None:
    """The port must not claim Godot runs it."""
    source = open(GD, encoding="utf-8").read()  # noqa: SIM115
    assert "B-01" in source, "the port must say it has never been executed by Godot"
    assert "tests/test_vitals_parity.py" in source
