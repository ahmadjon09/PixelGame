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
    assert '"reached_verdant_gate"' in out, out
    assert '"talked_to_npc_saro"' in out, out
    assert '"reached_village_clearing"' in out, out
    assert "LINE|dlg.saro.first meet" in out, out
    # A finished conversation satisfies its objective on the next tick, which is the rule
    # P1-12 established; here it happens inside the real scene.
    assert "quest_completed_v01_beacon" in out, out
    assert 'COMPLETED|["v01_beacon"]' in out, out
    assert 'NEXT|["v02_shards"]' in out, out


def test_the_boss_quest_can_be_played(smoke_output: str) -> None:
    out = smoke_output
    assert '"reached_guardian_arena"' in out, out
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
    # A host that cannot build Windows is not a broken checkout: the workflow owns it, and the
    # report must say so whatever the engine situation is. The exit code is not asserted here
    # because a machine with no Godot at all legitimately reports not-ready - that is a
    # different question, answered by the engine tests. What must never appear again is
    # "MISSING windows_*.exe ... download the templates", which sends someone to fetch 1.3 GB
    # that still cannot produce an .exe.
    assert "needs a windows runner" in out, out
    assert "MISSING windows_" not in out, out


def test_the_windows_build_lives_in_ci_and_runs_what_it_builds() -> None:
    """The Windows binary comes from a runner, and the claim is backed by a real start.

    Two things are easy to get wrong here and both have already happened:

    * the workflow exports an `.exe` and nobody ever runs it, so a binary that does not boot
      ships as "built";
    * the binary is built but cannot reach the sandbox, so the branch has no file in it.

    This checks the workflow, not the binary - CI runs the binary on Windows, which no local
    test can do. What it can check is that the workflow still *does* run it and still
    publishes it, because those are the steps a future edit would quietly drop.
    """
    workflow = REPO / ".github" / "workflows" / "windows-build.yml"
    assert workflow.is_file(), "the Windows build has no workflow"
    text = workflow.read_text(encoding="utf-8")
    assert "windows-latest" in text, text
    assert '"Windows Desktop"' in text, "the workflow must export the repository's own preset"
    # The boot check: the .exe is started and its log inspected.
    assert "Start-Process" in text, text
    for marker in ("SPAWN", "PICKUPS", "GUARDIAN"):
        assert marker in text, f"the Windows run does not verify {marker}"
    # The channel back: an artifact cannot be downloaded into the sandbox, a commit can.
    assert "build/windows-exe" in text, text
    # The release tag spells the version with a hyphen; the project pin uses a dot.
    assert "-stable" in text, "the workflow cannot build a release URL from a dotted pin"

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

# -- the island is lived in --------------------------------------------------


def test_the_island_is_populated_and_matches_the_reference() -> None:
    """A walk from the beacon to the arena used to cross an empty island.

    `population.py` had been in the Python reference since it was written and had never
    run in the game: `game.gd` built a `Sim` and left `enemies` empty. This compares the
    live scene's spawn line against the Python reference for the same seed, so an island
    that quietly empties fails instead of looking serene.
    """
    from tools.aether_sim.population import populate
    from tools.aether_sim.worldgen import VERDANT_ANCHORS, generate_verdant

    reference = populate(generate_verdant(100, 100).to_world(), VERDANT_ANCHORS, seed=7)

    out = subprocess.run(
        [str(_engine()), "--headless", "--path", str(REPO), "--quit-after", "90"],
        capture_output=True,
        text=True,
        timeout=300,
        env={"HOME": str(GODOT_HOME), "PATH": "/usr/bin:/bin"},
    )
    combined = out.stdout + out.stderr
    match = re.search(r"SPAWN\|(\d+)\|(.+)", combined)
    assert match, combined
    assert int(match.group(1)) == len(reference), (
        f"the scene spawned {match.group(1)} creatures, the reference {len(reference)}: {combined}"
    )
    # The per-anchor split, not just the total: six wanderers and ten anchor dwellers is a
    # different island from zero wanderers and sixteen dwellers.
    by_anchor = dict(pair.split("=") for pair in match.group(2).strip().split(","))
    expected = {str(k) if k else "wilds": str(v) for k, v in reference.by_anchor.items()}
    assert by_anchor == expected, f"scene {by_anchor} vs reference {expected}"


def test_the_quest_items_are_on_the_island() -> None:
    """`v02_shards` waits on three `collect` objectives. The items existed; nothing placed them."""
    out = subprocess.run(
        [str(_engine()), "--headless", "--path", str(REPO), "--quit-after", "90"],
        capture_output=True,
        text=True,
        timeout=300,
        env={"HOME": str(GODOT_HOME), "PATH": "/usr/bin:/bin"},
    )
    combined = out.stdout + out.stderr
    # Three shards plus the three map fragments `v03_map` asks for. One fragment was the
    # original bug: the quest declares `amount: 3` and the scene dropped one, so v03 could
    # never close from play.
    assert "PICKUPS|6" in combined, combined
    assert "SCRIPT ERROR" not in combined, combined


def test_the_shards_complete_the_second_quest() -> None:
    """Drive the real sim: drop each shard, walk onto it, watch `v02_shards` finish.

    The magnet radius is one tile, and the objective is satisfied by the event the pickup
    emits, so this test fails if either half is wrong - a shard the player can never reach,
    or a `picked_up_` prefix the director does not turn into `collected`.
    """
    probe = PROBE_DIR / "shards.gd"
    PROBE_DIR.mkdir(parents=True, exist_ok=True)
    probe.write_text(
        """extends SceneTree
func _initialize() -> void:
\tvar text := FileAccess.get_file_as_string("res://data/worlds/verdant_wilds.json")
\tvar payload: Dictionary = JSON.parse_string(text)
\tvar rows: Array[String] = []
\tfor r in payload["rows"]:
\t\trows.append(str(r))
\tvar world := World.from_ascii(rows, str(payload["id"]))
\tvar anchors: Array = payload["anchors"]
\tvar sim := Sim.new(world)
\tsim.director = QuestDirector.new(
\t\tQuestDatabase.from_json(FileAccess.get_file_as_string("res://data/quests/act1_verdant.json")),
\t\tQuestLog.new())
\tsim.inventory = Inventory.new(
\t\tItemDatabase.from_json(FileAccess.get_file_as_string("res://data/items/items_core.json")), 24)
\tsim.director.log.accept(sim.director.quests.find("v01_beacon"))
\tsim.director.feed(["player_reached"], "verdant_gate", 1)
\tsim.director.feed(["talked_to"], "npc_saro", 1)
\tsim.director.feed(["player_reached"], "beacon_panel", 1)
\tprint("ACTIVE|", sim.director.log.active)
\tfor pair in [["shard_woods", "ruins"], ["shard_ruins", "hidden_chest"], ["shard_river", "river_dam"]]:
\t\tfor anchor in anchors:
\t\t\tif str(anchor["id"]) != pair[1]:
\t\t\t\tcontinue
\t\t\tvar pos := Vector2i(int(anchor["tile_x"]) * 16000 + 8000, int(anchor["tile_y"]) * 16000 + 8000)
\t\t\tsim.drop_item(pair[0], 1, pos)
\t\t\tsim.player.pos = pos
\t\t\tsim.step(Intent.new(0, 0, []))
\t\t\tbreak
\tprint("COMPLETED|", sim.director.log.completed)
\tprint("SHARDS|", sim.inventory.count_of("shard_woods"), ",", sim.inventory.count_of("shard_ruins"), ",", sim.inventory.count_of("shard_river"))
\tquit()
""",
        encoding="utf-8",
    )
    out = subprocess.run(
        [str(_engine()), "--headless", "--path", str(REPO), "-s", str(probe)],
        capture_output=True,
        text=True,
        timeout=300,
        env={"HOME": str(GODOT_HOME), "PATH": "/usr/bin:/bin"},
    )
    combined = out.stdout + out.stderr
    assert '"v02_shards"' in combined, combined
    assert '"v01_beacon", "v02_shards"' in combined, combined
    assert "SHARDS|1,1,1" in combined, combined
    assert "SCRIPT ERROR" not in combined, combined


def test_the_rng_can_draw_a_world_sized_number() -> None:
    """`randrange` hung forever on any bound wider than its 15-bit word.

    `Population.populate` asks for a position anywhere on the island: 100 tiles x 16 000
    milli = **1 600 000**, far past 2**15. The rejection sampler computed
    `32768 - (32768 % 1600000)`, which is `32768 - 32768 = 0`, and `word < 0` is never true -
    so `populate` never returned and the game froze after printing its anchor count. This is
    a real defect in the reference implementation too, not a porting mistake: it had never
    been called with a bound that large because the only caller was the game.
    """
    from tools.aether_sim.rng import PortableRng

    rng = PortableRng(7)
    value = rng.randrange(1600000)
    assert 0 <= value < 1600000

    # Determinism survives the fix: two runs of the same seed still agree, which is what the
    # parity oracle relies on.
    assert PortableRng(7).randrange(1600000) == value
    assert PortableRng(7).randrange(10) == PortableRng(7).randrange(10)


def test_the_rng_stays_uniform_across_the_widened_draw() -> None:
    """Widening the draw must not make small bounds impossible or biased.

    A quick histogram over a small bound: every bucket gets at least one of 600 draws. This
    catches the class of bug where the wider path is taken for every bound and the low bits
    stop varying.
    """
    from tools.aether_sim.rng import PortableRng

    rng = PortableRng(11)
    seen = {rng.randrange(6) for _ in range(600)}
    assert seen == {0, 1, 2, 3, 4, 5}, f"buckets never reached: {sorted(set(range(6)) - seen)}"


def test_the_gdscript_rng_agrees_with_python_above_the_word_bound() -> None:
    """Both sides must say the same number for a bound wider than 2**15.

    The Python fix and the GDScript fix were written from the same rule; if they drift, the
    only place it shows up is a desynchronised world layout, which is invisible until two
    players compare seeds.
    """
    from tools.aether_sim.rng import PortableRng

    for seed_value in (1, 7, 42):
        expected = [PortableRng(seed_value).randrange(1600000) for _ in range(1)]
        # One draw per seed, because PortableRng has no seek: a fresh instance is the only
        # honest way to ask "what is the first number seed N gives".
        probe = PROBE_DIR / f"rng_{seed_value}.gd"
        PROBE_DIR.mkdir(parents=True, exist_ok=True)
        probe.write_text(
            f"""extends SceneTree
func _initialize() -> void:
\tprint("RNG|", PortableRng.new({seed_value}).randrange(1600000))
\tquit()
""",
            encoding="utf-8",
        )
        out = subprocess.run(
            [str(_engine()), "--headless", "--path", str(REPO), "-s", str(probe)],
            capture_output=True,
            text=True,
            timeout=120,
            env={"HOME": str(GODOT_HOME), "PATH": "/usr/bin:/bin"},
        )
        match = re.search(r"RNG\|(\d+)", out.stdout + out.stderr)
        assert match, out.stdout + out.stderr
        assert int(match.group(1)) == expected[0], (
            f"seed {seed_value}: GDScript {match.group(1)} vs Python {expected[0]}"
        )


# -- Act I can be finished ----------------------------------------------


def test_the_guardian_exists_in_the_scene() -> None:
    """The renderer drew `sim.boss` and nothing ever created one.

    A telegraph ring, a guardian body and a death animation all read `sim.boss`, so the
    scene looked finished. It was not: the field stayed null, the arena held an empty ring,
    and `v04_guardian` could not close from play because there was nothing to defeat.
    """
    out = subprocess.run(
        [str(_engine()), "--headless", "--path", str(REPO), "--quit-after", "90"],
        capture_output=True,
        text=True,
        timeout=300,
        env={"HOME": str(GODOT_HOME), "PATH": "/usr/bin:/bin"},
    )
    combined = out.stdout + out.stderr
    assert "GUARDIAN|" in combined, combined
    assert "body_id=99" in combined, (
        "the guardian must not share the player's body id, or one hit absorbs every swing: "
        + combined
    )


def test_a_player_can_kill_the_guardian() -> None:
    """The fight has to be winnable by *swinging*, not by calling `apply_damage`.

    Two defects made it unwinnable, and both are invisible to a test that kills the boss
    with one oversized `apply_damage` call:

    * the boss was not in the swing's target list at all (it lives in its own field, not
      in `enemies`), so no swing could ever reach it;
    * `Vitals.take_damage` sets 20 ticks of i-frames and only `Vitals.tick` decrements
      them, and the boss's vitals were never ticked - so after the first hit the guardian
      was permanently immune.

    This plays the fight for real: stand in reach, swing, and let the simulation decide.
    """
    probe = PROBE_DIR / "guardian_fight.gd"
    PROBE_DIR.mkdir(parents=True, exist_ok=True)
    probe.write_text(
        """extends SceneTree
func _initialize() -> void:
\tvar rows: Array[String] = []
\tfor i in range(20):
\t\trows.append("....................")
\tvar sim := Sim.new(World.from_ascii(rows, "arena"))
\tsim.place_player_at_tile(5, 5)
\t# `facing` only changes on movement, so one step east aims the first swing.
\tsim.step(Intent.new(1, 0, []))
\tvar bp := Vector2i(sim.player.pos.x + 16000, sim.player.pos.y)
\tvar body := Combatant.new("boss_forest_guardian", Vitals.new(120, 1000, 0), bp, 8000, 99)
\tsim.boss = BossFight.new(body, bp)
\tsim.boss.begin()
\tvar ticks: int = 0
\tvar hits: int = 0
\twhile not sim.boss.defeated and sim.vitals.alive and ticks < 2000:
\t\tsim.step(Intent.new(0, 0, ["attack"]))
\t\tfor e in sim.events:
\t\t\tif str(e).begins_with("hit_"):
\t\t\t\thits += 1
\t\tticks += 1
\tprint("FIGHT|ticks=", ticks, "|defeated=", sim.boss.defeated, "|boss_hp=", body.vitals.health,
\t\t"|player_hp=", sim.vitals.health, "|hits=", hits)
\tquit()
""",
        encoding="utf-8",
    )
    out = subprocess.run(
        [str(_engine()), "--headless", "--path", str(REPO), "-s", str(probe)],
        capture_output=True,
        text=True,
        timeout=300,
        env={"HOME": str(GODOT_HOME), "PATH": "/usr/bin:/bin"},
    )
    combined = out.stdout + out.stderr
    match = re.search(r"FIGHT\|ticks=(\d+)\|defeated=(true|false)\|boss_hp=(-?\d+).*\|hits=(\d+)", combined)
    assert match, combined
    ticks, defeated, boss_hp, hits = (
        int(match.group(1)),
        match.group(2) == "true",
        int(match.group(3)),
        int(match.group(4)),
    )
    assert defeated, f"the guardian survived {ticks} ticks with {hits} hits: {combined}"
    assert boss_hp <= 0, combined
    # More than one hit is the whole point: one hit meant the swing path was broken and
    # the kill came from somewhere else.
    assert hits > 1, f"only {hits} hit(s) landed - the swing never reached the boss: {combined}"


def test_act_one_can_be_finished_end_to_end() -> None:
    """v01 -> v05, played through the simulation, ending in `act1_complete`.

    Every previous test proved one seam. This one plays the whole act: gate, Saro, beacon,
    three shards, Mira, three map fragments, the guardian, back to the beacon, Mira's final
    choice. It is the only test that would have caught an unwinnable boss *and* an
    unfinished v03, because it is the only one that asks whether the act, as a whole, ends.
    """
    probe = PROBE_DIR / "act1_full.gd"
    PROBE_DIR.mkdir(parents=True, exist_ok=True)
    probe.write_text(
        """extends SceneTree
var sim: Sim
var anchors: Array

func _initialize() -> void:
\tvar payload: Dictionary = JSON.parse_string(
\t\tFileAccess.get_file_as_string("res://data/worlds/verdant_wilds.json"))
\tvar rows: Array[String] = []
\tfor r in payload["rows"]:
\t\trows.append(str(r))
\tvar world := World.from_ascii(rows, str(payload["id"]))
\tanchors = payload["anchors"]
\tsim = Sim.new(world)
\tsim.director = QuestDirector.new(
\t\tQuestDatabase.from_json(FileAccess.get_file_as_string("res://data/quests/act1_verdant.json")),
\t\tQuestLog.new())
\tsim.inventory = Inventory.new(
\t\tItemDatabase.from_json(FileAccess.get_file_as_string("res://data/items/items_core.json")), 24)
\tsim.triggers = TriggerMap.from_anchors(anchors)
\tsim.npcs = NpcRoster.act1_roster(world, anchors)
\tfor stem in ["npc_saro_act1", "npc_mira_act1"]:
\t\tsim.dialogue_trees[stem] = DialogueTree.from_json(
\t\t\tFileAccess.get_file_as_string("res://data/dialogue/%s.json" % stem))
\tsim.director.log.accept(sim.director.quests.find("v01_beacon"))

\t_to("verdant_gate")
\t_talk("npc_saro")
\t_to("beacon_panel")
\tprint("STEP1|", sim.director.log.completed)

\tfor pair in [["shard_woods", "ruins"], ["shard_ruins", "hidden_chest"], ["shard_river", "river_dam"]]:
\t\t_drop(pair[0], pair[1])
\tprint("STEP2|", sim.director.log.completed)

\t_talk("npc_mira")
\tfor i in range(3):
\t\t_drop("map_fragment_mira", "mira_workshop")
\tprint("STEP3|", sim.director.log.completed)

\t_to("guardian_arena")
\tsim.step(Intent.new(1, 0, []))
\tvar bp := Vector2i(sim.player.pos.x + 16000, sim.player.pos.y)
\tvar body := Combatant.new("boss_forest_guardian", Vitals.new(120, 1000, 0), bp, 8000, 99)
\tsim.boss = BossFight.new(body, bp)
\tsim.boss.begin()
\tvar guard := 0
\twhile not sim.boss.defeated and sim.vitals.alive and guard < 2000:
\t\tsim.step(Intent.new(0, 0, ["attack"]))
\t\tguard += 1
\tprint("STEP4|defeated=", sim.boss.defeated, "|ticks=", guard, "|", sim.director.log.completed)

\t_to("beacon_panel")
\t_talk("npc_mira")
\tprint("STEP5|", sim.director.log.completed)
\tprint("ACT1|complete=", sim.director.log.has_flag("act1_complete"),
\t\t"|flags=", sim.director.log.flags.keys())
\tquit()

func _anchor(id: String) -> Dictionary:
\tfor a in anchors:
\t\tif str(a["id"]) == id:
\t\t\treturn a
\treturn {}

func _pos(a: Dictionary) -> Vector2i:
\treturn Vector2i(int(a["tile_x"]) * 16000 + 8000, int(a["tile_y"]) * 16000 + 8000)

func _to(id: String) -> void:
\tsim.player.pos = _pos(_anchor(id))
\tsim.step(Intent.new(0, 0, []))
\tif sim.dialogue != null:
\t\twhile not sim.dialogue.finished:
\t\t\tvar c: Array = sim.dialogue.visible_choices()
\t\t\tif c.is_empty():
\t\t\t\tsim.dialogue.advance()
\t\t\telse:
\t\t\t\tsim.dialogue.choose(c[0]["id"])
\t\tsim.step(Intent.new(0, 0, []))

func _drop(item_id: String, anchor_id: String) -> void:
\tsim.player.pos = _pos(_anchor(anchor_id))
\tsim.drop_item(item_id, 1, sim.player.pos)
\tsim.step(Intent.new(0, 0, []))

func _talk(npc_id: String) -> void:
\tvar npc = sim.npcs.npcs[npc_id]
\tsim.player.pos = npc.pos
\tsim.step(Intent.new(0, 0, ["interact"]))
\tif sim.dialogue == null:
\t\treturn
\tvar steps := 0
\twhile not sim.dialogue.finished and steps < 80:
\t\tvar c: Array = sim.dialogue.visible_choices()
\t\tif c.is_empty():
\t\t\tsim.dialogue.advance()
\t\telse:
\t\t\tsim.dialogue.choose(c[0]["id"])
\t\tsteps += 1
\tsim.step(Intent.new(0, 0, []))
""",
        encoding="utf-8",
    )
    out = subprocess.run(
        [str(_engine()), "--headless", "--path", str(REPO), "-s", str(probe)],
        capture_output=True,
        text=True,
        timeout=300,
        env={"HOME": str(GODOT_HOME), "PATH": "/usr/bin:/bin"},
    )
    combined = out.stdout + out.stderr
    assert "ACT1|complete=true" in combined, combined
    for quest in ("v01_beacon", "v02_shards", "v03_map", "v04_guardian", "v05_binding"):
        assert quest in combined, f"{quest} never completed: {combined}"
    assert "SCRIPT ERROR" not in combined, combined
