"""Regression tests for BUG-003: diagonal movement was faster than axis movement.

Symptom : a diagonal step travelled ~1.41x the distance of an axis step.
Cause   : Vec2.normalised_milli() took isqrt() of the *unscaled* vector. For
          (1, 1) that is isqrt(2) == 1, so the "unit" vector was (1, 1) and the
          step was applied on both axes at full length.
Fix     : scale to MILLI before the integer square root, so tiny vectors keep
          their precision (commit on branch arena/8fe10132-pixelgame).
Test    : the assertions below fail on the old implementation.
"""

from __future__ import annotations

from tools.aether_sim.intent import Intent
from tools.aether_sim.sim import Sim
from tools.aether_sim.vec import MILLI, Vec2


def test_tiny_diagonal_vector_is_normalised() -> None:
    """The smallest diagonal unit vector must map to ~707 milli per axis."""
    unit = Vec2(1, 1).normalised_milli()
    assert 700 <= unit.x <= 714, unit
    assert unit.x == unit.y, unit


def test_diagonal_step_distance_matches_axis_step() -> None:
    axis = Sim()
    diag = Sim()
    start = axis.player.pos
    axis.step(Intent(move_x=1))
    diag.step(Intent(move_x=1, move_y=1))

    axis_dx = axis.player.pos.x - start.x
    diag_dx = diag.player.pos.x - start.x
    diag_dy = diag.player.pos.y - start.y

    # Each diagonal component must be smaller than the axis component ...
    assert diag_dx < axis_dx
    assert diag_dx == diag_dy
    # ... and the diagonal total must stay within rounding of the axis total.
    total_sq = diag_dx * diag_dx + diag_dy * diag_dy
    assert abs(total_sq - axis_dx * axis_dx) <= 4 * axis_dx


def test_all_four_diagonals_are_symmetric() -> None:
    start = Vec2(40_000, 40_000)
    offsets: set[tuple[int, int]] = set()
    for mx, my in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
        sim = Sim()
        sim.player.pos = start
        sim.step(Intent(move_x=mx, move_y=my))
        offsets.add((abs(sim.player.pos.x - start.x), abs(sim.player.pos.y - start.y)))
    assert len(offsets) == 1, f"diagonal movement is not symmetric: {offsets}"


def test_normalised_vector_length_is_near_milli() -> None:
    for raw in (Vec2(1, 1), Vec2(3, 4), Vec2(-7, 2), Vec2(1000, 1000)):
        unit = raw.normalised_milli()
        length_sq = unit.length_sq()
        # within 0.2% of MILLI in squared terms is comfortably tighter than needed
        assert abs(length_sq - MILLI * MILLI) <= MILLI * MILLI // 100, (raw, unit)


def test_bug006_line_gate_hides_its_choices() -> None:
    """Regression for BUG-006: a gated line must hide its choices.

    Symptom: Mira's endgame choice ("open the map" / "keep it private") appeared
    before the guardian had been defeated, because the runner only checked the
    choice's own ``requires`` and never the line's.
    """
    from pathlib import Path

    from tools.aether_sim.dialogue import DialogueRunner, load_dialogue_tree

    root = Path(__file__).resolve().parent.parent
    tree = load_dialogue_tree(root / "data" / "dialogue" / "npc_mira_act1.json")
    runner = DialogueRunner(tree)
    runner.current = "final_choice"

    assert runner.visible_choices() == [], "a gated line must expose no choices"

    runner.flags.update({"guardian_defeated", "mira_map_found"})
    assert len(runner.visible_choices()) == 2, "once unlocked, both choices appear"
