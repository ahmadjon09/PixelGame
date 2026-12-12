# DevLog — Phase 0 checkpoint 2 — 2026-12-12

**Checkpoint:** after PR #2 (repo foundation) and PR #3 (verification twin)
**Branch:** `arena/8fe10132-pixelgame` · **Merged commits on main:** `1d9235e` (P0-02), `fdc3a38` (fallback core)

---

## 1. What was built this checkpoint

| PR | Scope | Result |
|---|---|---|
| **#2** | Repository foundation: `.gitignore`, `LICENSE` (MIT, code only), `CONTRIBUTING.md`, `README.md`, `assets/CREDITS.md`, `docs/HARNESS_SPEC.md`, `docs/ART_DIRECTION.md` | merged |
| **#3** | Engine-independent simulation core + pytest harness; `docs/FALLBACK_ENGINE.md`; BUG-003 fix | merged |

## 2. Decisions made

**D-03 — Fallback language: Python 3.11 (standard library) + pytest, pygame-ce optional headless viewer.**
Full reasoning, rejected alternatives and the port contract: `docs/FALLBACK_ENGINE.md`, `docs/DECISION_LOG.md`.
Key point: **the delivery engine is unchanged** — Godot 4.8-stable is still the target. Python is the *verification
twin* that runs real tests now and becomes the acceptance oracle for the GDScript port later.

## 3. Internet research (with dates)

| Source | Date read | Key finding |
|---|---|---|
| <https://godotengine.org/download/linux/> | 2026-12-12 | Godot 4.8 stable, 10 Dec 2026 |
| <https://api.github.com/repos/godotengine/godot/releases> | 2026-12-12 | `4.8-stable` confirmed `prerelease=false` |
| `codeload.github.com` source tarball | 2026-12-12 | Reachable (HTTP 200) — source build is *theoretically* possible but the toolchain is incomplete |
| `kenney.nl`, `opengameart.org`, `itch.io` | 2026-12-12 | **All unreachable** (`000`) — asset acquisition blocked (B-08) |

## 4. Bugs found and fixed

| ID | Symptom | Cause | Fix | Evidence |
|---|---|---|---|---|
| **BUG-003** | Diagonal walking was 1.41× faster than walking straight | `isqrt()` applied to the unscaled vector, so `(1,1)` normalised to `(1,1)` | Scale to MILLI before the integer square root; one signed rounding helper | `docs/issues/BUG-003.md`, 4 regression tests |

The bug was caught by a behavioural test written before any code shipped. No release was affected.

## 5. Tests and real results

```
$ python -m pytest -v
collected 13 items
tests/test_collision.py ....        [ 30%]
tests/test_determinism.py .....     [ 69%]
tests/test_regression_bug003.py ....[100%]
13 passed in 0.08s
```

Additional verification this checkpoint:

| Check | Result |
|---|---|
| `.gitignore` matches 9/9 artefact paths | PASS |
| `assets/` not ignored (`rc=1`) | PASS |
| No deletions anywhere in git history | PASS |
| Planning doc SHA-256 unchanged 3/3 | PASS |
| PR #2, #3 mergeable, merged | PASS |

## 6. Blockers (updated)

| ID | State | Note |
|---|---|---|
| B-01 | OPEN | Godot binary cannot be installed. Now partially mitigated by the fallback twin — logic is testable, engine is not |
| B-02 | OPEN | No display; no visual review possible |
| B-03 | OPEN | No audio device; no listening possible |
| B-04 | RESOLVED | Drive write verified |
| B-05 | OPEN | Repository is private; making it public needs the owner's decision |
| B-06 | OPEN | Branch protection state unknown (API 403) |
| B-07 | WORKAROUND | `gdtoolkit` in a venv; Python harness is the stronger evidence for logic |
| B-08 | OPEN | Asset hosts unreachable — P0-05 at risk |
| B-09 | OPEN | `issues: write` missing; issue texts live in `docs/issues/` |

## 7. Next single task

**DEV-002 — Content data layer (C4): item/quest/dialogue data with schema validation.**
Reason for this order: every later phase (inventory, quests, NPC dialogue) depends on content being data, not code.
Validating it now means content mistakes surface in a test, not in a Godot runtime error we cannot see.

## 8. Honest limits of this checkpoint

- **The game has never been rendered or played.** No screen has been seen, no sound heard.
- Nothing has run inside Godot. The GDScript port does not exist yet.
- 13 tests cover movement maths and collision only — no inventory, no combat, no story content yet.
- "13 passed" proves the logic in those tests, nothing about feel, art or audio.
