# 🎮 AETHERFALL: Echoes of the Shattered Heart
## MASTER PLAN — Step-by-Step AI Agent Execution Guide

**Version:** 1.0 | **Date:** 2026-12-12 | **Engine:** Godot 4.x (latest stable) | **Language:** GDScript
**Platform (Phase 1):** Desktop (Windows / Linux / macOS) | **Later:** Online multiplayer co-op
**Document owner:** AI Agent (autonomous execution, no human intervention required)

---

## 📖 HOW TO USE THIS DOCUMENT (READ FIRST)

This document is the **single source of truth** for building the game *AETHERFALL*.
You (the AI agent) must follow it **exactly, step by step, in order**.

### The Golden Rules (NEVER BREAK THESE)

1. **ONE PHASE AT A TIME.** Never start Phase N+1 until Phase N is 100% complete
   and its **Gate Check** (acceptance criteria) passes. If a gate fails, fix it first.
2. **DEEP THINKING BEFORE EVERY PHASE.** Before starting any phase, write a short
   analysis document (in Drive: `03_DesignDocs/`) answering:
   - What exactly am I building in this phase?
   - What are the risks and edge cases?
   - What does the current Godot 4 documentation / community say about this?
   - What is my step-by-step implementation order?
3. **SEARCH THE INTERNET BEFORE EVERY PHASE.** Godot 4 evolves fast. Before each
   phase, search for the latest docs, tutorials, and known pitfalls for the exact
   systems you are about to build (e.g. "Godot 4 TileMapLayer physics layer",
   "Godot 4 multiplayer ENet 2026"). Record what you found in the dev log.
4. **SELF-CONSULTATION (DECISION LOG).** When you face a design or technical choice,
   do NOT ask the human. Instead: list the options, weigh pros/cons, pick one,
   and write the reasoning into `03_DesignDocs/DECISION_LOG.md`. Then proceed.
5. **BUG PROTOCOL (AUTONOMOUS).** When a bug appears:
   1. Reproduce it and write the exact steps.
   2. Create a GitHub **Issue** with label `bug`.
   3. Find the root cause (read error output carefully — Godot prints precise errors).
   4. Fix it on a branch `fix/<short-name>`, test it, open a **clean PR**.
   5. After merge, document it in the dev log: symptom → cause → fix.
   Never guess blindly — read the error, inspect the scene tree, add debug prints.
6. **GITHUB WORKFLOW (MANDATORY FOR EVERY PHASE).**
   - Create a GitHub **Issue** per phase/feature before coding.
   - Work on a branch: `feature/<phase>-<short-name>` (e.g. `feature/p2-tilemap-world`).
   - Open a **clean Pull Request** when done: title, description, screenshots/video
     of the running game, checklist of what was tested.
   - Merge only after the PR checklist passes. Delete the branch after merge.
   - Commit messages: `type(scope): short description` (e.g. `feat(world): add TileMapLayer island`).
   - Keep the repo perfect: README.md, .gitignore (Godot template), LICENSE, CONTRIBUTING.md.
7. **GOOGLE DRIVE DOCUMENTATION (MANDATORY AFTER EVERY PHASE).**
   - Write a **Dev Log** file: `01_DevLogs/DevLog_<Phase>_<YYYY-MM-DD>.md` covering:
     what was built, internet research done, decisions made, bugs found & fixed,
     how it was tested, screenshots, and what comes next.
   - Update `00_MASTER_PLAN/PROGRESS.md` with the phase status (✅ done / 🔄 in progress).
8. **FREE ASSETS ONLY.** Use only CC0 / public-domain assets from the approved
   sources in Section 6. Every downloaded asset MUST be recorded in
   `assets/CREDITS.md` (name, author, URL, license) inside the repo AND in Drive
   `02_Assets/`. Never use ripped sprites or NC (non-commercial) assets.
9. **CODE QUALITY.** Follow the GDScript rules in Section 7. Small scripts
   (<200 lines), typed variables, signals for communication, composition over inheritance.
10. **TEST BEFORE YOU DECLARE DONE.** Run the game, play it, break it on purpose,
    fix what breaks, then run the gate check. A phase is done only when the game
    runs without errors in the Output panel.

---

## 🌍 THE GAME — STORY & CONCEPT

### Title
**AETHERFALL: Echoes of the Shattered Heart**

### The Story (unique concept — a mix of many great stories, unlike any single existing game)

Long ago, the world of **Aetheria** was held together by the **Aether Heart** — a living
crystal that stored the memories of every creature that ever lived. When the Heart
shattered in an event called **The Sundering**, the world broke into floating
**time-islands**, each one frozen inside a different moment of history. The sky above
them is slowly turning to ash — the **Void** is consuming the world, memory by memory.

You are the **last Memory Warden** — a keeper who can walk between the islands and
carry memories. Your mission: recover the scattered **Memory Shards**, help the
**Echoes** (ghosts of the dead who do not know they are dead) remember their lives
and find peace, and rebuild the Aether Heart before the Void takes everything.

### The Five Time-Islands (open world regions)
| # | Island | Era | Theme | Enemies | Echo NPCs |
|---|--------|-----|-------|---------|-----------|
| 1 | Verdant Wilds | Ancient forest | Green, ruins, rivers | Slimes, wolves, treants | Elder spirit, lost child |
| 2 | Sunken Kingdom | Flooded city | Blue, coral, sunken towers | Eels, crab knights, leviathan | Drowned queen, sailor |
| 3 | Ember Forge | Volcanic forge | Red, lava, metal | Imps, golems, fire drakes | Blacksmith ghost, miner |
| 4 | Frostbound Peaks | Frozen ruins | White, ice, aurora | Ice wraiths, yetis, frost wyrms | Frozen scholar, hunter |
| 5 | Sky Citadel | Floating sky city | Purple, clouds, stars | Sky harpies, storm knights, void dragon | Star cartographer, sky captain |

### Why players won't get bored (design pillars)
1. **EXPLORE** — open world, hidden secrets, lore tablets, secret rooms, rare chests.
2. **FIGHT** — fast action combat: sword combos, elemental magic (fire/ice/lightning),
   dodge-roll, parry, boss fights with unique patterns.
3. **REMEMBER** — emotional story: every Echo has a personal quest about their life
   and death; collecting their memories unlocks new abilities and reveals the truth
   about The Sundering.
4. **BUILD** — crafting: forge weapons, brew potions, build a home base (the Warden's
   Sanctuary) where you can rest, craft, and store items.
5. **TOGETHER (later)** — online co-op: 2–4 players enter **Memory Raids** (dungeons),
   fight bosses together, share loot. Friends play together over the internet.

### Core systems list (what the agent must build, in order)
Movement → World/Tilemaps → Health/Stamina → Inventory → Combat → NPCs/Dialogue →
Quests → Enemy AI → Day/Night & Weather → Crafting → Save/Load → Audio → UI/Polish →
Multiplayer → Release.

---

## 🛠️ TECH STACK

| Component | Choice |
|-----------|--------|
| Engine | **Godot 4.x latest stable** (check godotengine.org for the newest release) |
| Language | **GDScript** (typed, static typing ON) |
| Version control | **GitHub** — public repo, branch + PR workflow |
| Documentation | **Google Drive** — this plan, dev logs, design docs, asset credits |
| Art | Free **CC0** pixel art (Section 6) — 16×16 tiles, top-down |
| Audio | Free CC0 music/SFX (Kenney audio packs, OpenGameArt) |
| Multiplayer (Phase 13) | Godot built-in **ENet** multiplayer + RPCs (no paid servers needed) |
| Export (Phase 14) | Godot export templates → itch.io + GitHub Releases |

### Godot 4 project settings (set in Phase 0)
- Rendering: **Compatibility** renderer (best for 2D + wide hardware support).
- Window: 1280×720, stretch mode `canvas_items`, aspect `expand`.
- Physics: 60 ticks/sec. Default gravity irrelevant (top-down, no gravity).
- Input Map actions (never hardcode keys): `move_up/down/left/right`, `interact`,
  `attack`, `dash`, `spell`, `inventory`, `pause`, `sprint`.
- Collision layers: 1=player, 2=enemies, 3=projectiles, 4=world, 5=pickups, 6=triggers.

---

## 📁 WORKSPACE STRUCTURE

### Google Drive (create this exact structure in Phase 0)
```
AETHERFALL/
├── 00_MASTER_PLAN/
│   ├── MASTER_PLAN.md        ← this file
│   └── PROGRESS.md           ← agent updates after every phase
├── 01_DevLogs/
│   └── DevLog_<Phase>_<date>.md
├── 02_Assets/
│   ├── CREDITS.md            ← every asset: name, author, URL, license
│   └── (downloaded asset packs, organized by type)
├── 03_DesignDocs/
│   ├── DECISION_LOG.md       ← every design/technical decision + reasoning
│   └── <Phase>_Analysis.md   ← deep-thinking doc before each phase
└── 04_Releases/
    └── (exported builds + release notes)
```

### GitHub repo structure
```
aetherfall/
├── README.md                 ← game pitch, screenshots, how to run, credits
├── LICENSE                   ← MIT or CC0 for code
├── CONTRIBUTING.md           ← how the agent works (branch/PR rules)
├── .gitignore                ← Godot 4 template
├── project.godot
├── assets/                   ← raw assets (textures/, audio/, fonts/)
├── autoloads/                ← game_state.gd, audio_manager.gd, save_manager.gd
├── scenes/
│   ├── player/  enemies/  npc/  world/  ui/  items/  effects/
├── scripts/                  ← shared components (health_component.gd, etc.)
├── data/                     ← item/quest/dialogue data (Resources / JSON)
└── docs/                     ← mirrors of Drive docs (dev logs, decisions)
```

---

## 🎨 APPROVED FREE ASSET SOURCES (CC0 ONLY)

| Source | URL | Notes |
|--------|-----|-------|
| **Kenney.nl** | https://kenney.nl/assets | All CC0. Pixel Platformer, RPG packs, audio packs. Best starting point. |
| **itch.io free assets** | https://itch.io/game-assets/free | Filter: Pixel Art, CC0. E.g. Pixel Frog packs, 0x72 Dungeon Tileset II, Ninja Adventure (16×16 top-down, CC0). |
| **OpenGameArt.org** | https://opengameart.org | Filter by CC0 license. LPC (Liberated Pixel Cup) character generator for custom characters. |
| **ansimuz (itch.io)** | https://ansimuz.itch.io | Sunny Land & Gothicvania — high-quality CC0 packs. |

**Asset rules:** 16×16 grid only (don't mix 16×16 and 32×32). Record EVERY download in
`assets/CREDITS.md` + Drive `02_Assets/CREDITS.md`. Keep original ZIPs in Drive,
extracted files in the repo. If a pack's license is unclear → skip it, find another.

---

## 📏 GDScript CODE RULES (from Godot 4 best practices)

1. **Static typing everywhere:** `var speed: float = 200.0`, `func move(delta: float) -> void:`.
2. **snake_case** for variables/functions/files. One script per node. Scripts < 200 lines —
   split big scripts into component nodes (HealthComponent, Hitbox, Hurtbox, StateMachine).
3. **Signals go UP, method calls go DOWN.** Child emits signal → parent listens.
   Never reach deep into other scenes with `../../` paths.
4. **Physics in `_physics_process()`, visuals/UI in `_process()`.** Always use `delta`.
5. **CharacterBody2D:** set `velocity`, call `move_and_slide()` with NO arguments (Godot 4).
   Never declare a local `var velocity` (it shadows the built-in and breaks movement).
6. **@onready** for node references: `@onready var sprite: Sprite2D = $Sprite2D`.
   Cache node lookups — never `$Node` inside `_process()`.
7. **Autoloads only for truly global systems:** GameState (player stats, flags),
   AudioManager, SaveManager, EventBus. Everything else: pass references or signals.
8. **Composition over inheritance.** Reusable behaviors = small scenes you instance.
9. **State machines** for player/enemies/NPCs (Idle, Move, Attack, Hurt, Dead...).
10. **Input via Input Map actions only** — never `KEY_W` or mouse button constants in code.
11. **Doc comments** (`##`) on exported variables and public functions.
12. Enable warnings in Project Settings: UNTYPED_DECLARATION, UNSAFE_PROPERTY_ACCESS,
    UNSAFE_CAST — fix every warning the engine reports.

---

## 🚦 PHASES — EXECUTE IN ORDER (ONE AT A TIME)

> For EVERY phase: (1) write the analysis doc, (2) search the internet for latest info,
> (3) create a GitHub Issue, (4) branch, (5) implement step by step, (6) test + gate check,
> (7) PR + merge, (8) Drive dev log + PROGRESS.md update.

---

### PHASE 0 — SETUP & FOUNDATIONS
**Goal:** Everything is ready so the agent can build for weeks without confusion.

1. Install the latest stable **Godot 4.x**; verify version in the editor.
2. Create the **GitHub repo** `aetherfall` (public). Add README.md, LICENSE (MIT),
   CONTRIBUTING.md (copy the Golden Rules), .gitignore (Godot 4 template).
3. Create the **Google Drive** folder structure from Section "Workspace Structure".
   Upload this MASTER_PLAN.md to `00_MASTER_PLAN/`. Create empty `PROGRESS.md`.
4. Create the Godot project: Compatibility renderer, 1280×720, stretch canvas_items.
5. Configure the **Input Map** actions listed in Tech Stack.
6. Configure **collision layers** (1–6) and physics tick rate (60).
7. Create the repo folder structure (scenes/, scripts/, autoloads/, assets/, data/).
8. Download the first CC0 asset packs (Kenney Pixel Platformer + one 16×16 top-down
   tileset from itch.io). Record them in CREDITS.md (repo + Drive).
9. Create the **main scene** `main.tscn` with a Node2D root + a test label "AETHERFALL".
   Run it — it must open without errors.
10. First commit → push → open PR "chore: project setup" → merge.

**✅ GATE CHECK:** Repo exists with README/LICENSE/.gitignore; Drive structure exists;
project opens and runs; Input Map actions exist; CREDITS.md has ≥2 packs recorded.

---

### PHASE 1 — PLAYER MOVEMENT & CAMERA
**Goal:** A character that moves smoothly in 8 directions with a camera that follows.

1. Search internet: "Godot 4 CharacterBody2D top-down movement best practices".
2. Create `scenes/player/player.tscn`: CharacterBody2D root + AnimatedSprite2D +
   CollisionShape2D (RectangleShape2D, slightly smaller than sprite) + Camera2D.
3. Write `player.gd`: 8-direction movement from Input Map actions, normalized velocity,
   `move_and_slide()` in `_physics_process()`, sprint (Shift) + speed tuning via @export.
4. Add a simple state machine (Idle / Move / Sprint) with an AnimationPlayer or
   AnimatedSprite2D using placeholder CC0 sprites (walk cycle, 4 directions if available).
5. Camera2D: position smoothing ON, drag margins, limits set to world bounds later.
6. Add a debug scene `scenes/world/test_world.tscn` with a plain background color and
   a few solid blocks (StaticBody2D) to test collision.
7. Test: move in all directions, sprint, collide with blocks, camera follows smoothly.
   Fix any stutter (check: only ONE script calls move_and_slide; no local velocity var).

**✅ GATE CHECK:** Player moves 8 directions at consistent speed on any machine,
collides correctly, camera follows with smoothing, no errors in Output panel.

---

### PHASE 2 — THE OPEN WORLD (TILEMAPS + FIRST ISLAND)
**Goal:** A walkable open-world island painted with TileMapLayer.

1. Search internet: "Godot 4 TileMapLayer physics layer tutorial 2026".
2. Import the 16×16 tileset. Create a TileSet with a **Physics Layer**; draw collision
   polygons on solid tiles (walls, water, cliffs, trees).
3. Create `scenes/world/island_1_verdant.tscn`: Node2D root + TileMapLayer nodes:
   - `GroundLayer` (grass, paths, water)
   - `ObstacleLayer` (trees, rocks, walls — with physics)
   - `DecorationLayer` (flowers, signs — no physics, drawn above player for canopy effect)
4. Paint a first island (~100×100 tiles): forest area, river, ruins, a small village
   clearing, hidden corner with a chest. Keep ground/obstacles on separate layers.
5. Place the Player in the island; set Camera2D limits to island bounds.
6. Add **Area2D trigger zones** at island edges (for later island travel).
7. Performance check: the island must run at 60 FPS. If not, reduce layer count or
   use chunked TileMapLayers (search "Godot 4 large tilemap performance").

**✅ GATE CHECK:** Player walks the whole island, collides with obstacles, cannot leave
bounds, 60 FPS, no errors. Screenshot in the PR.

---

### PHASE 3 — PLAYER SYSTEMS (HEALTH, STAMINA, INVENTORY)
**Goal:** The player becomes a real character with stats and items.

1. Create reusable `scripts/components/health_component.gd` (Node): max_health,
   take_damage(), heal(), signal `died`, signal `health_changed`. Instance it on Player.
2. Add **Stamina**: sprint/dash drain, regen over time, signal `stamina_changed`.
3. Add brief **invulnerability + sprite flash** after taking damage (don't block movement).
4. Create `data/item_data.gd` (Resource: id, name, icon, description, type, value).
   Create 10 starter items (potions, shards, food, key items) as .tres resources.
5. Build `scenes/ui/inventory_ui.tscn`: grid of slots, click/hover tooltips,
   keyboard open/close (Input Map `inventory`). Inventory logic in `scripts/inventory.gd`
   (array of {item, count}), signal `inventory_changed`.
6. HUD: health bar, stamina bar, hotbar (4 slots), shard counter. Connect via signals.
7. Test: damage, heal, death → respawn at Sanctuary; pick up items; inventory add/remove.

**✅ GATE CHECK:** Health/stamina work with signals; inventory adds/removes items;
HUD updates live; death/respawn works; no errors.

---

### PHASE 4 — COMBAT (MELEE, MAGIC, DASH)
**Goal:** Fast, satisfying action combat.

1. Create `scenes/combat/hitbox.tscn` (Area2D) + `hurtbox.tscn` (Area2D) with collision
   layers 3 (projectiles) / 2 (enemies). Hitbox deals damage via signal — never subtracts
   health directly from random parents.
2. **Sword attack:** 3-hit combo with timing windows, arc hitbox in facing direction,
   hit-stop (brief Engine.time_scale dip), screen shake, particles, SFX hooks.
3. **Dash/dodge-roll:** i-frames, stamina cost, cooldown, afterimages (ghost sprites).
4. **Magic:** 3 spells (Fireball, Frost Nova, Lightning Strike) — projectiles as
   instanced scenes from a `Spawner` node with exported PackedScene. Each spell has
   mana cost, cooldown, particles, light.
5. **Damage numbers:** floating labels (Label nodes pooled, tween up + fade).
6. Add a **training dummy** enemy (static, has HealthComponent) to test all attacks.
7. Juice pass: hit particles, knockback, camera shake, sound hooks (audio comes Phase 11).

**✅ GATE CHECK:** All 3 attacks + dash work on the dummy; combos chain correctly;
damage numbers show; no errors; feels good at 60 FPS.

---

### PHASE 5 — NPCs & DIALOGUE SYSTEM
**Goal:** Living characters with conversations — the heart of the story.

1. Create `scenes/npc/npc.tscn`: Area2D root + Sprite2D + CollisionShape2D (interaction
   radius) + interaction prompt ("E — Talk"). Emits signal `dialogue_started(npc)`.
2. Create `data/dialogue_data.gd` (Resource: lines[], speaker, choices[]) and a
   `scripts/dialogue_manager.gd` autoload: shows dialogue UI, typewriter effect,
   advance with interact, branching choices, signal `dialogue_finished`.
3. NPC **idle behavior**: wander between waypoints, face the player when near, simple
   state machine (Idle/Wander/Talk). Day/night-aware schedules (some NPCs appear at night).
4. Create the first **Echo NPCs** for Island 1: the Elder Spirit and the Lost Child —
   each with 3+ dialogue trees, lore hints, and a personal mini-quest hook.
5. Dialogue UI: name box, portrait, typewriter text, choice buttons, skip/advance.
   Pause world while dialogue is open (process_mode handling).

**✅ GATE CHECK:** Talk to both NPCs, choices branch correctly, dialogue pauses world,
typewriter works, no errors. Record dialogue in Drive `03_DesignDocs/` (story bible).

---

### PHASE 6 — QUEST SYSTEM
**Goal:** A quest engine that drives the whole story.

1. Create `data/quest_data.gd` (Resource: id, title, description, objectives[],
   rewards, next_quest). Objectives: talk_to, collect, kill, reach, deliver.
2. `scripts/quest_manager.gd` autoload: active quests, objective tracking, signals
   `quest_started`, `objective_updated`, `quest_completed`. Save-compatible state.
3. Quest UI: quest tracker (current objective on HUD), quest log panel (Tab),
   completion banner + rewards.
4. Implement the **main quest chain** for Island 1 (5 quests): meet the Elder →
   recover 3 shards → help the Lost Child → defeat the Forest Guardian → rebuild
   the first Heart fragment. Write full dialogue for each step.
5. Add 5 side quests (fetch, escort, exploration, mystery, delivery) with unique rewards.
6. Test full chain start→finish; check edge cases (talk before quest, collect before
   quest, reload mid-quest).

**✅ GATE CHECK:** Main chain completable end-to-end; side quests work; tracker/log UI
correct; no errors. Story bible updated in Drive.

---

### PHASE 7 — ENEMIES & AI
**Goal:** Enemies that feel alive — they patrol, chase, attack, and flee.

1. Create `scenes/enemies/enemy_base.tscn`: CharacterBody2D + HealthComponent +
   Hitbox/Hurtbox + state machine (Idle, Patrol, Chase, Attack, Hurt, Dead).
2. Detection: Area2D "sight" zone + line-of-sight raycast; chase when player in range;
   return to patrol when player escapes. Separation steering so enemies don't stack.
3. Build 3 enemy types for Island 1: **Slime** (hop + split), **Wolf** (fast lunge),
   **Treant** (slow, heavy slam, tanky). Each: unique stats, sprite, attack pattern, loot.
4. **Boss fight:** Forest Guardian — 3 attack patterns, phase change at 50% HP,
   arena lock (invisible walls), dramatic intro camera. This is the Island 1 climax.
5. Loot system: enemies drop items/shards (instanced pickups, magnet to player).
6. Spawn management: `Spawner` nodes with exported PackedScene + spawn points;
   respawn timers; difficulty scales slightly per island.

**✅ GATE CHECK:** All 3 enemies + boss behave correctly; boss fight is beatable and
fun; loot drops and pickups work; no errors; 60 FPS with 20 enemies on screen.

---

### PHASE 8 — DAY/NIGHT, WEATHER & WORLD EVENTS
**Goal:** A world that breathes — time, weather, and surprises.

1. `scripts/time_manager.gd` autoload: day counter, time-of-day (0–24h), speed control,
   signal `time_changed`. Full day = ~10 real minutes (tunable).
2. Lighting: CanvasModulate for day/night tint + PointLight2D for torches, fires, magic.
   Smooth transitions; night is dark but readable (moonlight + lights).
3. Weather system: rain, snow, fog, clear — particles + sound hooks + gameplay effects
   (rain = slippery? fire spells weaker in rain). Per-island weather tables.
4. **World events:** meteor shower (collect star shards), aurora night (rare, bonus XP),
   Void storm (dangerous, rare loot). Event scheduler with cooldowns.
5. NPC schedules: some NPCs only at night; shops close at night; monsters stronger at night.
6. HUD clock + calendar; sleeping at the Sanctuary advances time.

**✅ GATE CHECK:** Full day/night cycle runs smoothly; weather changes visuals + gameplay;
at least 2 world events trigger; NPC schedules work; no errors.

---

### PHASE 9 — CRAFTING, ECONOMY & HOME BASE
**Goal:** Players earn, craft, and build — reasons to keep playing.

1. `data/recipe_data.gd` + `scripts/crafting_manager.gd`: recipes (ingredients → result),
   crafting UI at workbenches, signal `item_crafted`.
2. Crafting tree: 15+ recipes — weapons (tiered swords), armor, potions, bombs, food,
   elemental charms. Each with stats shown in UI.
3. **Economy:** Shards = currency. Shop NPCs (buy/sell), prices scale with island.
4. **Home base — the Warden's Sanctuary:** a small island hub where players place
   furniture, plant memory-flowers (grow over time), store items in chests, rest to heal.
   Simple grid placement system.
5. Farming-lite: plant seeds → grow → harvest (tied to day/night cycle).
6. Balance pass: drop rates, prices, crafting costs — document numbers in Drive.

**✅ GATE CHECK:** Craft all 15 recipes; shop buy/sell works; Sanctuary placement +
farming works; economy is balanced (no infinite money exploit); no errors.

---

### PHASE 10 — SAVE / LOAD & WORLD PERSISTENCE
**Goal:** Players never lose progress.

1. `autoloads/save_manager.gd`: JSON saves to `user://savegame.json` (versioned format
   with `version` field for future migrations). Save: player stats, inventory, quests,
   world state (chests opened, enemies defeated, time, Sanctuary layout).
2. Main menu: Continue / New Game / Settings. Autosave every 2 minutes + on scene change.
3. Multiple save slots (3). Save corruption guard: backup file + validation on load.
4. World persistence: opened chests stay open, defeated bosses stay defeated,
   farmed plots keep growth stage.
5. Test: save mid-quest, quit, reload — everything identical. Test corrupted save recovery.

**✅ GATE CHECK:** Save/load round-trip is lossless; corrupted save recovers from backup;
3 slots work; no errors.

---

### PHASE 11 — AUDIO (MUSIC & SFX)
**Goal:** The game sounds as good as it looks.

1. `autoloads/audio_manager.gd`: SFX + Music buses, one-shot players for UI/combat,
   AudioStreamPlayer2D for positional sounds, music crossfade via tweens.
2. Download CC0 music (Kenney audio packs / OpenGameArt): menu theme, exploration theme
   per island (5 themes), boss theme, victory jingle. Record in CREDITS.md.
3. SFX: sword swings, hits, footsteps, pickups, UI clicks, spell casts, rain, thunder.
   Generate missing SFX with free tools if needed (record source in CREDITS).
4. Adaptive music: exploration ↔ combat crossfade based on nearest enemy.
5. Settings: master/music/SFX volume sliders, mute toggles. Persist in save.

**✅ GATE CHECK:** All actions have sounds; music crossfades correctly; volumes persist;
no audio errors or clipping.

---

### PHASE 12 — UI/UX POLISH & GAME FEEL
**Goal:** A game that feels professional and finished.

1. Main menu (animated background, logo, buttons), pause menu, settings, game-over screen.
2. Tutorial: contextual hints + a short intro area teaching move/attack/dash/interact.
3. Juice everywhere: screen shake, hit-stop, particles, tweened UI, damage vignette,
   low-HP heartbeat effect.
4. Accessibility: key rebinding UI, colorblind-safe health colors, text scaling.
5. Localization-ready: all strings in a `data/strings.csv` (English first; structure
   ready for Uzbek/Russian later).
6. Performance audit: profile with Godot's profiler; fix hotspots; target 60 FPS on
   modest hardware. Document results in the dev log.

**✅ GATE CHECK:** Full menu→gameplay→pause→game-over loop works; tutorial teaches the
basics; rebinding works; 60 FPS on test hardware; no errors.

---

### PHASE 13 — ONLINE MULTIPLAYER (CO-OP WITH FRIENDS)
**Goal:** Friends play together over the internet — the long-term vision.

> ⚠️ Start this phase ONLY after Phases 1–12 are complete and stable. Multiplayer
> multiplies complexity — a solid single-player base is mandatory.

1. Search internet: "Godot 4 multiplayer ENet RPC tutorial 2026" + "Godot 4 multiplayer
   best practices". Write the analysis doc carefully — this is the hardest phase.
2. Architecture: **host-authoritative** (one player hosts, others connect via IP/port
   or a free relay). Use `MultiplayerSpawner` + `MultiplayerSynchronizer` for player
   position/health; RPCs for attacks, pickups, dialogue.
3. Lobby system: host creates room (name + password), friends join by code/IP.
   Player list, ready check, character color/name selection.
4. Co-op scope (v1): shared open world (2–4 players), shared quests, shared loot
   (instanced per player to avoid fights), **Memory Raids** — instanced dungeons
   with co-op boss fights and revives.
5. Anti-desync measures: server validates damage, positions clamped, lag compensation
   for melee (generous hitboxes), ping display.
6. Chat system (simple text chat + quick emotes). Voice is OUT of scope for v1.
7. Test with 2+ machines (or two instances on one machine + port forwarding notes).
   Document how friends connect (LAN + port forwarding / free relay options).

**✅ GATE CHECK:** 2 players can join, move, fight, and complete a Memory Raid together
with acceptable latency; no desyncs in a 30-minute session; no errors.

---

### PHASE 14 — RELEASE & CONTINUOUS IMPROVEMENT
**Goal:** Ship it, then keep making it better.

1. Export templates: Windows, Linux, macOS builds. Test each build on a clean machine.
2. itch.io page: screenshots, trailer GIFs, description, tags. GitHub Release with
   versioned ZIPs + changelog.
3. CI/CD (GitHub Actions): automated export on every `main` merge; version tags.
4. Bug tracker: GitHub Issues with labels (bug, enhancement, balance, art, audio).
   Triage weekly; fix bugs via the Bug Protocol; release patch versions.
5. Content roadmap (post-launch): Islands 2–5 (repeat Phases 2/5/6/7 per island),
   new spells, new raids, seasonal events. Each island = one full phase cycle.
6. Community: README with "How to play with friends", Discord/itch.io comments,
   dev logs published from Drive.

**✅ GATE CHECK:** Builds run on all 3 desktop platforms; itch.io page is live;
CI exports automatically; roadmap documented.

---

## 🐛 BUG-FIXING PROTOCOL (DETAILED)

1. **Reproduce:** exact steps, expected vs actual behavior. Screenshot/video if visual.
2. **Issue:** GitHub Issue, label `bug`, template: Steps / Expected / Actual / Environment.
3. **Diagnose:** read the Godot Output error FIRST (it usually names the file + line).
   Add temporary `print()` debug output. Check the scene tree and signal connections.
   Search the internet for the exact error message — Godot errors are well documented.
4. **Fix:** smallest change that solves the root cause. Branch `fix/<name>`.
5. **Test:** reproduce the original steps — bug must be gone. Run related systems to
   check for regressions. Run the phase gate check again.
6. **PR:** "fix: <what was broken>" + root cause + test evidence. Merge, close issue.
7. **Document:** dev log entry — symptom, cause, fix, lesson learned. Update
   DECISION_LOG if the fix changed an architecture decision.

**Never:** delete code to "make the error go away", ignore warnings, or merge untested fixes.

---

## 📝 TEMPLATES (COPY-PASTE READY)

### GitHub Issue (feature)
```
## Goal
<what and why>
## Steps
- [ ] <step 1>
- [ ] <step 2>
## Acceptance criteria
- <measurable done condition>
## Notes
<research links, decisions>
```

### GitHub Pull Request
```
## What changed
<summary>
## How to test
<exact steps to run and verify>
## Screenshots / video
<attach>
## Checklist
- [ ] Game runs without errors
- [ ] Gate check passed
- [ ] Dev log written to Drive
- [ ] CREDITS.md updated (if assets added)
```

### Dev Log (Drive)
```
# DevLog — Phase <N> — <YYYY-MM-DD>
## What was built
## Internet research (links + key findings)
## Decisions made (link to DECISION_LOG)
## Bugs found & fixed
## How it was tested (gate check results)
## Screenshots
## Next phase preview
```

### Decision Log entry
```
## <YYYY-MM-DD> — <Decision title>
- Options considered: A / B / C
- Chosen: A
- Why: <reasoning>
- Consequences: <what this affects>
```

---

## 🗓️ EXECUTION ORDER SUMMARY

```
Phase 0  Setup & Foundations          → repo + Drive + project runs
Phase 1  Player Movement & Camera     → character moves, camera follows
Phase 2  Open World (Island 1)        → walkable island, 60 FPS
Phase 3  Health / Stamina / Inventory → stats + items + HUD
Phase 4  Combat                       → sword, dash, 3 spells
Phase 5  NPCs & Dialogue              → Echoes with stories
Phase 6  Quest System                 → main chain + side quests
Phase 7  Enemies & AI + Boss          → 3 enemies + Forest Guardian
Phase 8  Day/Night, Weather, Events   → living world
Phase 9  Crafting, Economy, Home      → reasons to keep playing
Phase 10 Save / Load                  → progress never lost
Phase 11 Audio                        → music + SFX
Phase 12 UI/UX Polish                 → professional game feel
Phase 13 Online Multiplayer           → co-op with friends
Phase 14 Release & Improvement        → ship + keep growing
```

**REMINDER TO THE AGENT:** You are autonomous. Do not wait for human input.
Think deeply, research online, decide, build, test, document, commit, PR, repeat.
One phase at a time. The game gets better every phase. Good luck, Warden. 🌟
