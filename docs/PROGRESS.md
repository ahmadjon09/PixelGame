# PROGRESS — AETHERFALL

Oxirgi yangilanish: **2026-12-12** · Engine pin: **Godot 4.8-stable** · Testlar: **319 passed** · Headless: **10/10**

Belgilar: ✅ bajarildi va gate o‘tdi · 🔄 davom etmoqda · ⏸ bloklangan · ⬜ boshlanmagan

---

## Phase 0 — Setup & Foundations

Kichik vazifalar (AGENT_QOSHIMCHA_VA_STORY.md §6 mikro-backlog).

| ID | Vazifa | Holat | Gate | Dalil |
|---|---|---|---|---|
| **P0-01** | Muhit tekshiruvi (Godot, Git, repo, Drive ruxsatlari) | ✅ | Har band versiya yoki BLOCKED | `docs/ENVIRONMENT.md`, `docs/devlogs/DevLog_P0-01_2026-12-12.md`, commit `0d00504`/`603ae31`, **PR #1** |
| **P0-02** | Repo sozlash (mavjud ishni saqlash, ignore, README, LICENSE, CONTRIBUTING) | ✅ | `git status` toza + ignore qoidalari | `docs/verification/PR-02.md`, **PR #2**, merge `1d9235e` |
| **P0-03** | Pinned Godot loyiha: minimal main scene | 🔄 **qisman** | editor headless import, exit code 0 | Sahna + `project.godot` + `main.gd` tayyor (**PR #6**), `gdlint` toza; **import o‘tkazilmadi — B-01** |
| **P0-04** | Input va collision layers (faqat konfiguratsiya) | ✅ | project settings bilan test | 14 action, 7 layer, `project.godot` generated; 18 test — `docs/verification/P0-04.md`, **PR #6** |
| **P0-05** | Asset: bitta mos top-down CC0 pack + provenance | ⏸ **BLOCKED (B-08)** | litsenziya dalili + import | kenney.nl, opengameart.org, itch.io — **uchalasi ham 000** (tarmoq) |

**Qo‘shilgan (fallback yo‘li):** deterministik simulyatsiya yadrosi, kontent qatlami, quest runtime,
headless runner, input/layer config, CI workflow — 72 test, 4 scenariy.

**Phase 0 gate (to‘liq):** repo README/LICENSE/.gitignore bilan ✅ · Drive struktura ✅ · loyiha ochiladi va ishlaydi ⏸ B-01 ·
Input Map actions ⬜ · CREDITS.md ≥ 1-2 pack ⏸ B-08.

## Fallback logic layer (merged — engine-independent, tested)

| P1-01 | Player movement + animation state (logic) | ✅ logic | math, facing, clips tested | PR #8, `docs/verification/P1-01.md` |
| P3-01 | Health / stamina / i-frames / death (logic) | ✅ logic | exploit guards tested | PR #9, `docs/verification/P3-01.md` |
| P3-02 | Inventory: stacking, atomic adds, validated saves | ✅ logic | 12 tests | PR #10, `docs/verification/P3-02.md` |
| P4-01 | Combat: melee timeline, arc, telegraphs | ✅ logic | 6 headless scenarios | PR #11, `docs/verification/P4-01.md` |
| P5-01 | Dialogue engine + Saro & Mira trees | ✅ logic | BUG-006 fixed | PR #12, `docs/verification/P5-01.md` |
| P7-01 | Enemy AI state machine, fairness rule | ✅ logic | parametric fairness test | PR #13, `docs/verification/P7-01.md` |
| P7-02 | Line of sight, separation, unit fix | ✅ logic | BUG-007 fixed | PR #14, `docs/verification/P7-02.md` |
| P2-01 | Deterministik Verdant Wilds oroli: 100×100, 6 anchor, yo'llar | ✅ logic | generator o'z reachability assert'ini o'tadi | PR #19, `docs/verification/P2-01.md` |
| P10-01 | Bitta versiyalangan save: checksum, migratsiya, backup | ✅ logic | 9 kafolat, har biriga test | PR #20, `docs/verification/P10-01.md` |
| P7-03 | Forest Guardian boss: fazalar, pattern, defeat flag | ✅ logic | 11 test | PR #16, `docs/verification/P7-03.md` |
| P7-04 | Dushman patrul marshrutlari | ✅ logic | 12 test; PATROL endi haqiqatan harakatlanadi | PR #21, `docs/verification/P7-04.md` |
| P7-05 | Dushman hujjati o'yinchiga zarar yetkazadi | ✅ logic | 13 test + headless `encounter` | PR #22, `docs/verification/P7-05.md` |
| P7-06 | O'lim → loot → sumka zanjiri | ✅ logic | 10 test + headless `loot` | PR #23, `docs/verification/P7-06.md` |
| P7-07 | Boss patternlari o'yinchiga zarar yetkazadi | ✅ logic | 10 test + headless `boss_damage` | PR #25, `docs/verification/P7-07.md` |
| P7-08 | Boss o'limi loot beradi va o'zini e'lon qiladi | ✅ logic | 8 test | PR #26, `docs/verification/P7-08.md` |
| P7-09 | G'alaba aynan bir marta xabar qilinadi | ✅ logic | 5 test | PR #27, `docs/verification/P7-09.md` |
| P4-02 | Simulyatsiyada haqiqiy jang (dushman o'lmasligi tuzatildi) | ✅ logic | 13 test + headless `sim_combat` | PR #28, `docs/verification/P4-02.md` |
| P4-03 | Dushman o'yinchi masofasidan uzoqdan urmaydi | ✅ logic | 6 test; 1.0/1.0/1.5 tile | PR #29, `docs/verification/P4-03.md` |
| P8-01 | Kun/tun, ob-havo, dunyo hodisalari | ✅ logic | 16 test | PR #17, `docs/verification/P8-01.md` |
| P9-01 | Crafting, sandiq, ferma uchastkalari | ✅ logic | 13 test, 4 retsept | PR #18, `docs/verification/P9-01.md` |

**Har bir qator:** `python -m pytest` → **319 passed**; `python tools/run_headless.py` → **10 passed, 0 failed**.
Render/audio/engine tekshiruvi **yo'q** (B-01, B-02, B-03): bu qatorlarning barchasi **mantiq** dalili, ko'rinish dalili emas.

## Keyingi fazalar

| Faza | Nomi | Holat |
|---|---|---|
| Phase 1 | Player movement & camera (P1-01…P1-04) | ⬜ |
| Phase 2 | Open world / Island 1 (Verdant Wilds) | 🔄 logic ✅, art/60 FPS ⏸ B-01/B-02 |
| Phase 3 | Health / Stamina / Inventory | 🔄 logic ✅, UI ⏸ B-02 |
| Phase 4 | Combat | 🔄 logic ✅, feel/fairness playtest ⬜ |
| Phase 5 | NPCs & Dialogue | 🔄 logic ✅, portraits/UI ⏸ B-02/B-08 |
| Phase 6 | Quest system | 🔄 logic ✅ (Act I), UI ⏸ B-02 |
| Phase 7 | Enemies & AI + Forest Guardian | 🔄 logic ✅, animatsiya ⏸ B-02 |
| Phase 8 | Day/night, weather, world events | 🔄 logic ✅, vizual ⏸ B-02 |
| Phase 9 | Crafting, economy, Sanctuary | 🔄 logic ✅, UI ⏸ B-02 |
| Phase 10 | Save / Load | 🔄 logic ✅, real disk I/O ⏸ B-01 |
| Phase 11 | Audio | ⬜ |
| Phase 12 | UI/UX polish | ⬜ |
| Phase 13 | Online co-op (2–4) | ⬜ |
| Phase 14 | Release | ⬜ |

---

## Ochiq blockerlar

B-01 Godot binary · B-02 vizual · B-03 audio · B-05 repo ko‘rinishi (ega qarori) · B-06 branch protection · B-08 asset yuklash ·
B-09 GitHub Issues · B-10 Actions billing (ega qarori).
Batafsil: [`docs/BLOCKERS.md`](./BLOCKERS.md).

## Qayd

Bu jadval faqat **dalili bor** ishlarni ✅ deb belgilaydi. Bloklangan vazifa ⏸ bo‘lib qoladi va sabab yoziladi.

## Nima uchun hamma faza "🔄"

Hech bir faza to'liq ✅ emas, chunki **hech bir faza hali ekranda ko'rilmagan va eshitilmagan**. Mantiq qatlami test bilan
dalillangan, lekin dizayn hujjatlari talab qiladigan 60 FPS, 16×16 piksel ko'rinishi, audio palitra va o'yin hissi —
bularning barchasi B-01 (Godot binary), B-02 (ko'rish) va B-03 (audio) bilan bloklangan.

Bu qatorlarni ✅ qilish uchun bitta narsa kerak: ishlaydigan Godot. Ungacha faqat "logic ✅, appearance ⏸" yozish halol.

## Keyingi ishlar (mantiq qatlamida, bloklanmagan)

1. `Sim` va `Encounter` ni bitta o'yin tsikliga birlashtirish (hozir ikki yo'l).
2. O'yinchining zarbasi uchun cooldown/stamina (hozir cheksiz spam).
3. Dushman o'limi: animatsiya, o'lik jasadning saqlanishi.
4. GDScript port: mantiq modullarini `scripts/` ga ko'chirish (gdlint toza).
5. UI wireframe spetsifikatsiyalari (matn, 16×16 grid, klaviatura-only).

## Sessiya natijasi (2026-12-12, PR #19–#29)

11 PR birlashtirildi. Testlar 160 → **319**. Headless stsenariylar 6 → **10**.
Eng muhim topilmalar, hammasi haqiqiy o'yin tsikli sinovidan:
- dushman bir marta urilgach **abadiy o'lmas** edi (`Vitals.tick()` chaqirilmagan);
- har bir dushman o'yinchi yeta olmaydigan masofadan urar edi — melee **yutib bo'lmaydigan** jang edi;
- boss o'yinchini **hech qachon** o'ldirmas edi (hodisa bor, zarar yo'q);
- boss o'limi hech narsa bermas edi (loot jadvali bor, chaqiruvchi yo'q);
- `loot.py` butun moduli **hech qayerdan** chaqirilmas edi;
- g'alaba ikki marta e'lon qilinar edi (ikki egasi bir xil hodisaga).
