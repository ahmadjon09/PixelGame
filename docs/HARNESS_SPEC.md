# HARNESS_SPEC — engine-independent verification contract (C0–C7)

Why this file exists: the build sandbox currently cannot run Godot (B-01 in `docs/BLOCKERS.md`). Everything we build
must stay verifiable **without** the engine's renderer, otherwise we would be writing code we can only hope works.

This is a contract, not an implementation yet. It is deliberately engine-agnostic so it survives any engine decision.

## The rule

> Gameplay code must never depend on rendering, input devices, wall-clock time, or the network.
> Those four things are connected only at the outermost layer.

A realistic-looking scene **is not** evidence that gameplay works. The tests below are evidence.

## C0 — Deterministic simulation core

- Simulation advances only through an explicit `step(dt)` call supplied by the caller.
- No `Time.get_ticks_msec()`, no `OS.get_ticks()`, no frame counting inside simulation logic.
- Fixed timestep is defined by constants (`TICK_RATE = 60`), never by real frame duration.
- Randomness comes only from a seeded, owned RNG instance. No global RNG in simulation.

**Test:** run the same seed + same input script twice, compare serialised state. Must be identical.

## C1 — Input as data

- Simulation consumes an intent struct (`move_x`, `move_y`, `interact`, `attack`, `dash`), never raw key codes.
- Keyboard/mouse mapping exists only in the input adapter.
- A replay file of intents fully reproduces a session.

**Test:** feed a recorded intent script, assert final position/state.

## C2 — View is replaceable

- The simulation exposes a read-only state snapshot: positions, animation ids, HUD values.
- At least two consumers exist: a real renderer and a headless observer.
- The headless observer records snapshots for tests (text/JSON), no display required.

**Test:** headless run of the same scenario produces the expected snapshot sequence.

## C3 — Network seam is present but unused

- Intents are values, so they can be sent over a network later without rewriting gameplay.
- Simulation ownership is a single authority; no gameplay code assumes "this is the local player".
- Co-op (2–4 players) means N intent sources feeding the same authority, not a second game loop.

**Test:** a second simulated intent source can drive a second actor in the same world in tests.

## C4 — Content is data, not code

- Items, dialogues, quests, enemies are data (resources / JSON / tables) loaded at runtime.
- Adding content must not require editing gameplay scripts.

**Test:** a fixture content pack loads, validates (schema + ids), and is rejected when malformed.

## C5 — Headless smoke run

- `make headless` (or equivalent single command) runs the scenario suite with no display and exits non-zero on failure.
- It prints a machine-readable summary: scenario name, ticks simulated, result.
- Requires no audio device, no GPU, no window.

**Test:** exit code 0 for the default suite; a deliberately broken scenario exits non-zero.

## C6 — Save round-trip and double-transaction guard

- World state serialises to a versioned format (`version` field first).
- Loading a save then saving again yields equivalent state (idempotent round trip).
- A quest reward can only be granted once: re-loading mid-transaction cannot double-grant.

**Test:** save → load → save, diff states; replay a reward transaction twice, assert single grant.

## C7 — Accessibility is testable

- Every critical audio cue has a visible equivalent (icon, text, animation) — asserted in data.
- Subtitles/captions available for all voiced/locution content.
- Independent volume buses: `Master`, `Music`, `SFX`, `Ambience`, `UI`, `Voice`.
- Colour is never the only carrier of meaning.

**Test:** content validation fails if a critical cue lacks a visual alternative; settings round-trip persists.

## Definition of done for any gameplay task

A task is done when its behaviour is covered by at least one C0–C7 test, the command that runs it is written in
`docs/PROGRESS.md`, and the real output is pasted into the task's verification file. Engine-level and visual checks are
recorded separately, and marked `BLOCKED` when they cannot be run.
