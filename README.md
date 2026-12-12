# AETHERFALL — Echoes of the Shattered Heart

> A hand-built 2D pixel-art top-down open-world RPG in Godot 4 / GDScript.
> You are the last Memory Warden: the world's memory library broke, and everything that was recorded is now
> contested. Recover the shards, listen to the Echoes, and decide who gets to remember.

**Status:** early bootstrap — Phase 0. No playable build yet. See [`docs/PROGRESS.md`](docs/PROGRESS.md).

---

## Engine

| Item | Value |
|---|---|
| Engine | **Godot 4.8-stable** (2026-12-10), standard flavour (not .NET) |
| Language | GDScript, statically typed |
| Renderer | Compatibility (2D-first, wide hardware support) |
| Resolution | 1280×720, stretch `canvas_items`, aspect `expand` |
| Tile grid | 16×16 |

The engine version is **pinned**. Changing it requires its own test plan and its own pull request.

## Repository layout

```
docs/                  versioned source of truth (design, decisions, blockers, dev logs)
docs/planning/         the owner's three project documents, hash-verified copies
assets/                game assets; every file listed in assets/CREDITS.md
data/                  item / quest / dialogue data
scenes/ scripts/ autoloads/     (added in later phases)
```

## How to work on it

Read [`CONTRIBUTING.md`](CONTRIBUTING.md) first — it contains the binding working rules.
Current state, what is blocked and why: [`docs/ENVIRONMENT.md`](docs/ENVIRONMENT.md) and [`docs/BLOCKERS.md`](docs/BLOCKERS.md).

## Licensing

- **Code and documentation:** MIT — see [`LICENSE`](LICENSE).
- **Assets:** each one has its own licence, recorded in [`assets/CREDITS.md`](assets/CREDITS.md). MIT on code does not
  make assets MIT.

## Verified state (do not trust this without checking the linked evidence)

| Area | State |
|---|---|
| Godot 4.8-stable pinned | verified against godotengine.org + GitHub releases API |
| Godot engine runnable in the build sandbox | **blocked** — binary download blocked by network allowlist |
| Gameplay code | none yet |
| Visual / audio review | **blocked** — no display, no audio device in the sandbox |

Anything not proven is marked `BLOCKED` on purpose. This project does not report unperformed checks as done.
