# P1-12 plan — closing the three open links: NPCs, triggers, dialogue

**Branch:** `arena/85bfc37f-pixelgame` (from `309e15f`)
**Engine:** Godot 4.8-stable (`6b1d9928d`), restored from Dropbox this session.

## Why this module

P1-11 ported the quest chain and proved the director works. Its own write-up names what it
could not prove:

> `v01_beacon` asks the player to talk to Saro; the runner that would emit `talked_to` is
> not ported. The director is written for it and tested with a literal event string, but
> the two have never met.

> `reach` objectives are satisfied here by a test passing a target string. The area trigger
> that would produce `player_reached` is not ported.

Three modules produce those events and none is in GDScript:

| Module | Produces | Currently in `sim.gd` |
|---|---|---|
| `npc.py` | the `Npc`/`NpcRoster` that `interact` finds | absent — `_interact` logs `"interacted"` and checks nothing |
| `triggers.py` | `reached_<anchor>` from walking | absent — `REACHED_PREFIX` is a constant nobody uses |
| `dialogue.py` | `talked_to` when a tree finishes | absent |

So a player can walk to an anchor and nothing happens, and can press interact next to Mira
and nothing happens. That is the same class of defect `progress.py` fixed.

## Scope

| Python | GDScript |
|---|---|
| `npc.py` (`Npc`, `NpcRoster`, `place_on_anchor`, `act1_roster`, `ACT1_CAST`) | `npc.gd`, `npc_roster.gd` |
| `triggers.py` (`TriggerZone`, `TriggerMap`) | `trigger_zone.gd`, `trigger_map.gd` |
| `dialogue.py` (`Choice`, `Line`, `DialogueTree`, `DialogueRunner`, `load_dialogue_tree`) | `dialogue.gd`, `dialogue_tree.gd` |
| the `sim.py` wiring (`_interact`, `_open_dialogue`, `_check_triggers`, `_feed_director`) | `sim.gd` |

**Out of scope:** crafting, timeofday, `savegame.py`, the boss fight, presentation.

## The load-bearing behaviours

- **Edge-triggered triggers.** `TriggerZone.enter` returns True only on the crossing. The
  docstring records why once-per-lifetime was wrong: `v05_binding` asks the player to
  *return* to the beacon, and a lifetime model made the act unfinishable.
- **The nearest NPC wins, ties broken by id.** Two NPCs together must not make `interact`
  flicker.
- **A line's own `requires` gates its choices** (BUG-006 in the Python comments): checking
  only the choice's own flags offered Mira's endgame choice before the guardian died.
- **`choose` adds the line to `seen`.** It was missing, so `repeat: "once"` never suppressed
  a branch node — Mira's `final_choice`, the entire Act I ending, could be offered again.
- **Walking into a wall must be refused.** `place_on_anchor` refuses an NPC inside solid
  terrain, because nobody can talk to a person inside a wall and it never looks like a bug.
- **Interact range is the melee reach (20 px).** Two different "close enough" numbers in one
  game is how a player ends up mashing a button that does nothing.

## Steps

1. `npc.gd` (Npc as a dictionary, like `Stack`/objectives) + `npc_roster.gd`.
2. `trigger_zone.gd` + `trigger_map.gd`.
3. `dialogue.gd` (Line/Choice as dictionaries) + `dialogue_tree.gd` (tree + runner).
4. Wire `sim.gd`: `_interact` → nearest NPC → open dialogue; `_check_triggers` →
   `reached_`; `_feed_director` → director.
5. **The end-to-end test that matters:** walk the player to the gate, talk to Saro, and
   watch `v01_beacon` complete through the real pipeline rather than a literal event string.
6. Engine probe of the same walkthrough.
7. Mutation run; a test for every survivor.
8. `docs/verification/P1-12.md`, PROGRESS row, commit, PR, CI, merge.

## Gates

```
pytest tests/                # currently 877
gdlint scripts/logic/*.gd    # clean
godot --import               # no errors
pytest tests/test_godot_engine.py
tools/run_headless.py        # 12/12
```
