# FALLBACK ENGINE — what we build while Godot cannot run

**Status:** active fallback (provisional, reversible). **Owner approval:** granted 2026-12-12 ("agar Godot ni o'rnatib
ishlata olmasang, eng yaxshi o'zing qila oladigan program tilini tanlashing mumkin"). The owner also granted autonomy
to continue without stopping.

**This document explains the choice in plain language, including why it is the risky option and what would replace it.**

---

## 1. The situation, honestly

Godot 4.8-stable is the project engine and stays pinned (`docs/DECISION_LOG.md`). But at the time of writing:

- the Godot binary cannot be downloaded or installed in the build sandbox (TLS-blocked hosts, `curl exit 35`);
- there is no display, no GPU and no audio device;
- therefore no GDScript can be executed, no scene can be imported, no frame can be measured.

If we wrote GDScript only, every line would be **unverified writing** until the environment changes. The project rules
forbid reporting unverified work as done, so that is not acceptable as the only path.

## 2. The choice

> **Reference simulation in Python 3.11 (standard library only), with pygame-ce 2.5.5 as an optional headless viewer.**
> Godot/GDScript remains the delivery engine. The Python simulation is the *verification twin* that defines the
> behaviour GDScript must later reproduce.

### Why Python

| Reason | Explanation |
|---|---|
| Already present and proven in this environment | Python 3.11.2 runs; `pytest` and `pygame-ce` installed from PyPI, which the sandbox allowlist permits |
| Standard library only for the core | No dependency can break the simulation; `dataclasses`, `random`, `json`, `enum` are enough |
| Fast, honest test loop | `pytest` in this container gives real pass/fail evidence on every commit |
| Directly tests C0–C7 | Determinism, input-as-data, headless observation, save round-trip, accessibility metadata — all testable without a GPU |
| Easy to port | The logic is small, explicit and typed; porting to GDScript is mechanical, and the Python suite becomes the expected-behaviour oracle |
| Zero licence friction | Our own code, MIT, no unknown-provenance assets needed |

### Why not the alternatives

| Option | Why rejected |
|---|---|
| **GDScript only** | Cannot execute. Zero evidence. Violates the project's own honesty rule. |
| **Build Godot from source** | Possible in principle (codeload serves the source), but: no scons, no X11/ALSA/XInput headers, no apt access, ~2 vCPU / 3.8 GB. A multi-hour build with high failure probability, and it would still need a display for real visual proof. Kept as a long-shot experiment, not a plan. |
| **JavaScript / Node** | Node is available, but the browser/runtime gap is the same as Python and it needs a window or a canvas to show anything; `playwright`'s browser CDN is also blocked. No advantage. |
| **Rust / C++** | Excellent engines (Bevy, SDL), but toolchain setup, compile time and unsafe-failure modes are worse for a headless, fast-iteration verification loop. |
| **Another engine (e.g. a web engine)** | Changes the delivery engine the owner explicitly pinned. Out of scope. |

## 3. Which layer is which — and why this is not wasted work

```
            ┌───────────────────────────────────────────────┐
            │  Layer 3  PRESENTATION                        │  Godot scenes, TileMapLayer, UI (later)
            │           scene root, sprites, camera, HUD    │  pygame-ce headless snapshots (now)
            ├───────────────────────────────────────────────┤
            │  Layer 2  ADAPTERS                            │  keyboard -> Intent, save file <-> dict
            │           input map, transport, storage       │  (engine-specific)
            ├───────────────────────────────────────────────┤
            │  Layer 1  SIMULATION  (engine-independent)    │  ONE implementation of the rules
            │           intents, world, movement, collision,│  written now in Python, ported to GDScript
            │           quests, inventory, save schema      │  when the engine can run
            └───────────────────────────────────────────────┘
```

`docs/HARNESS_SPEC.md` (C0–C7) already required this split: simulation never touches rendering, input devices,
wall-clock or network. The fallback simply *executes* that requirement now instead of after Godot arrives.

**Port contract:** for every simulated subsystem we keep (a) a scenario, (b) the expected result, (c) the tick-by-tick
trace hash. When the GDScript port exists, it must reproduce the same scenarios at the same tick rate. Any divergence
is a bug in one of the two, and we will know immediately which.

## 4. Rules the fallback must obey

1. **The delivery engine does not change.** Godot 4.8-stable stays the target. This is not an engine switch.
2. **No gameplay decision may depend on Python-only behaviour** (e.g. arbitrary-precision integers, dict ordering
   assumptions in serialised output). Everything must survive a GDScript port.
3. **Determinism is mandatory:** fixed tick, seeded RNG owned by the simulation, no wall-clock inside the sim.
4. **The tests are the asset.** Scenarios, traces and expected results are committed; they are the specification of the
   game rules.
5. **Every fallback artefact is labelled.** Files under `tools/` and `tests/` say that they are the verification twin,
   not the shipped game.
6. **When Godot becomes available**, the port is a normal task: same scenarios, same trace hashes, then visual review.
   The fallback does not get deleted; it stays as a regression oracle.
7. **Never claim runtime or visual proof we do not have.** Python tests prove logic. They do not prove the game looks
   or feels right.

## 5. What can and cannot be proven this way

| Provable now | NOT provable now |
|---|---|
| Movement maths, normalised diagonals, collision resolution | How it feels, camera smoothing, input latency |
| Tick determinism, replay of an input script | Rendering, sprite layering, visual clarity |
| Inventory/quest/save rules, double-reward guards | Import/serialise behaviour of `.tres` files |
| Content validation (schemas, ids, accessibility fields) | Audio balance, mixing, subtitle timing in motion |
| Data-driven content loading | Real Windows/macOS/Linux export |

Visual and audio work stays **BLOCKED** (B-02, B-03) until the environment changes — no exceptions.

## 6. Exit criteria for the fallback

The fallback stops being the primary verification path when **both** are true:

1. A Godot binary is available in the environment (allowlist change, manual placement, or a new image).
2. A headless import of the pinned project exits 0 and one scenario replays with the same trace hash as Python.

Until then, the fallback is the only place where gameplay behaviour is genuinely tested, and every claim about the game
is limited to what those tests cover.

---

## 7. Current implementation state (updated per task)

| Component | File | State |
|---|---|---|
| Integer vector maths | `tools/aether_sim/vec.py` | done, tested (BUG-003 fixed) |
| Intent model (C1) | `tools/aether_sim/intent.py` | done, validates unknown actions |
| World tiles + collision query | `tools/aether_sim/world.py` | done, ASCII world builder |
| Player movement | `tools/aether_sim/player.py` | done, integer-only, normalised diagonals |
| Simulation loop + snapshot + trace hash (C0/C2) | `tools/aether_sim/sim.py` | done |
| Test suite | `tests/` | 13 tests, all passing |
| Content validation (C4) | — | next |
| Headless run + summary (C5) | — | next |
| Save round-trip (C6) | — | later |
| Accessibility metadata (C7) | — | later |

Run it: `python -m pytest -q` — evidence in `docs/verification/DEV-001.md`.

| Animation state (facing, clip, frame clock) | `tools/aether_sim/animation.py` | done, tick-driven, in every snapshot |
| Headless runner (C5) | `tools/run_headless.py` | done, 4 scenarios, exit code enforced |
| Quest runtime + save envelope (C6) | `tools/aether_sim/state.py` | done, double-grant guard tested |
| Input map + layers as data | `tools/aether_sim/config/input_map.py` | done, generates `project.godot` |
