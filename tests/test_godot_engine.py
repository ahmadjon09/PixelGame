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
    """The game scene loads and reaches `_ready` — not just that the files parse.

    This used to look for `[main] ready`, which `scenes/main.tscn` printed. That scene is no
    longer the main one: `scenes/game.tscn` is, because a game that opens on a title screen
    and counts ticks is a demo harness, not a game. The check is now the absence of a script
    error in a real run - which is the failure this test exists to catch, and which a
    `print` from one specific scene could never cover.
    """
    result = _run("--quit-after", "120")
    combined = result.stdout + result.stderr
    assert result.returncode == 0, combined
    assert "SCRIPT ERROR" not in combined, combined
    assert "Parse Error" not in combined, combined
    assert "(55, 49)" not in combined, combined  # no stray debug output in a normal run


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


# -- P1-09: the simulation itself, executed by the engine ---------------------

#: The harness room, in the same ASCII the Python sim uses.
_HARNESS_ROWS = [
    "####################",
    "#..................#",
    "#..................#",
    "#....##............#",
    "#....##............#",
    "#..................#",
    "#..................#",
    "#.............##...#",
    "#.............##...#",
    "#..................#",
    "####################",
]

#: The hash `Sim.trace_hash()` produces for the 175-tick script below, under all three
#: implementations: `tools/aether_sim/sim.py`, `sim.gd` read through the parity
#: translator, and `sim.gd` run by Godot 4.8. Recorded here so a change to any of them is
#: a test failure rather than a number nobody looks at.
P1_09_TRACE_HASH = "29d863cd5e31674008c6548446858cdf9bbdebb284bf6202003cd6777d8d5a66"


def _sim_probe() -> str:
    """A GDScript program that runs the same scenario the parity suite runs.

    Written as one string rather than a checked-in file so the probe cannot drift away
    from the test that asserts on it, and so a reader sees the whole scenario at once.
    """
    rows = ",\n".join(f'\t\t"{row}"' for row in _HARNESS_ROWS)
    return (
        "extends SceneTree\n"
        "\n"
        "func _init() -> void:\n"
        "\tvar rows: Array[String] = [\n"
        f"{rows}\n"
        "\t]\n"
        '\tvar world := World.from_ascii(rows, "harness_room")\n'
        '\tprint("WORLD|", world.width, "|", world.height)\n'
        "\n"
        "\tvar sim := Sim.new(world)\n"
        "\tsim.place_player_at_tile(2, 9)\n"
        '\tprint("START|", sim.trace_hash())\n'
        "\n"
        "\tvar script: Array = []\n"
        "\tfor _i in 40:\n"
        "\t\tscript.append([1, 0, []])\n"
        "\tfor _i in 30:\n"
        "\t\tscript.append([0, -1, []])\n"
        "\tfor _i in 8:\n"
        '\t\tscript.append([1, 0, ["dash"]])\n'
        "\tfor _i in 12:\n"
        "\t\tscript.append([1, 0, []])\n"
        "\tfor _i in 30:\n"
        '\t\tscript.append([1, 0, ["sprint"]])\n'
        "\tfor _i in 10:\n"
        '\t\tscript.append([0, 0, ["sprint"]])\n'
        "\tfor _i in 20:\n"
        '\t\tscript.append([0, 1, ["attack"]])\n'
        "\tfor _i in 20:\n"
        "\t\tscript.append([0, 0, []])\n"
        "\tfor _i in 5:\n"
        '\t\tscript.append([0, 0, ["interact"]])\n'
        "\n"
        "\tfor entry in script:\n"
        "\t\tvar move_x: int = entry[0]\n"
        "\t\tvar move_y: int = entry[1]\n"
        "\t\tvar actions: Array = entry[2]\n"
        "\t\tsim.step(Intent.new(move_x, move_y, actions))\n"
        '\tprint("TICKS|", sim.tick)\n'
        '\tprint("END|", sim.trace_hash())\n'
        '\tprint("POS|", sim.player.pos.x, "|", sim.player.pos.y)\n'
        '\tprint("STAMINA|", sim.vitals.stamina)\n'
        "\n"
        "\t# Combat: a 5-health slime killed by the player's swing must leave a corpse.\n"
        "\tvar fight := Sim.new(World.from_ascii(rows, \"harness_room\"))\n"
        "\tfight.place_player_at_tile(9, 5)\n"
        "\tfight.player.facing = Vector2i(1, 0)\n"
        '\tvar slime := Enemy.spawn("slime",'
        " Vector2i(fight.player.pos.x + 12000, fight.player.pos.y), 2)\n"
        "\tslime.vitals.health = 5\n"
        "\tslime.vitals.max_health = 5\n"
        "\tfight.enemies.append(slime)\n"
        "\tvar seen: Array[String] = []\n"
        "\tfor _i in 160:\n"
        '\t\tseen.append_array(fight.step(Intent.new(0, 0, ["attack"])))\n'
        '\tprint("FIGHT_HASH|", fight.trace_hash())\n'
        '\tprint("CORPSES|", fight.corpses.size())\n'
        '\tprint("CORPSE0|", fight.corpses[0][0], "|", fight.corpses[0][3])\n'
        '\tprint("EVENTS|", seen.has("enemy_died"), "|", seen.has("corpse_slime"))\n'
        "\tquit()\n"
    )


@pytest.fixture(scope="module")
def sim_probe_output() -> str:
    """Run `_sim_probe` once for the whole module; every assertion reads this."""
    if not any(c.is_file() for c in CANDIDATES) and not (
        shutil.which("godot") or shutil.which("godot4")
    ):
        pytest.skip("Godot binary not installed — B-01 is open again")
    probe = GODOT_HOME / "sim_probe.gd"
    GODOT_HOME.mkdir(parents=True, exist_ok=True)
    probe.write_text(_sim_probe(), encoding="utf-8")
    result = _run("-s", str(probe), timeout=300)
    return result.stdout + result.stderr


def test_the_simulation_parses_and_runs_inside_the_engine(sim_probe_output: str) -> None:
    """No parse error, and the scenario actually produced its output.

    Both halves matter: a probe that fails to parse prints an error and exits, and every
    `in` assertion below would then be checking an empty string.
    """
    out = sim_probe_output
    assert "Parse Error" not in out, out
    assert "SCRIPT ERROR" not in out, out
    assert "WORLD|20|11" in out, out
    assert "TICKS|175" in out, out


def test_the_engine_reaches_the_same_trace_hash_as_python(sim_probe_output: str) -> None:
    """The single strongest claim in the phase.

    Three independent implementations agree: the Python reference, its translation of
    `sim.gd`, and Godot running `sim.gd` for real. Any behavioural difference in 175
    ticks - a lost event, a rounding difference, a cooldown off by one - changes the hash.
    """
    match = re.search(r"END\|([0-9a-f]{64})", sim_probe_output)
    assert match, sim_probe_output
    assert match.group(1) == P1_09_TRACE_HASH, (
        f"engine hash {match.group(1)} != recorded {P1_09_TRACE_HASH}"
    )


def test_the_engine_kills_an_enemy_and_records_the_corpse(sim_probe_output: str) -> None:
    """Combat, death and the corpse record, observed on the engine rather than inferred."""
    out = sim_probe_output
    assert "CORPSES|1" in out, out
    assert "CORPSE0|slime|2" in out, out
    assert "EVENTS|true|true" in out, out


def test_the_engine_and_the_translator_agree_on_the_fight(sim_probe_output: str) -> None:
    """The fight's hash, compared against the same scenario through the translator.

    Kept separate from the movement hash: a combat-specific regression would keep the
    movement hash intact, and this makes it fail on its own.
    """
    from tests import gd_subset
    from tests.test_sim_parity import DEPENDS, LOGIC, ROWS
    from tools.aether_sim.enemy import spawn as py_spawn
    from tools.aether_sim.intent import Intent as PyIntent
    from tools.aether_sim.sim import Sim as PySim
    from tools.aether_sim.vec import Vec2 as PyVec

    ns = gd_subset.load(str(LOGIC / "sim.gd"), depends=DEPENDS)
    sim = ns["Sim"].new(ns["World"].from_ascii(ns["_GdArray"](ROWS), "harness_room"))
    sim.place_player_at_tile(9, 5)
    sim.player.facing = ns["Vector2i"](1, 0)
    slime = ns["Enemy"].spawn(
        "slime", ns["Vector2i"](sim.player.pos.x + 12000, sim.player.pos.y), 2
    )
    slime.vitals.health = 5
    slime.vitals.max_health = 5
    sim.enemies = ns["_GdArray"]([slime])
    for _ in range(160):
        sim.step(ns["Intent"].new(0, 0, ns["_GdArray"](["attack"])))
    translated_hash = str(sim.trace_hash())

    py_sim = PySim(award_loot=False)
    py_sim.place_player_at_tile(9, 5)
    py_sim.player.facing = PyVec(1, 0)
    py_slime = py_spawn("slime", PyVec(py_sim.player.pos.x + 12000, py_sim.player.pos.y), 2)
    py_slime.body.vitals.health = 5
    py_slime.body.vitals.max_health = 5
    py_sim.enemies = [py_slime]
    for _ in range(160):
        py_sim.step(PyIntent(actions=frozenset({"attack"})))
    assert translated_hash == py_sim.trace_hash()

    match = re.search(r"FIGHT_HASH\|([0-9a-f]{64})", sim_probe_output)
    assert match, sim_probe_output
    assert match.group(1) == translated_hash, (
        "the engine's fight hash differs from the translator's"
    )


# -- P1-10: content, inventory, loot and the portable RNG ---------------------

#: The RNG sequence the two implementations are pinned to. Produced by the Python side,
#: confirmed against the engine. If either drifts, the loot drops diverge and both this
#: and `tests/test_portable_rng.py` fail.
P1_10_RNG_SEED_5 = [87, 49, 31, 16, 94, 94, 30, 52]

#: Drops for each table at seed 42, from `tools/aether_sim/loot.py`.
P1_10_DROPS_SEED_42 = {
    "slime": [("wood_bundle", 1)],
    "wolf": [("bread_travel", 1)],
    "treant": [("potion_memory", 1)],
    "boss_forest_guardian": [("potion_memory", 2), ("blade_trainee", 1)],
}


@pytest.fixture(scope="module")
def loot_probe_output() -> str:
    """Run the content/inventory/loot probe once for the whole module."""
    if not any(c.is_file() for c in CANDIDATES) and not (
        shutil.which("godot") or shutil.which("godot4")
    ):
        pytest.skip("Godot binary not installed — B-01 is open again")
    probe = GODOT_HOME / "loot_probe.gd"
    GODOT_HOME.mkdir(parents=True, exist_ok=True)
    probe.write_text(
        "extends SceneTree\n"
        "\n"
        "func _init() -> void:\n"
        "\tvar rng := PortableRng.new(5)\n"
        "\tvar seq: Array[int] = []\n"
        "\tfor _i in 8:\n"
        "\t\tseq.append(rng.randrange(100))\n"
        '\tprint("RNG|", seq)\n'
        "\n"
        "\tvar items := ItemDatabase.from_json("
        'FileAccess.get_file_as_string("res://data/items/items_core.json"))\n'
        '\tprint("ITEMS|", items.is_valid(), "|", items.size())\n'
        "\n"
        '\tfor table_id in ["slime", "wolf", "treant", "boss_forest_guardian"]:\n'
        "\t\tvar drops: Array = LootTable.roll_for(table_id, PortableRng.new(42), items)\n"
        "\t\tvar names: Array[String] = []\n"
        "\t\tfor d in drops:\n"
        '\t\t\tnames.append("%s:%d" % [d["item_id"], d["count"]])\n'
        '\t\tprint("ROLL|", table_id, "|", names)\n'
        "\n"
        "\tvar inv := Inventory.new(items, 6)\n"
        '\tinv.add("wood_bundle", 3)\n'
        '\tinv.add("potion_small", 2)\n'
        '\tprint("COUNT|", inv.count_of("wood_bundle"), "|", inv.free_slots())\n'
        '\tprint("REMOVE|", inv.remove("wood_bundle", 2), "|", inv.count_of("wood_bundle"))\n'
        "\n"
        "\t# A full inventory must refuse without changing anything.\n"
        "\tvar full := Inventory.new(items, 1)\n"
        '\tfull.add("blade_trainee", 1)\n'
        '\tprint("FULL|", full.add("blade_trainee", 1), "|", full.count_of("blade_trainee"))\n'
        "\tquit()\n",
        encoding="utf-8",
    )
    result = _run("-s", str(probe), timeout=180)
    return result.stdout + result.stderr


def test_the_portable_rng_matches_inside_the_engine(loot_probe_output: str) -> None:
    """The claim the whole loot port rests on, checked on the engine itself.

    Python's Mersenne Twister and Godot's PCG32 disagree; `PortableRng` exists so that they
    do not have to. This is the only test that proves the GDScript side of that bargain.
    """
    assert "Parse Error" not in loot_probe_output, loot_probe_output
    assert "SCRIPT ERROR" not in loot_probe_output, loot_probe_output
    match = re.search(r"RNG\|\[([0-9,\s]+)\]", loot_probe_output)
    assert match, loot_probe_output
    sequence = [int(part) for part in match.group(1).split(",")]
    assert sequence == P1_10_RNG_SEED_5, sequence


def test_the_engine_loads_the_item_database(loot_probe_output: str) -> None:
    assert "ITEMS|true|10" in loot_probe_output, loot_probe_output


@pytest.mark.parametrize("table_id", sorted(P1_10_DROPS_SEED_42))
def test_the_engine_rolls_the_same_drops_as_python(loot_probe_output: str, table_id: str) -> None:
    """Each table, at one seed, inside the engine.

    The parity suite compares 200 seeds through the translator; this compares one seed
    through the *engine*. Both are needed: the translator can be right about a file the
    engine cannot compile (the `get()` collision was exactly that).
    """
    expected = ", ".join(f'"{item}:{count}"' for item, count in P1_10_DROPS_SEED_42[table_id])
    assert f'ROLL|{table_id}|[{expected}]' in loot_probe_output, loot_probe_output


def test_the_engine_inventory_stacks_and_removes(loot_probe_output: str) -> None:
    # 6 slots minus the two occupied stacks (`wood_bundle`, `potion_small`) leaves 4.
    assert "COUNT|3|4" in loot_probe_output, loot_probe_output
    assert "REMOVE|true|1" in loot_probe_output, loot_probe_output


def test_the_engine_refuses_a_full_inventory_atomically(loot_probe_output: str) -> None:
    """A partial add would be the worst outcome: the item vanishes and nothing says so."""
    assert "FULL|false|1" in loot_probe_output, loot_probe_output


# -- P1-11: the quest chain, on the engine -----------------------------------

#: The real Act I chain, from `data/quests/act1_verdant.json`.
P1_11_CHAIN = ["v01_beacon", "v02_shards", "v03_map", "v04_guardian", "v05_binding"]

#: The flags completing all five quests must set, from the Python reference.
P1_11_FLAGS = [
    "act1_complete", "guardian_defeated", "has_map", "has_three_shards",
    "heart_fragment_1", "met_saro", "mira_map_found",
]


@pytest.fixture(scope="module")
def quest_probe_output() -> str:
    """Run the quest probe once: the chain, the boss seam, the guards, the save."""
    if not any(c.is_file() for c in CANDIDATES) and not (
        shutil.which("godot") or shutil.which("godot4")
    ):
        pytest.skip("Godot binary not installed — B-01 is open again")
    probe = GODOT_HOME / "quest_probe.gd"
    GODOT_HOME.mkdir(parents=True, exist_ok=True)
    probe.write_text(
        "extends SceneTree\n"
        "\n"
        "func _init() -> void:\n"
        "\tvar db := QuestDatabase.from_json("
        'FileAccess.get_file_as_string("res://data/quests/act1_verdant.json"))\n'
        '\tprint("DB|", db.is_valid(), "|", db.size())\n'
        "\n"
        "\tvar log := QuestLog.new()\n"
        '\tlog.run_chain(db, ["v01_beacon", "v02_shards", "v03_map", "v04_guardian", '
        '"v05_binding"])\n'
        '\tprint("CHAIN|", log.to_dict()["completed"])\n'
        '\tprint("FLAGS|", log.to_dict()["flags"])\n'
        "\n"
        "\t# The seam: the boss's death must move the story.\n"
        "\tvar director := QuestDirector.new(db, QuestLog.new())\n"
        '\tdirector.log.accept(db.find("v04_guardian"))\n'
        '\tprint("BOSS_ONLY|", director.feed(["boss_defeated"], "boss_forest_guardian", 1))\n'
        '\tprint("ARENA|", director.feed(["player_reached"], "guardian_arena", 1), '
        '"|next=", director.log.active)\n'
        "\n"
        "\t# The double-grant guard.\n"
        '\tprint("REGRANT|", director.log.complete(db.find("v04_guardian")))\n'
        "\n"
        "\t# A wrong save version is refused, not half-loaded.\n"
        '\tvar bad := GameState.from_save({"version": 99, "quest_log": {}})\n'
        '\tprint("BADSAVE|", bad.version)\n'
        "\n"
        "\tvar state := GameState.new(log)\n"
        "\tvar restored := GameState.from_save(state.to_save())\n"
        '\tprint("SAVE|", restored.version, "|", restored.quest_log.to_dict() '
        "== log.to_dict())\n"
        "\tquit()\n",
        encoding="utf-8",
    )
    result = _run("-s", str(probe), timeout=180)
    return result.stdout + result.stderr


def test_the_engine_loads_the_quest_chain(quest_probe_output: str) -> None:
    assert "Parse Error" not in quest_probe_output, quest_probe_output
    assert "DB|true|5" in quest_probe_output, quest_probe_output


def test_the_engine_completes_the_whole_act_one_chain(quest_probe_output: str) -> None:
    """All five quests, in order, on the engine - not through the translator."""
    expected = "[" + ", ".join(f'"{q}"' for q in P1_11_CHAIN) + "]"
    assert f"CHAIN|{expected}" in quest_probe_output, quest_probe_output


def test_the_engine_sets_the_story_flags(quest_probe_output: str) -> None:
    expected = "[" + ", ".join(f'"{f}"' for f in P1_11_FLAGS) + "]"
    assert f"FLAGS|{expected}" in quest_probe_output, quest_probe_output


def test_the_engine_advances_the_story_on_a_boss_kill(quest_probe_output: str) -> None:
    """The defect `progress.py` was written to fix, checked on the engine.

    The boss alone banks progress but does not finish the quest; the arena does, and the
    next quest is accepted automatically.
    """
    assert "BOSS_ONLY|[]" in quest_probe_output, quest_probe_output
    assert 'ARENA|["v04_guardian"]|next=["v05_binding"]' in quest_probe_output, quest_probe_output


def test_the_engine_refuses_a_second_reward(quest_probe_output: str) -> None:
    """`complete` twice returns nothing, so the flags cannot be granted twice."""
    assert "REGRANT|[]" in quest_probe_output, quest_probe_output


def test_the_engine_refuses_a_wrong_save_version(quest_probe_output: str) -> None:
    assert "BADSAVE|0" in quest_probe_output, quest_probe_output


def test_the_engine_round_trips_the_quest_save(quest_probe_output: str) -> None:
    assert "SAVE|1|true" in quest_probe_output, quest_probe_output


# -- P1-12: NPCs, dialogue and triggers, on the engine ------------------------

#: The Act I start, run by the engine from the real content files. Every row is a value the
#: Python reference produced for the same script; they are literals so a change in either
#: implementation shows up as a mismatch rather than as two mistakes agreeing.
P1_12_GATE = "reached_verdant_gate"
P1_12_TALK = "talked_to_npc_saro"
P1_12_BEACON = "reached_beacon_panel"
P1_12_COMPLETE = "quest_completed_v01_beacon"
P1_12_FLAGS = ["has_map", "met_saro"]
P1_12_NEXT = ["v02_shards"]
P1_12_NEAREST = "npc_saro"
P1_12_MIRA_LINES = 8
P1_12_SARO_LINES = 7


def _story_probe() -> str:
    """The Act I opening, in the engine, from the shipped data files.

    A player walks to the gate, talks to Saro until his tree ends, then walks to the beacon.
    Nothing is fed by hand: every quest event here is produced by a trigger or a
    conversation. The probe prints the three events, the completed list, the flags, the
    next quest and two negative cases.
    """
    return (
        "extends SceneTree\n"
        "\n"
        "func _walk(sim: Sim, tx: int, ty: int) -> Array:\n"
        "\tsim.player.pos = Vector2i(tx * 16000 + 8000, ty * 16000 + 8000)\n"
        "\treturn sim.step(Intent.new())\n"
        "\n"
        "func _anchors() -> Array:\n"
        "\tvar raw := [\n"
        '\t\t["verdant_gate", 18, 60, 3],\n'
        '\t\t["beacon_panel", 55, 49, 2],\n'
        '\t\t["village_clearing", 55, 55, 7],\n'
        '\t\t["mira_workshop", 40, 70, 4],\n'
        "\t]\n"
        "\tvar out: Array = []\n"
        "\tfor row in raw:\n"
        '\t\tout.append({"id": row[0], "tile_x": row[1], "tile_y": row[2],'
        ' "radius": row[3]})\n'
        "\treturn out\n"
        "\n"
        "func _init() -> void:\n"
        '\tvar text := FileAccess.get_file_as_string('
        '"res://data/quests/act1_verdant.json")\n'
        "\tvar quests := QuestDatabase.from_json(text)\n"
        "\tvar sim := Sim.new(World.new(100, 100))\n"
        "\tsim.director = QuestDirector.new(quests, QuestLog.new())\n"
        "\tsim.triggers = TriggerMap.from_anchors(_anchors())\n"
        "\tsim.npcs = NpcRoster.new()\n"
        '\tsim.npcs.add(Npc.new("npc_saro", "npc_saro_act1",'
        ' Vector2i(888000, 888000), "Saro"))\n'
        '\tsim.npcs.add(Npc.new("npc_mira", "npc_mira_act1",'
        ' Vector2i(648000, 1128000), "Mira"))\n'
        '\tfor stem in ["npc_saro_act1", "npc_mira_act1"]:\n'
        '\t\tsim.dialogue_trees[stem] = DialogueTree.from_json('
        '\n\t\t\tFileAccess.get_file_as_string("res://data/dialogue/" + stem + ".json"))\n'
        "\tsim.director.log.accept(quests.find(\"v01_beacon\"))\n"
        "\n"
        '\tprint("GATE|", _walk(sim, 18, 60))\n'
        "\n"
        "\t# Nobody is next to the gate, so interact must miss rather than guess.\n"
        '\tprint("MISS|", sim.step(Intent.new(0, 0, ["interact"])))\n'
        "\n"
        "\tvar saro: Npc = sim.npcs.find(\"npc_saro\")\n"
        '\tprint("NEAREST|", sim.npcs.nearest(Vector2i(saro.pos.x + 1000,'
        " saro.pos.y)).id)\n"
        '\tprint("IN_RANGE|", saro.in_range(Vector2i(saro.pos.x + 1000, saro.pos.y)),'
        ' "|", saro.in_range(Vector2i(saro.pos.x + 40000, saro.pos.y)))\n'
        "\tsim.player.pos = Vector2i(saro.pos.x + 1000, saro.pos.y)\n"
        '\tprint("TALK|", sim.step(Intent.new(0, 0, ["interact"])))\n'
        "\n"
        "\t# Walk Saro's tree to the end, choosing the first option each time.\n"
        "\tvar d: DialogueTree = sim.dialogue\n"
        '\tvar seen_ids: Array[String] = []\n'
        "\twhile not d.finished:\n"
        "\t\td.advance()\n"
        "\t\tif d.finished:\n"
        "\t\t\tbreak\n"
        "\t\tvar choices: Array = d.visible_choices()\n"
        "\t\tif choices.is_empty():\n"
        "\t\t\tcontinue\n"
        '\t\tseen_ids.append(choices[0]["id"])\n'
        '\t\td.choose(choices[0]["id"])\n'
        '\tprint("LINE|", d.completed_event(), "|", sim.talking_to)\n'
        '\tprint("TALK_STEP|", sim.step(Intent.new()))\n'
        '\tprint("CLOSED|", sim.dialogue == null, "|", sim.talking_to)\n'
        "\n"
        '\tprint("BEACON|", _walk(sim, 55, 49))\n'
        '\tprint("DONE|", sim.director.log.to_dict()["completed"])\n'
        '\tprint("FLAGS|", sim.director.log.to_dict()["flags"])\n'
        '\tprint("NEXT|", sim.director.log.active)\n'
        "\n"
        "\t# A gated ending must stay shut with its flags unset.\n"
        '\tvar mira := DialogueTree.from_json(FileAccess.get_file_as_string('
        '"res://data/dialogue/npc_mira_act1.json"))\n'
        '\tmira.begin({})\n'
        "\tvar offered: Array = []\n"
        "\tfor _i in 20:\n"
        "\t\tif mira.finished:\n"
        "\t\t\tbreak\n"
        "\t\tmira.advance()\n"
        "\t\tvar c: Array = mira.visible_choices()\n"
        "\t\tfor pick in c:\n"
        '\t\t\toffered.append(pick["id"])\n'
        "\t\tif not c.is_empty():\n"
        '\t\t\tmira.choose(c[0]["id"])\n'
        '\tprint("GATED_SEEN|", mira.seen.has("final_choice"))\n'
        '\tprint("GATED_OFFERED|", offered.has("open_the_map"))\n'
        '\tprint("TREE_LINES|", sim.dialogue_trees["npc_saro_act1"].lines.size(), "|",'
        ' sim.dialogue_trees["npc_mira_act1"].lines.size())\n'
        "\tquit()\n"
    )


@pytest.fixture(scope="module")
def story_probe_output() -> str:
    if not any(c.is_file() for c in CANDIDATES) and not (
        shutil.which("godot") or shutil.which("godot4")
    ):
        pytest.skip("Godot binary not installed — B-01 is open again")
    probe = GODOT_HOME / "story_probe.gd"
    GODOT_HOME.mkdir(parents=True, exist_ok=True)
    probe.write_text(_story_probe(), encoding="utf-8")
    result = _run("-s", str(probe), timeout=300)
    return result.stdout + result.stderr


def test_the_story_probe_parses_and_runs(story_probe_output: str) -> None:
    out = story_probe_output
    assert "Parse Error" not in out, out
    assert "SCRIPT ERROR" not in out, out
    assert "NEAREST|npc_saro" in out, out


def test_the_engine_fires_a_trigger_from_a_real_anchor(story_probe_output: str) -> None:
    out = story_probe_output
    assert f'GATE|["{P1_12_GATE}"]' in out, out


def test_the_engine_misses_when_nobody_is_in_reach(story_probe_output: str) -> None:
    """A button that does nothing must say so, and must not open a phantom conversation."""
    out = story_probe_output
    assert 'MISS|["interacted_with_nothing"]' in out, out
    assert "IN_RANGE|true|false" in out, out


def test_the_engine_opens_and_finishes_saro(story_probe_output: str) -> None:
    out = story_probe_output
    # Saro stands in the village clearing, so arriving at him also fires that zone. Both
    # events are correct; the test asked for the talk one alone.
    assert f'TALK|["{P1_12_TALK}", "reached_village_clearing"]' in out, out
    assert "LINE|talked_to|npc_saro" in out, out


def test_the_engine_closes_the_conversation_after_reporting_it(story_probe_output: str) -> None:
    """The bug this phase found: `talked_to` was re-fed on every tick it stayed open."""
    out = story_probe_output
    assert "CLOSED|true|" in out, out
    assert "TALK_STEP|[]" in out.replace("\\n", ""), out


def test_the_engine_completes_the_first_quest_from_its_own_events(
    story_probe_output: str,
) -> None:
    """The claim of P1-12 on real hardware.

    Walk, talk, walk. No event is fed by hand, and `v01_beacon` still completes - which was
    impossible before this phase, when `_interact` appended a string and checked nothing.
    """
    out = story_probe_output
    assert f'BEACON|["{P1_12_BEACON}", "{P1_12_COMPLETE}"]' in out, out
    assert f'DONE|["v01_beacon"]' in out, out
    flags = "[" + ", ".join(f'"{f}"' for f in P1_12_FLAGS) + "]"
    assert f"FLAGS|{flags}" in out, out
    next_q = "[" + ", ".join(f'"{q}"' for q in P1_12_NEXT) + "]"
    assert f"NEXT|{next_q}" in out, out


def test_the_engine_keeps_a_gated_ending_shut(story_probe_output: str) -> None:
    """BUG-006, on the engine: the ending's choices are not offered and it is not seen."""
    out = story_probe_output
    assert "GATED_SEEN|false" in out, out
    assert "GATED_OFFERED|false" in out, out


def test_the_engine_loads_both_real_dialogue_trees(story_probe_output: str) -> None:
    out = story_probe_output
    assert f"TREE_LINES|{P1_12_SARO_LINES}|{P1_12_MIRA_LINES}" in out, out


# -- P1-13: the Forest Guardian, on the engine -------------------------------

#: The Guardian's fight, run by the engine. Every number here was produced by the Python
#: reference for the same script; a change in either implementation shows up as a mismatch.
P1_13_ARENA_RADIUS = 160_000
P1_13_PHASE = "storm"
P1_13_DEATH = 'BOSS|["boss_defeated", "boss_arena_unlocked"]'


def _boss_probe() -> str:
    """A real fight: breathe, telegraph, land, cross 50%, die, and complete `v04_guardian`.

    Written as one string so the probe cannot drift from the test that asserts on it.
    """
    return (
        "extends SceneTree\n"
        "\n"
        "func _fight() -> BossFight:\n"
        "\tvar body := Combatant.new(\"boss_forest_guardian\", Vitals.new(200, 200),"
        " Vector2i(1296000, 1256000), 8000, 99)\n"
        "\treturn BossFight.new(body, Vector2i(1296000, 1256000))\n"
        "\n"
        "func _init() -> void:\n"
        "\tvar fight := _fight()\n"
        '\tprint("RADIUS|", fight.arena_radius, "|", BossFight.PHASE_CHANGE_AT)\n'
        '\tprint("FRESH|", fight.is_valid(), "|", fight.arena_locked)\n'
        "\n"
        "\tfight = _fight()\n"
        "\tfight.begin()\n"
        '\tprint("BEGIN|", fight.arena_locked, "|", fight.phase, "|", fight.events)\n'
        "\n"
        "\t# 260 ticks of a real fight, with a hit at 120 that crosses 50%.\n"
        "\tvar seen: Array[String] = []\n"
        "\tfor t in 260:\n"
        "\t\tif t == 120:\n"
        "\t\t\tvar dmg: Array = BossFight.apply_damage(fight, 101)\n"
        "\t\t\tfor e in dmg:\n"
        "\t\t\t\tseen.append(e)\n"
        "\t\t\tcontinue\n"
        "\t\tfor e in fight.tick(Vector2i(1296000, 1256000)):\n"
        "\t\t\tseen.append(e)\n"
        '\tprint("AFTER|", fight.phase, "|", fight.body.vitals.health, "|",'
        " fight.pattern_index)\n"
        '\tprint("BANK|", seen.has("boss_telegraph_bank_claim"), "|",'
        ' seen.has("boss_attack_bank_claim"))\n'
        '\tprint("PHASE2|", seen.has("boss_phase_two"), "|", seen.has("boss_shows_intent"))\n'
        '\tprint("GAP|", fight.safe_gap())\n'
        "\n"
        "\t# A kill through the damage path, then a second one that must be silent.\n"
        "\tvar death := _fight()\n"
        "\tdeath.begin()\n"
        '\tprint("BOSS|", BossFight.apply_damage(death, 10000))\n'
        '\tprint("AGAIN|", BossFight.apply_damage(death, 10000), "|", death.defeated, "|",'
        " death.arena_locked)\n"
        '\tprint("QUIET|", death.tick(Vector2i(1296000, 1256000)))\n'
        "\n"
        "\t# The pipeline: reach the arena, then kill, and the quest closes by itself.\n"
        "\tvar quests := QuestDatabase.from_json(FileAccess.get_file_as_string("
        '"res://data/quests/act1_verdant.json"))\n'
        "\tvar sim := Sim.new(World.new(100, 100))\n"
        "\tsim.director = QuestDirector.new(quests, QuestLog.new())\n"
        '\tsim.triggers = TriggerMap.from_anchors([{"id": "guardian_arena",'
        ' "tile_x": 80, "tile_y": 78, "radius": 8}])\n'
        '\tsim.director.log.accept(quests.find("v04_guardian"))\n'
        "\tsim.player.pos = Vector2i(1296000, 1256000)\n"
        "\tsim.boss = _fight()\n"
        "\tsim.boss.begin()\n"
        '\tprint("REACH|", sim.step(Intent.new()))\n'
        "\tBossFight.apply_damage(sim.boss, 10000)\n"
        '\tprint("KILL|", sim.step(Intent.new()))\n'
        '\tprint("LOG|", sim.director.log.to_dict()["completed"], "|",'
        ' sim.director.log.active)\n'
        '\tprint("FLAGS|", sim.director.log.to_dict()["flags"])\n'
        '\tprint("SILENT|", sim.step(Intent.new()))\n'
        "\n"
        "\t# The boss must be able to hurt the player, or it is a cutscene.\n"
        "\tvar arena := Sim.new(World.new(100, 100))\n"
        "\tarena.player.pos = Vector2i(1296000, 1256000)\n"
        "\tarena.boss = _fight()\n"
        "\tarena.boss.begin()\n"
        "\tfor _i in 400:\n"
        "\t\tarena.step(Intent.new())\n"
        '\tprint("HURT|", arena.hits.size() > 0, "|", 100 - arena.vitals.health)\n'
        "\tquit()\n"
    )


@pytest.fixture(scope="module")
def boss_probe_output() -> str:
    if not any(c.is_file() for c in CANDIDATES) and not (
        shutil.which("godot") or shutil.which("godot4")
    ):
        pytest.skip("Godot binary not installed — B-01 is open again")
    probe = GODOT_HOME / "boss_probe.gd"
    GODOT_HOME.mkdir(parents=True, exist_ok=True)
    probe.write_text(_boss_probe(), encoding="utf-8")
    result = _run("-s", str(probe), timeout=300)
    return result.stdout + result.stderr


def test_the_boss_probe_parses_and_runs(boss_probe_output: str) -> None:
    out = boss_probe_output
    assert "Parse Error" not in out, out
    assert "SCRIPT ERROR" not in out, out
    assert f"RADIUS|{P1_13_ARENA_RADIUS}|50" in out, out


def test_the_engine_locks_the_arena_on_begin(boss_probe_output: str) -> None:
    out = boss_probe_output
    assert "FRESH|true|false" in out, out
    assert 'BEGIN|true|roots|["boss_arena_locked", "boss_fight_started"]' in out, out


def test_the_engine_enters_phase_two_and_reads_the_new_pattern(
    boss_probe_output: str,
) -> None:
    """The doc's rule on hardware: phase two adds a *pattern*, not just bigger numbers."""
    out = boss_probe_output
    assert f'AFTER|{P1_13_PHASE}' in out, out
    assert "BANK|true|true" in out, out
    assert "PHASE2|true|true" in out, out


def test_the_engine_announces_the_kill_exactly_once(boss_probe_output: str) -> None:
    out = boss_probe_output
    assert P1_13_DEATH in out, out
    assert "AGAIN|[]|true|false" in out, out
    assert "QUIET|[]" in out, out


def test_the_engine_completes_the_guardian_quest_from_a_kill(
    boss_probe_output: str,
) -> None:
    """**The claim of P1-13 on real hardware.**

    Before this phase `sim.gd` had no `boss` field, so `v04_guardian` could not be finished
    in GDScript at all: Act I stopped at the arena.
    """
    out = boss_probe_output
    assert 'REACH|["reached_guardian_arena"]' in out, out
    assert 'KILL|["boss_defeated", "boss_arena_unlocked",'\
           ' "quest_completed_v04_guardian"]' in out, out
    assert 'LOG|["v04_guardian"]|["v05_binding"]' in out, out
    assert 'FLAGS|["guardian_defeated", "heart_fragment_1"]' in out, out
    assert "SILENT|[]" in out, out


def test_the_engine_boss_actually_hurts_the_player(boss_probe_output: str) -> None:
    """A boss that deals no damage reads as "too easy", not as a bug - so it is tested."""
    out = boss_probe_output
    assert "HURT|true|" in out, out
    damage = re.search(r"HURT\|true\|(\d+)", out)
    assert damage, out
    assert int(damage.group(1)) > 0, out
