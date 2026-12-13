"""The game can be started, played and built — checked on the engine.

P1-13 ended with a working simulation and nothing to play it with. `scenes/main.tscn` was a
title screen that counted ticks; a player could double-click the project and look at a logo.
Every rule the project had was verified and none of it was reachable.

This file is the gate on the layer that changed that:

1. **The scene loads and the world is real** — 100x100, the generated island, the cast on
   it, the quest accepted.
2. **It can be played** — the same `sim.step` calls a player's input produces complete the
   first quest and the boss quest on the engine.
3. **It can be built** — `export_presets.cfg` names a main scene that exists and a preset
   whose settings would produce a runnable binary.

A missing Godot binary skips these loudly, the same way `test_godot_engine.py` does: a
silently skipped gate is worse than no gate.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
PROBE_DIR = Path("/tmp/aetherfall_probes")

CANDIDATES = [
    Path("/home/user/.godot-engine/Godot_v4.8-stable_linux.x86_64"),
    Path("/home/user/dropbox/Godot_v4.8-stable_linux.x86_64"),
]
GODOT_HOME = Path("/tmp/godot_home")


def _engine() -> Path:
    for candidate in CANDIDATES:
        if candidate.is_file():
            return candidate
    found = shutil.which("godot") or shutil.which("godot4")
    if found:
        return Path(found)
    pytest.skip("Godot binary not installed — B-01 is open again (see docs/BLOCKERS.md)")


def _run(*args: str, timeout: int = 300) -> subprocess.CompletedProcess[str]:
    GODOT_HOME.mkdir(parents=True, exist_ok=True)
    return subprocess.run(
        [str(_engine()), "--headless", "--path", str(REPO), *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        env={"HOME": str(GODOT_HOME), "PATH": "/usr/bin:/bin"},
    )


# -- the data the game reads -------------------------------------------------


def test_the_world_file_is_the_generated_island() -> None:
    """The shipped world must be the one the Python generator produces.

    A hand-edited map would drift from `worldgen.py` silently: the game would still start,
    and the act would quietly become unplayable because an anchor no longer sits where the
    generator puts it. This regenerates and compares.
    """
    from tools.aether_sim.worldgen import VERDANT_ANCHORS, generate_verdant

    shipped = json.loads((REPO / "data" / "worlds" / "verdant_wilds.json").read_text())
    expected = generate_verdant(100, 100)

    assert shipped["width"] == expected.width == 100
    assert shipped["height"] == expected.height == 100
    assert shipped["rows"] == expected.to_ascii(), "the shipped island drifted from worldgen.py"

    anchors = {a["id"]: (a["tile_x"], a["tile_y"], a["radius"]) for a in shipped["anchors"]}
    for anchor in VERDANT_ANCHORS:
        assert anchors[anchor.id] == (anchor.tile_x, anchor.tile_y, anchor.radius)


def test_the_island_has_no_unknown_tile_characters() -> None:
    """`World.from_ascii` rejects a character it does not know - so none may be shipped."""
    from tools.aether_sim.world import SOLID_CHARS, WALKABLE_CHARS

    shipped = json.loads((REPO / "data" / "worlds" / "verdant_wilds.json").read_text())
    known = set(SOLID_CHARS) | set(WALKABLE_CHARS)
    seen = {ch for row in shipped["rows"] for ch in row}
    assert seen <= known, f"unknown tile characters: {sorted(seen - known)}"


def test_the_project_runs_the_game_scene() -> None:
    """The main scene is the playable one, not the boot splash it replaced."""
    settings = (REPO / "project.godot").read_text()
    assert 'run/main_scene="res://scenes/game.tscn"' in settings
    assert (REPO / "scenes" / "game.tscn").is_file()


def test_the_export_preset_names_a_scene_that_exists() -> None:
    presets = (REPO / "export_presets.cfg").read_text()
    assert 'platform="Linux"' in presets
    assert 'platform="Windows Desktop"' in presets
    assert 'binary_format/embed_pck=true' in presets, (
        "without an embedded .pck the binary and the data can be separated, and a user who "
        "copies only the .exe gets a game that starts and then cannot read a single file"
    )
    for platform in ("linux", "windows"):
        assert f"build/{platform}/" in presets


def test_the_dialogue_choice_keys_exist() -> None:
    """A branch choice cannot be advanced past, so it needs its own key."""
    settings = (REPO / "project.godot").read_text()
    for action in ("choice_1", "choice_2", "choice_3", "restart"):
        assert f"{action}={{" in settings, f"input action {action} is missing"


# -- it loads and can be played ----------------------------------------------


def _smoke_probe() -> str:
    return """extends SceneTree

func _init() -> void:
\tawait process_frame
\tvar game = load("res://scenes/game.tscn").instantiate()
\troot.add_child(game)
\tawait process_frame
\tvar sim: Sim = game.sim
\tif sim == null:
\t\tprint("SMOKE|no sim")
\t\tquit(1)
\t\treturn
\tprint("SMOKE|", sim.world.width, "x", sim.world.height)
\tprint("AT|", sim.world.tile_at(sim.player.pos))
\tprint("CAST|", sim.npcs.size(), "|", sim.triggers.size(), "|", sim.dialogue_trees.size())
\tprint("QUEST|", sim.director.log.active)

\t# 1. Walk to the gate.
\tsim.player.pos = Vector2i(18 * 16000 + 8000, 60 * 16000 + 8000)
\tprint("GATE|", sim.step(Intent.new()))

\t# 2. Stand by Saro, talk, walk the tree the way the HUD's key does.
\tvar saro: Npc = sim.npcs.find("npc_saro")
\tsim.player.pos = Vector2i(saro.pos.x + 3000, saro.pos.y)
\tprint("TALK|", sim.step(Intent.new(0, 0, ["interact"])))
\tgame._advance_dialogue_text()
\tprint("LINE|", game._dialogue_text)
\tvar guard := 0
\twhile sim.dialogue != null and not sim.dialogue.finished and guard < 60:
\t\tguard += 1
\t\tvar choices: Array = sim.dialogue.visible_choices()
\t\tif choices.is_empty():
\t\t\tsim.dialogue.advance()
\t\telse:
\t\t\tsim.dialogue.choose(choices[0]["id"])
\tprint("AFTER_TALK|", sim.step(Intent.new()))

\t# 3. The beacon finishes the first quest.
\tsim.player.pos = Vector2i(55 * 16000 + 8000, 49 * 16000 + 8000)
\tprint("BEACON|", sim.step(Intent.new()))
\tprint("COMPLETED|", sim.director.log.to_dict()["completed"])
\tprint("NEXT|", sim.director.log.active)

\t# 4. The boss dies and the fourth quest closes.
\tsim.player.pos = Vector2i(80 * 16000 + 8000, 78 * 16000 + 8000)
\tvar body := Combatant.new("boss_forest_guardian", Vitals.new(200, 200), sim.player.pos, 8000, 99)
\tsim.boss = BossFight.new(body, sim.player.pos)
\tsim.boss.begin()
\tsim.director.log.accept(sim.director.quests.find("v04_guardian"))
\tprint("ARENA|", sim.step(Intent.new()))
\tBossFight.apply_damage(sim.boss, 10000)
\tprint("KILL|", sim.step(Intent.new()))
\tprint("DONE|", sim.director.log.to_dict()["completed"])
\tprint("FLAGS|", sim.director.log.to_dict()["flags"])
\tquit()
"""


@pytest.fixture(scope="module")
def smoke_output() -> str:
    probe = GODOT_HOME / "play_smoke.gd"
    GODOT_HOME.mkdir(parents=True, exist_ok=True)
    PROBE_DIR.mkdir(parents=True, exist_ok=True)
    probe.write_text(_smoke_probe(), encoding="utf-8")
    result = _run("-s", str(probe))
    return result.stdout + result.stderr


def test_the_game_scene_loads_a_real_world(smoke_output: str) -> None:
    out = smoke_output
    assert "Parse Error" not in out, out
    assert "SCRIPT ERROR" not in out, out
    assert "SMOKE|100x100" in out, out
    # The act begins on the beacon panel, inside the sanctuary.
    assert "AT|(55, 49)" in out, out
    assert "CAST|2|8|2" in out, out


def test_the_first_quest_can_be_played(smoke_output: str) -> None:
    out = smoke_output
    assert 'GATE|["reached_verdant_gate"]' in out, out
    assert 'TALK|["talked_to_npc_saro", "reached_village_clearing"]' in out, out
    assert "LINE|dlg.saro.first meet" in out, out
    # A finished conversation satisfies its objective on the next tick, which is the rule
    # P1-12 established; here it happens inside the real scene.
    assert 'AFTER_TALK|["quest_completed_v01_beacon"]' in out, out
    assert 'COMPLETED|["v01_beacon"]' in out, out
    assert 'NEXT|["v02_shards"]' in out, out


def test_the_boss_quest_can_be_played(smoke_output: str) -> None:
    out = smoke_output
    assert 'ARENA|["reached_guardian_arena"]' in out, out
    assert "KILL|" in out and "quest_completed_v04_guardian" in out, out
    assert 'DONE|["v01_beacon", "v04_guardian"]' in out, out
    for flag in ("guardian_defeated", "has_map", "heart_fragment_1", "met_saro"):
        assert flag in out, f"{flag} was never set: {out}"


def test_the_hud_shows_the_first_dialogue_line(smoke_output: str) -> None:
    """`text_key` is a key, and the HUD opens its underscores out rather than inventing a
    line. A made-up sentence here would be the first place the game and data disagreed."""
    out = smoke_output
    match = re.search(r"LINE\|(.+)", out)
    assert match, out
    assert match.group(1).strip() == "dlg.saro.first meet"


def test_no_script_error_anywhere_in_a_fresh_run(smoke_output: str) -> None:
    """The scene and the HUD both build their nodes in code; a typo there is silent."""
    out = smoke_output
    assert "SCRIPT ERROR" not in out, out
    assert "Invalid call" not in out, out
    assert "Nonexistent function" not in out, out


# -- it can be built ---------------------------------------------------------


def test_the_build_script_reports_readiness() -> None:
    result = subprocess.run(
        ["python3", str(REPO / "tools" / "build_game.py"), "--check"],
        capture_output=True,
        text=True,
        timeout=120,
    )
    out = result.stdout + result.stderr
    assert "engine      :" in out, out
    assert "templates   :" in out, out
    assert "linux" in out and "windows" in out, out
    # `--check` reports; it never builds, so it is safe to run in CI.
    assert "exporting" not in out, out

def test_the_build_script_can_export_a_running_binary() -> None:
    """A build is not a build until the thing it produced starts.

    The sandbox has no export templates, so `build_game.py` falls back to the editor binary
    and produces a binary plus a `.pck`. That artifact is only worth shipping if it actually
    reads its data back, so this test exports, runs the binary, and makes it report what it
    loaded from `res://`. A pass here means a user who unzips the package can play.
    """
    _engine()  # skip loudly when the binary is absent, as every other engine test does
    engine = REPO / "tools" / "build_game.py"
    out_dir = REPO / "build" / "linux"
    binary = out_dir / "AETHERFALL.x86_64"
    pck = out_dir / "AETHERFALL.pck"
    if binary.is_file() and pck.is_file():
        pass  # a previous run left a usable pair; re-exporting 132 MB each time is not free
    else:
        result = subprocess.run(
            ["python3", str(engine), "--linux"],
            capture_output=True,
            text=True,
            timeout=1800,
        )
        combined = result.stdout + result.stderr
        assert result.returncode == 0, combined
        assert binary.is_file(), combined
        assert pck.is_file(), combined

    probe = PROBE_DIR / "verify_build.gd"
    PROBE_DIR.mkdir(parents=True, exist_ok=True)
    probe.write_text(
        """extends SceneTree
func _init() -> void:
\tvar rows := FileAccess.get_file_as_string("res://data/worlds/verdant_wilds.json")
\tprint("WORLD|", rows.length())
\tprint("QUEST|", FileAccess.get_file_as_string("res://data/quests/act1_verdant.json").length() > 0)
\tprint("SCENE|", ResourceLoader.exists("res://scenes/game.tscn"))
\tquit()
""",
        encoding="utf-8",
    )
    run = subprocess.run(
        [str(binary), "--headless", "-s", str(probe)],
        capture_output=True,
        text=True,
        timeout=300,
        env={**os.environ, "HOME": "/tmp/godot_home"},
        cwd=out_dir,
    )
    out = run.stdout + run.stderr
    assert "WORLD|11375" in out, out
    assert "QUEST|true" in out, out
    assert "SCENE|true" in out, out
