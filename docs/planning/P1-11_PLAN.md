# P1-11 plan — the story seam: quests, progress and the Act I chain

**Branch:** `arena/608f89e8-pixelgame` (from `d709478`)
**Engine:** Godot 4.8-stable (`6b1d9928d`), restored from Dropbox this session.

## Why this module

P1-10 shipped the item pipeline. The next thing the content actually needs is the
**quest chain**, because `data/quests/act1_verdant.json` already contains a real five-quest
Act I (`v01_beacon` → `v05_binding`) and *nothing ports it*. `main` has the content file,
the Python reference (`state.py`, `progress.py`, the quest half of `content.py`), and
thirteen test files' worth of behaviour — with zero GDScript.

The docstring of `progress.py` states the defect this closes:

> A player could kill the Forest Guardian and the story would not move.

That is a real seam: the boss emits `boss_defeated`, `v04_guardian` declares a `defeat`
objective on `boss_forest_guardian`, and nothing connects them in the ported code.

## Scope

| Module | Python | Becomes |
|---|---|---|
| quest content | `content.py` (`ObjectiveData`, `QuestData`, `QuestDatabase`, `validate_quest_item_references`) | `quest_data.gd`, `quest_database.gd` |
| quest log | `state.py` (`QuestLog`, `GameState`, `StateError`, `run_chain`) | `quest_log.gd`, `game_state.gd` |
| event → progress | `progress.py` (`QuestDirector`, KINDS) | `quest_director.gd` |
| verification | `tests/test_quest_runtime.py`, `test_quests.py`, `test_quest_director.py` | parity tests + engine probe |

**Out of scope, deliberately:** `savegame.py` (needs `crafting.py` and `timeofday.py`),
NPCs, dialogue, triggers, crafting. This phase is the quest spine only.

## Constraints carried in

- One `class_name` per file. The translator cannot handle inner classes.
- No `match`, no `@` annotations, no `_GdArray()` in `.gd` source.
- No class-scope mutable initialisers (three past instances: `World.solids`,
  `MeleeAttack.already_hit`, `Vitals.events`).
- No short common method names. Two collisions so far, both found by the engine, both
  invisible to `gdlint` and the translator: `var profile`/`func profile` (P1-09) and
  `func get` (P1-10, collides with `Object.get`). **`keys`, `values`, `size`, `has`,
  `sort`, `set` are all `Object`/`Dictionary` names — check every one.**
- GDScript has no exceptions. `StateError`/`ContentError` become `push_error` + a sentinel,
  with the refusal asserted in tests.

## Steps

1. Port `ObjectiveData` → `_objective_from_dict`, `QuestData` → `_quest_from_dict`
   (dicts, like `Stack` in `inventory.gd` — no second class per file).
2. `quest_database.gd`: `from_list`, `from_json`, cross-reference validation
   (`next_quest` dangling / self-pointing), duplicate ids, empty DB.
3. `quest_log.gd`: accept / progress_objective / is_complete / complete / has_flag,
   the double-grant guard, clamping to the objective amount, `to_dict`/`from_dict`.
4. `game_state.gd`: version gate, `to_save`/`from_save`.
5. `quest_director.gd`: KINDS table, feed, matching, `_grant` + next_quest advance.
6. Parity tests against the Python reference, including the **real Act I chain** from
   `data/quests/act1_verdant.json`, completed through the director.
7. Engine probe: the same chain inside Godot 4.8.
8. Mutation run; write a test for every survivor.
9. `docs/verification/P1-11.md`, PROGRESS row, commit, PR, CI, merge.

## Gates

```
pytest tests/            # currently 822, expect +40 or so
gdlint scripts/logic/*.gd  # clean
godot --import             # no errors
pytest tests/test_godot_engine.py   # engine claims only from real runs
tools/run_headless.py      # 12/12
```
