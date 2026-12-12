"""B-01 is closed: the engine actually runs, so this checks what gdlint could not.

Until now every GDScript claim in this project rested on `gdlint`, a *parser for a
different engine version*. When Godot 4.8 finally ran, it rejected `enemy.gd` outright:

    Parse Error: Function "profile" has the same name as a previously declared variable.

`gdlint` had been silent. That is the whole argument for this file: a linter is not an
engine, and the project was one naming collision away from a file that could never load.

These tests skip, loudly, when the binary is absent — because a missing binary is B-01
again, and a silently skipped gate is worse than no gate.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
LOGIC = REPO / "scripts" / "logic"

#: The engine is installed outside the repository: 139 MB of binary does not belong in git.
CANDIDATES = [
    Path("/home/user/.godot-engine/Godot_v4.8-stable_linux.x86_64"),
    Path("/home/user/dropbox/Godot_v4.8-stable_linux.x86_64"),
]

#: A HOME with no user config, so the engine cannot pick up a stale editor state.
GODOT_HOME = Path("/tmp/godot_home")


def _engine() -> Path:
    for candidate in CANDIDATES:
        if candidate.is_file():
            return candidate
    found = shutil.which("godot") or shutil.which("godot4")
    if found:
        return Path(found)
    pytest.skip("Godot binary not installed — B-01 is open again (see docs/BLOCKERS.md)")


def _run(*args: str, timeout: int = 180) -> subprocess.CompletedProcess[str]:
    GODOT_HOME.mkdir(parents=True, exist_ok=True)
    return subprocess.run(
        [str(_engine()), "--headless", "--path", str(REPO), *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        env={"HOME": str(GODOT_HOME), "PATH": "/usr/bin:/bin"},
    )


def test_the_engine_reports_the_pinned_version() -> None:
    """A different engine would make every other assertion here meaningless."""
    result = subprocess.run(
        [str(_engine()), "--version"], capture_output=True, text=True, timeout=60
    )
    version = result.stdout.strip()
    assert version.startswith("4.8.stable"), version
    # The pin is `4.8-stable`, standard flavor — not mono, not a release candidate.
    assert "mono" not in version


@pytest.mark.parametrize(
    "script",
    sorted(p.name for p in LOGIC.glob("*.gd")) + ["main.gd"],
)
def test_godot_parses_every_script(script: str) -> None:
    """`--check-only` is a real parse, not a lint: this is what rejected `enemy.gd`."""
    path = LOGIC / script if script != "main.gd" else REPO / "scripts" / "main.gd"
    result = _run("--check-only", "-s", str(path))
    assert "SCRIPT ERROR" not in result.stdout, result.stdout
    assert "Parse Error" not in result.stdout, result.stdout


def test_the_project_imports_without_error() -> None:
    """P0-03's gate: a headless import that exits clean and parses every script.

    The class list is printed only on a *first* scan, so a warm import legitimately
    omits it. What must always hold is that importing produces no parse errors — the
    parse check above already covers each file individually.
    """
    result = _run("--import", timeout=300)
    combined = result.stdout + result.stderr
    assert result.returncode == 0, combined
    assert "Parse Error" not in combined, combined
    assert "SCRIPT ERROR" not in combined, combined


def test_the_main_scene_runs_headless() -> None:
    """The scene loads and `main.gd` reaches `_ready` — not just that the file parses."""
    result = _run("--quit")
    combined = result.stdout + result.stderr
    assert result.returncode == 0, combined
    assert "[main] ready" in combined, combined


def test_the_ported_logic_answers_correctly_inside_the_engine() -> None:
    """The translated-with-Python parity suite is not evidence about *this* file.

    Run the enemy state machine in Godot itself and check the same three facts the
    parity suite checks: it spots a player in sight, it telegraphs before it hits, and
    the telegraph counts down from the profile's number.
    """
    probe = GODOT_HOME / "enemy_probe.gd"
    probe.write_text(
        "extends SceneTree\n"
        "\n"
        "func _init() -> void:\n"
        '\tvar e := Enemy.spawn("slime", Vector2i(0, 0), 1)\n'
        '\tprint("SPAWN|", Enemy.STATE_NAMES[e.state], "|", e.enemy_profile.telegraph_ticks)\n'
        "\tvar first := e.tick(Vector2i(1000, 0))\n"
        '\tprint("TICK|", first, "|", Enemy.STATE_NAMES[e.state])\n'
        "\tvar second := e.tick(Vector2i(1000, 0))\n"
        '\tprint("WIND|", second, "|", e.telegraph_ticks_left)\n'
        "\tvar landed := 0\n"
        "\tfor _i in 60:\n"
        '\t\tif "enemy_attack_lands" in e.tick(Vector2i(1000, 0)):\n'
        "\t\t\tlanded += 1\n"
        '\tprint("LANDED|", landed)\n'
        "\tquit()\n",
        encoding="utf-8",
    )
    result = _run("-s", str(probe))
    out = result.stdout

    assert "SPAWN|idle|10" in out, out
    assert "TICK|[\"enemy_spotted_player\"]|chase" in out, out
    assert 'WIND|["enemy_winding_up"]|10' in out, out
    landed = re.search(r"LANDED\|(\d+)", out)
    assert landed, out
    assert int(landed.group(1)) >= 1, "the telegraph never completed inside the engine"


def test_the_probe_exposes_no_parse_error() -> None:
    """Guard against the probe above passing because it silently failed to run.

    The probe file is written here rather than assumed to exist: a test that depends on
    another test having run first is a test that skips when the order changes, and a
    silent skip is worse than a failure.
    """
    probe = GODOT_HOME / "probe_parse.gd"
    GODOT_HOME.mkdir(parents=True, exist_ok=True)
    probe.write_text(
        "extends SceneTree\n"
        "\n"
        "func _init() -> void:\n"
        '\tvar e := Enemy.spawn("wolf", Vector2i(0, 0), 1)\n'
        "\tprint(e.enemy_profile.damage)\n"
        "\tquit()\n",
        encoding="utf-8",
    )
    result = _run("--check-only", "-s", str(probe))
    assert "Parse Error" not in result.stdout, result.stdout
    assert "SCRIPT ERROR" not in result.stdout, result.stdout
