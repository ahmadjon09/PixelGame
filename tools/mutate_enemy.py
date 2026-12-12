"""Mutation run for `scripts/logic/enemy.gd` (P1-08).

Each mutant breaks one rule of the ported state machine. The parity suite must fail on it;
a surviving mutant means the test around that rule is decoration. Every mutant is restored
in `finally`, and each pytest run is bounded by `subprocess` — the P1-07 lesson was that a
hanging mutant can take the whole script down and leave the tree broken.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TARGET = REPO / "scripts" / "logic" / "enemy.gd"

#: (name, old text, new text) — each `old` must appear exactly once.
MUTANTS: list[tuple[str, str, str]] = [
    (
        "idle never yields to patrol",
        "elif state == AiState.IDLE and state_ticks > IDLE_TICKS_BEFORE_PATROL:",
        "elif state == AiState.IDLE and state_ticks > IDLE_TICKS_BEFORE_PATROL * 10:",
    ),
    (
        "aggro doubles the sight radius",
        "var can_see: bool = distance_sq <= profile.sight_milli * profile.sight_milli",
        "var can_see: bool = distance_sq <= 4 * profile.sight_milli * profile.sight_milli",
    ),
    (
        "line of sight is never consulted",
        "\tif can_see and world != null:\n"
        "\t\tcan_see = Sight.has_line_of_sight(world, body_pos, player_pos)",
        "\tif false and world != null:\n"
        "\t\tcan_see = Sight.has_line_of_sight(world, body_pos, player_pos)",
    ),
    (
        "telegraph lands one tick late",
        "if telegraph_ticks_left <= 0:",
        "if telegraph_ticks_left <= -1:",
    ),
    (
        "recover never returns to chase",
        "_enter(AiState.CHASE if in_sight else AiState.IDLE)",
        "_enter(AiState.IDLE)",
    ),
    (
        "a chasing enemy never gives up",
        "\t\t\tif lost:\n"
        '\t\t\t\t_enter(AiState.IDLE)\n'
        '\t\t\t\tevents.append("enemy_lost_player")',
        "\t\t\tif false:\n"
        '\t\t\t\t_enter(AiState.IDLE)\n'
        '\t\t\t\tevents.append("enemy_lost_player")',
    ),
    (
        "a dead enemy announces itself twice",
        "\tif not vitals.alive:\n"
        "\t\tif state != AiState.DEAD:\n"
        "\t\t\tstate = AiState.DEAD\n"
        '\t\t\tevents.append("enemy_died")\n'
        "\t\treturn events",
        "\tif not vitals.alive:\n"
        "\t\tstate = AiState.DEAD\n"
        '\t\tevents.append("enemy_died")\n'
        "\t\treturn events",
    ),
    (
        "the chase step is unbounded",
        "var move := Vector2i(_clamp(dx, step), _clamp(dy, step))",
        "var move := Vector2i(dx, dy)",
    ),
    (
        "patrol never reverses at the end of the route",
        "\t\tif patrol_index >= last:\n\t\t\tpatrol_direction = -1",
        "\t\tif patrol_index >= last:\n\t\t\tpatrol_direction = 1",
    ),
    (
        "a blocked patrol does not skip its waypoint",
        "\t\t\tpatrol_index = (patrol_index + 1) % route.size()",
        "\t\t\tpatrol_index = patrol_index",
    ),
    (
        "the patrol pause is ignored",
        "\tif patrol_pause > 0:\n\t\tpatrol_pause -= 1\n\t\treturn events",
        "\tif patrol_pause > 0:\n\t\tpatrol_pause -= 1",
    ),
    (
        "an attack does not start its cooldown",
        "\t\t\tcooldown = profile.attack_cooldown_ticks",
        "\t\t\tcooldown = 0",
    ),
]


def run_pytest() -> int:
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_enemy_parity.py", "-x", "-q"],
        cwd=REPO,
        capture_output=True,
        text=True,
        timeout=180,
    )
    return result.returncode


def main() -> int:
    original = TARGET.read_text(encoding="utf-8")
    survivors: list[str] = []
    try:
        for name, old, new in MUTANTS:
            if original.count(old) != 1:
                print(f"SKIP  {name}: anchor appears {original.count(old)} times")
                continue
            TARGET.write_text(original.replace(old, new, 1), encoding="utf-8")
            try:
                code = run_pytest()
            finally:
                TARGET.write_text(original, encoding="utf-8")
            verdict = "caught" if code != 0 else "SURVIVED"
            if code == 0:
                survivors.append(name)
            print(f"{verdict:9} {name}")
    finally:
        TARGET.write_text(original, encoding="utf-8")

    print()
    if survivors:
        print(f"{len(survivors)} survivor(s): {survivors}")
        return 1
    print(f"all {len(MUTANTS)} mutants caught")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
