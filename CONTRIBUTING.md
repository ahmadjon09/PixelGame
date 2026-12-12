# CONTRIBUTING — how work happens in AETHERFALL

This is the working agreement for the project. It is derived from the three project documents and is binding for
every change, human or agent.

## 1. Golden Rules

1. **One phase at a time.** Never start Phase N+1 until Phase N's Gate Check passes.
2. **One small task per pull request.** Each task gets its own definition of done.
3. **Analyse before building.** Write the goal, inputs and acceptance criteria first.
4. **Research before building.** Check the current official Godot documentation and record the URL and date.
5. **Decide, don't stall.** Compare options, choose rationally, write it in `docs/DECISION_LOG.md`.
6. **Test before declaring done.** Real commands, real output. Passing tests are evidence; assumptions are not.
7. **Never hide an error.** No silencing warnings, no deleting code to make a red error green. Find the root cause.
8. **Never claim an unperformed check.** If it could not be seen, heard, or run, mark it `BLOCKED`.
9. **Assets need provenance.** No asset without a verified licence in `assets/CREDITS.md`.
10. **Ask before irreversible or public actions.** Publishing, spending money, deleting data, or making a repository
    public require the owner's explicit consent.

## 2. Task flow

```
define goal + acceptance criteria
  -> research (official docs, dated links)
  -> decision log entry
  -> small commits on a branch
  -> run tests, capture real output
  -> PR with: what changed / how tested / results / limits
  -> merge only when its own rules pass
  -> dev log checkpoint (repo docs/ is the source of truth, Google Drive mirrors it)
  -> next single task
```

## 3. Branch and PR rules

- Branch names: `feature/<phase>-<short-name>` or `fix/<short-name>`.
- Commit messages: `type(scope): short description` — e.g. `feat(world): add island tilemap`.
- PR body must contain: summary, issue link, exact test commands, real results, limitations, and screenshots or video
  **only if they actually exist**.
- Never bypass branch protection or required review. If permission is missing, record the blocker in
  `docs/BLOCKERS.md` and leave the PR ready.
- Never force-push a shared branch. Never rewrite merged history.

### Known deviation (current sandbox session)

This agent session is bound to a single branch (`arena/...`). Separate `feature/...` branches cannot be created or
pushed, so work is done on the session branch and merged to `main` with a PR. This is recorded in
`docs/BLOCKERS.md` and restated in every PR. It is a session limitation, not a policy change.

## 4. Bug protocol

1. Reproduce: exact steps, expected vs actual.
2. Write the repro in `docs/issues/<bug>.md` (or a GitHub Issue labelled `bug` when permission exists).
3. Find the root cause by reading the real error, not by guessing.
4. Fix the smallest thing that removes the cause, on a `fix/` branch.
5. Add a regression test that fails before the fix and passes after.
6. Document: symptom → cause → fix → test.

## 5. Code rules (GDScript)

- Static typing everywhere: `var speed: float = 200.0`, `func move(delta: float) -> void:`.
- `snake_case` for variables, functions and files.
- Signals go up, method calls go down. No reaching through `../../`.
- Physics in `_physics_process()`, visuals/UI in `_process()`.
- `CharacterBody2D`: set `velocity`, call `move_and_slide()` with no arguments. Never declare a local `velocity`.
- Cache node references with `@onready`. No `$Node` lookups inside `_process()`.
- Input through Input Map actions only. Never hardcode key constants.
- Autoloads only for genuinely global systems.
- Composition over inheritance. Small state machines over deep hierarchies.
- Split scripts by responsibility, not by an arbitrary line count. 200 lines is a smell, not a law.

## 6. Content rules

- Story, names, dialogue and world setting must follow `docs/planning/KATTA_STORY_SOUND_VA_UI.md`
  and `docs/planning/AGENT_QOSHIMCHA_VA_STORY.md`.
- Never copy another game's UI graphics, layout, dialogue, names or music.
- All player-facing strings are localisation keys from the start (English first; Uzbek/Russian later).
- No FOMO, no mandatory dailies, no paid gacha, no infinite grind.

## 7. Documentation

- `docs/` inside the repo is the versioned source of truth.
- Google Drive mirrors checkpoints: dev log per phase, progress table, decision log.
- Every checkpoint records: date, commit SHA, issue/PR URL, test commands and real results, blockers, next task.
- Never write secrets, tokens or passwords into code, PRs, or Drive documents.
