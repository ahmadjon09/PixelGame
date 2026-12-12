# DevLog — checkpoint 3 — 2026-12-12

**Merged this checkpoint:** PR #8 (P1-01 animation), #9 (vitals), #10 (inventory)
**Main HEAD:** `5e8f55b` · **Tests:** 109 passing · **Headless:** 4/4 scenarios

## 1. What was built

| PR | Scope | Evidence |
|---|---|---|
| #8 | Tick-driven animation state (8 clips, facing→row, frame clock); snapshot carries `anim` | `docs/verification/P1-01.md` |
| #9 | Health, stamina, i-frames, death; integer-only resources with events | `docs/verification/P3-01.md` |
| #10 | Stacking inventory, atomic adds, validated saves, `stack_max` on load | `docs/verification/P3-02.md` |

Cumulative since P0-01: **10 PRs merged**, `0d00504` → `5e8f55b`.

## 2. Decisions

- **Horizontal facing wins on diagonals** — prevents sprite-row flicker; matches top-down convention.
- **Animation frames are tick-driven**; `update(dt)` raises on `dt <= 0` so frame counting cannot creep in.
- **I-frame hits return 0, not an exception** — normal gameplay, but logged.
- **Healing a corpse raises** — resurrection stays a deliberate act.
- **Inventory adds are atomic** — a dry run decides before any slot changes.

## 3. Research (dated)

| Source | Date | Finding |
|---|---|---|
| `godotengine.org/download/linux/` | 2026-12-12 | Godot 4.8 stable (10 Dec 2026) |
| GitHub releases API | 2026-12-12 | `4.8-stable` confirmed non-prerelease |
| `kenney.nl`, `opengameart.org`, `itch.io` | 2026-12-12 | unreachable (000) — asset pipeline still blocked |

## 4. Bugs found and fixed

| ID | Summary | Caught by |
|---|---|---|
| BUG-003 | diagonal movement 1.41× too fast (`isqrt` on unscaled vector) | behavioural test |
| BUG-004 | headless scenario spawned the player inside a wall → false negative | the headless runner itself |
| BUG-005 | CI jobs fail in 2s — **GitHub billing block (B-10)**, not code | CI run + GitHub annotation |

BUG-003 and BUG-004 were both caught **before any release**, by tests written for exactly that purpose.

## 5. Tests

```
$ python -m pytest -q
109 passed

$ python tools/run_headless.py
[PASS] movement / collision / quests / reflect
4 passed, 0 failed
```

## 6. Blockers

B-01 Godot binary · B-02 display · B-03 audio · B-05 repo visibility (owner decision) · B-06 branch protection ·
B-08 asset hosts · B-09 issues:write · **B-10 GitHub Actions billing (owner action)**.

New this checkpoint: **B-10** — CI cannot run until the account's billing/spending limit is fixed. Every PR shows a red
check for that reason, documented in each PR body.

## 7. Honest limits

- **The game has never been rendered or played.** Zero frames drawn, zero seconds of audio heard.
- Godot has never opened `project.godot` or `main.tscn`. They are written to convention and labelled unverified.
- All balance numbers (HP, stamina, capacity, speeds) are placeholders with no playtest behind them.

## 8. Next task

**Phase 4 logic — melee hit detection and the memory-reflection combat loop**, continuing the same pattern: rules first in
the tested simulation, presentation later when the engine runs.
