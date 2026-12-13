# PROGRESS — AETHERFALL

Oxirgi yangilanish: **2026-12-13** · Engine pin: **Godot 4.8-stable** · Testlar: **979 passed** · Headless: **12/12**

Belgilar: ✅ bajarildi va gate o‘tdi · 🔄 davom etmoqda · ⏸ bloklangan · ⬜ boshlanmagan

---

## Phase 0 — Setup & Foundations

Kichik vazifalar (AGENT_QOSHIMCHA_VA_STORY.md §6 mikro-backlog).

| ID | Vazifa | Holat | Gate | Dalil |
|---|---|---|---|---|
| **P0-01** | Muhit tekshiruvi (Godot, Git, repo, Drive ruxsatlari) | ✅ | Har band versiya yoki BLOCKED | `docs/ENVIRONMENT.md`, `docs/devlogs/DevLog_P0-01_2026-12-12.md`, commit `0d00504`/`603ae31`, **PR #1** |
| **P0-02** | Repo sozlash (mavjud ishni saqlash, ignore, README, LICENSE, CONTRIBUTING) | ✅ | `git status` toza + ignore qoidalari | `docs/verification/PR-02.md`, **PR #2**, merge `1d9235e` |
| **P0-03** | Pinned Godot loyiha: minimal main scene | ✅ **gate o‘tdi** | editor headless import, exit code 0 | **Godot 4.8-stable bajarildi** (2026-12-12): `--import` → exit 0, `--quit` → `[main] ready`, 8/8 skript parse toza, 13 engine testi. `docs/verification/B-01.md` |
| **P0-04** | Input va collision layers (faqat konfiguratsiya) | ✅ | project settings bilan test | 14 action, 7 layer, `project.godot` generated; 18 test — `docs/verification/P0-04.md`, **PR #6** |
| **P0-05** | Asset: bitta mos top-down CC0 pack + provenance | ⏸ **BLOCKED (B-08)** | litsenziya dalili + import | kenney.nl, opengameart.org, itch.io — **uchalasi ham 000** (tarmoq) |

**Qo‘shilgan (fallback yo‘li):** deterministik simulyatsiya yadrosi, kontent qatlami, quest runtime,
headless runner, input/layer config, CI workflow.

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
| P4-04 | Dash: 8 tick × 300 px/s, 2.5 tile, i-frames | ✅ logic | 14 test + headless `dash` | PR #31, `docs/verification/P4-04.md` |
| P4-05 | Sprint: ushlab turiladigan rejim, 1.5× yurish | ✅ logic | 13 test + headless `sprint` | PR #32, `docs/verification/P4-05.md` |
| P4-06 | Jang, loot va boss — bitta tsikl | ✅ logic | 12 test; magnet 2 px → 1 tile | PR #33, `docs/verification/P4-06.md` |
| P7-10 | Boss o‘ljasi `Sim` ichida to‘lanadi | ✅ logic | 2 test; bir marta, `_loot_awarded` ortida | PR #34, `docs/verification/P7-10.md` |
| P6-02 | Boss o‘ldi → `v04_guardian` tugaydi | ✅ logic | 7 test; Act I darvozasi ochildi | PR #35, `docs/verification/P6-02.md` |
| P6-03 | Shard yig‘ish → `v02_shards` tugaydi | ✅ logic | 3 test | PR #36, `docs/verification/P6-03.md` |
| P6-04 | Dialog → `talk_to`; Act I boshdan oxirigacha | ✅ logic | 6 test; mutatsiya bilan tekshirilgan | PR #37, `docs/verification/P6-04.md` |
| P6-05 | Yurish quest hodisasini chiqaradi (triggerlar) | ✅ logic | 15 test; 3 xato topildi | PR #38, `docs/verification/P6-05.md` |
| P6-06 | Act I haqiqiy 100×100 orolda o‘ynaladi | ✅ logic | BFS yo‘l, orol bog‘langanligi testi | PR #39, `docs/verification/P6-06.md` |
| P6-07 | Orol jonzotlar bilan to‘ldiriladi | ✅ logic | 12 test; 15 jonzot, xavfsiz zonalar | PR #40, `docs/verification/P6-07.md` |
| P6-08 | NPC lar dunyoda mavjud; bo‘ri balansi | ✅ logic | 18 test; **yutib bo‘lmaydigan bo‘ri** tuzatildi | PR #41, `docs/verification/P6-08.md` |
| P4-07 | `Encounter` — `Sim` ustida yupqa adapter | ✅ logic | 374 → 267 satr, 0 dublikat qoida | PR #43, `docs/verification/P4-07.md` |
| P3-03 | Bitta salomatlik egasi, test bilan majburlangan | ✅ logic | 7 test; `Player.vitals` yo‘qligi qulflangan | PR #44, `docs/verification/P3-03.md` |
| P4-08 | Hujum vaqt va stamina talab qiladi | ✅ logic | 5 → 3 swing/s, cheklangan | PR #45, `docs/verification/P4-08.md` |
| P7-11 | O‘lgan dushman jasad qoldiradi | ✅ logic | 8 test; `corpse_<nom>` + joy + tick | PR #46, `docs/verification/P7-11.md` |
| P1-02 | GDScript porti boshlandi: `Vec2i` | ✅ logic (B-01) | gdlint toza; endi **raqamli** parity | PR #47, `docs/verification/P1-02.md` |
| P1-03 | `Vitals` porti + **faylni yurgizadigan** parity | ✅ logic (B-01) | 86 test; `assert` release’da o‘chishi topildi | `docs/verification/P1-03.md` |
| P1-04 | `MeleeAttack` porti: yoy geometriyasi | ✅ logic (B-01) | 33 test, 12 000 ta holat; **o‘lik qo‘riqchi** topildi | `docs/verification/P1-04.md` |
| P1-05 | Separation (itarish) porti; `sight` yarmi | ✅ logic (B-01) | 41 test; `//` va `/` farqi + chegara | `docs/verification/P1-05.md` |
| P1-06 | `World` porti: tile geometriyasi | ✅ logic (B-01) | 23 test, 10 000 tile; **umumiy `solids` xatosi** | `docs/verification/P1-06.md` |
| P1-07 | `has_line_of_sight`; `sight` to‘liq | ✅ logic (B-01) | 63 test; chegarasiz yurish **osilib qoladi** | `docs/verification/P1-07.md` |
| P1-08 | `enemy` (6 holat, telegraph, patrul) | ✅ logic (B-01) | 31 test; 12 mutant | `docs/verification/P1-08.md` |
| P1-09 | `sim` yadrosi: harakat, kolliziya, dash/sprint, jang, o'lim/jasad | ✅ **gate o'tdi** | **29 parity + 9 engine testi**; 10/12 mutant (2 ekvivalent); **engine hash = Python hash**; 3 yashirin xato topildi | `docs/verification/P1-09.md` |
| P1-10 | `PortableRng`, content, inventory, loot | ✅ **gate o'tdi** | **27 rng + 33 parity + 8 yangi engine testi**; **17/17 mutant**; seed 5 = `[87,49,31,16,94,94,30,52]` Python **va** Godot'da; **spec'dagi haqiqiy xato topildi** (48 item yo'qolardi) | `docs/verification/P1-10.md` |
| P1-11 | Quest zanjiri: content, log, director — **hikoya uzilishi yopildi** | ✅ **gate o'tdi** | **43 parity + 7 engine testi**; **17/18 mutant** (1 ekvivalent, hujjatlashtirilgan); **haqiqiy Act I** (`v01_beacon`→`v05_binding`) engine'da va Python'da bir xil; boss o'limi hikoyani ilgarilatadi | `docs/verification/P1-11.md` |
| P1-12 | NPC, dialog, trigger — **hikoya uzilishi boshidan oxirigacha yopildi** | ✅ **gate o'tdi** | **34 parity + 14 yangi engine testi**; **7/7 mutant**; **haqiqiy pipeline**: yurish→gaplashish→yurish `v01_beacon`ni o'zi tugatadi; **5 xato topildi** (200 km interact radiusi, quest tugamasligi, `talked_to` har tick, `visible_choices` xatosi, shim `clear`) | `docs/verification/P1-12.md` |
| P1-13 | Forest Guardian: boss, fazalar, arena — **Act I endi arenada to'xtamaydi** | ✅ **gate o'tdi** | **23 parity + 7 yangi engine testi**; **5/5 mutant**; **260-tick jang** Python bilan tick-ba-tick bir xil; boss o'limi `v04_guardian`ni o'zi tugatadi va `v05_binding`ni ochadi; **3 xato topildi** (`Vitals` assert konstruktorda abort qilardi, jang-boshlanish eventlari yo'qolardi, test o'z da'vosining teskarisini tekshirardi) | `docs/verification/P1-13.md` |

| P1-14 | **O'yin**: yurish, gaplashish, jang, build — **endi ko'rish va o'ynash mumkin** | ✅ **gate o'tdi** | **968 test**; sahna haqiqiy kiritish orqali `v01_beacon`ni tugatadi; boss jangi `quest_completed_v04_guardian`; **65 MB Linux paketi** — chiqarilgan binary `.pck`dan dunyoni o'qiydi; Windows `.exe` **yo'q** (export template yuklab olinmadi: `release-assets` bloklangan) | `docs/verification/P1-14.md` |
**Har bir qator:** `python -m pytest` → **955 passed**; `python tools/run_headless.py` → **12 passed, 0 failed**; `gdlint scripts/` → toza.
| P1-15 | **Beta**: orol jonli, shard'lar yig'iladi, paket — **o'ynaladi** | ✅ **gate o'tdi** | **975 test**; **15 dushman** Python reference bilan bir xil (`SPAWN|15`), **4 pickup**; uch shard → `quest_completed_v02_shards`; HUD inventar ko'rsatadi; **2 haqiqiy bug topildi**: `randrange` cheksiz sikl (1.6M chegara) va `population.py` noto'g'ri API; 64 MB paket chiqarilgan holda ishlaydi | `docs/BETA_STATUS.md` |
| P1-16 | **Act I oxirigacha o'ynaladi** — besh xato tuzatildi | ✅ **gate o'tdi** | **978 test**; `v01 → v05` simulyatsiya orqali o'ynaldi, `act1_complete=true`; boss jangi **yutib bo'ladi**: `ticks=297 defeated=true boss_hp=0 player_hp=2 hits=15` (Python: 298 tick, aynan bir xil); topilgan **5 xato**: boss yaratilmagan, swing boss'ga yetmasdi, boss bir zarbadan keyin immun, 200 HP arifmetikada yutib bo'lmaydigan, `v03` uch fragmentdan bittasi qo'yilgan | `docs/verification/P1-16.md` |
| P1-17 | **Windows `.exe`** — runner'da quriladi va Windows'da **ishga tushiriladi** | ✅ **gate o'tdi** | Run `49144438379`: `Export -> success`, **`Run the .exe on Windows -> success`**, `Publish -> success`; **104 565 976 bayt**, `MZ`+`PE\0\0`, `machine=0x8664`, `.pck` **ichida** (`GDPC` @ `0x29c3018`) — bitta fayl. Ikki to'siq aniqlandi: template host bloklangan **va** Linux binary'ni Windows template qilib bo'lmaydi (`Mismatching custom export template executable architecture: found "invalid"`). Qaytarish kanali: artifact ham, release asset ham bloklangan — `git push` ishlaydi, shuning uchun `build/windows-exe` branch'i | `docs/verification/P1-17.md`, `docs/BLOCKERS.md` B-15 |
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

**Faqat ikkitasi haqiqiy ishni to‘xtatadi:**

- **B-01** Godot binary yo‘q — engine hech qachon ishga tushirilmagan (`curl` → exit 35, TLS blok). Bu P0-03 gate’ini va barcha engine/import/FPS o‘lchovlarini to‘xtatadi.
- **B-02 / B-03** vizual va audio tekshiruv yo‘q — `DISPLAY` bo‘sh, `/dev/snd` yo‘q.

**Qolganlari endi ishni to‘xtatmaydi:**

- **B-05 RESOLVED** — repo `public`. B-04 RESOLVED. B-07 WORKAROUND (gdlint). **B-10 RESOLVED** — CI ishlaydi.
- **B-06 KNOWN** — `main` himoyalanmagan (`protected: false`); yoqish `403`. Hech narsa merge’ni majburan to‘xtatmaydi, shuning uchun PR-va-CI odati **odat**, qoida emas.
- **B-08** asset hostlari engine bilan bir xil blokda — P0-05 dan oldin sinaladi.
- **B-09 PARTIAL** — issue **ochish** ishlaydi, **yopish** `403`. Issue’larni ega qo‘lda yopadi.

Batafsil: [`docs/BLOCKERS.md`](./BLOCKERS.md).

## Qayd

Bu jadval faqat **dalili bor** ishlarni ✅ deb belgilaydi. Bloklangan vazifa ⏸ bo‘lib qoladi va sabab yoziladi.

## Nima uchun hamma faza "🔄"

Hech bir faza to'liq ✅ emas, chunki **hech bir faza hali ekranda ko'rilmagan va eshitilmagan**. Mantiq qatlami test bilan
dalillangan, lekin dizayn hujjatlari talab qiladigan 60 FPS, 16×16 piksel ko'rinishi, audio palitra va o'yin hissi —
bularning barchasi B-01 (Godot binary), B-02 (ko'rish) va B-03 (audio) bilan bloklangan.

Bu qatorlarni ✅ qilish uchun bitta narsa kerak: ishlaydigan Godot. Ungacha faqat "logic ✅, appearance ⏸" yozish halol.

## Keyingi ishlar (mantiq qatlamida, bloklanmagan)

1. **`Encounter` ni o'chirish** — endi u `Sim` ustida yupqa adapter (PR #43), lekin 45 test hali
   u orqali ishlaydi. O'chirish = o'sha testlarni `Sim` ga to'g'ridan-to'g'ri qayta yozish.
2. **GDScript porti davom etishi** — `Vec2i`, `Vitals`, `MeleeAttack`, `sight` (ikkala
   yarmi), `World` tayyor. **`enemy` endi bloklanmagan**; undan keyin `sim` (P1-07).
8. **`gd_subset.py` cheklangan** — `for`, `match`, `Array` metodlari qo‘llanmaydi va
   **xato ko‘taradi**. Keyingi port shu tarjimonni kengaytirishni talab qiladi.
3. NPC uchun dialog oynasi (mantiq bor, ko'rinish yo'q — B-02).
4. Dushman o'lishi: animatsiya (jasad ma'lumoti bor, kadrlar yo'q).
5. Jasadlar muddati — hozir hech qachon yo'qolmaydi.
6. UI wireframe spetsifikatsiyalari (matn, 16×16 grid, klaviatura-only).
7. **PROGRESS.md avtomatik tekshirilmaydi** — u 11 PR davomida eskirgan edi; testlar sonini
   haqiqiy yurgizish bilan solishtiradigan CI qadami kerak (CI endi ishlaydi, B-10 yopilgan).

## Sessiya natijasi (2026-12-12, PR #30–#41)

12 PR birlashtirildi. Testlar 319 → **424**. Headless stsenariylar 10 → **12**.
Bu sessiyaning eng muhim topilmalari — hammasi "o'yinni o'ynashga urinish" natijasi:
- **Act I ni o'ynab bo'lmasdi.** Boss `boss_defeated` chiqarardi, quest `defeat` kutardi, `QuestLog`
  flag qo'yardi — bog'lovchi hech kim yo'q edi. Shu bilan birga dialog `talk_to` ni, pickup esa
  `collected` ni hech qachon uzatmasdi.
- **Act I oxiri o'lik kod edi.** Mira dialogida `mira_deal` cho'qqisida `next_line` yo'q edi, shuning
  uchun `final_choice` — butun Akt I yakuni — hech qachon ko'rsatilmasdi. Ikki PR davomida sezilmadi,
  chunki testlar quest tizimini to'g'ridan-to'g'ri oziqlantirardi.
- **Bo'ri o'yinchidan deyarli ikki barobar tez edi** (3 px/tick vs 1.67). Uzoq yo'lda bo'ri —
  muqarrar o'lim, va beacon→arena yo'lida bittasi bor edi. Izohda "noticeably faster" deb yozilgan,
  ya'ni ataylab qilingan. Ataylab va yutib bo'lmaydigan.
- **Bir martalik triggerlar `v05_binding` ni imkonsiz qildi**: quest o'yinchidan allaqachon borgan
  beaconga *qaytishni* talab qiladi.

Shu bilan birga uch marta **test o'zini noto'g'ri tutgan** va o'yinni ayblagan:
yuruvchi har tile markazida to'xtab qolgan (slime yetib olgan), `advance()` qaytargan qiymatni
"ko'rsatilgan chiziq" deb hisoblagan, va bir marta hech mavjud bo'lmagan gating xatosini xabar qilgan.

## Sessiya natijasi (2026-12-12, PR #19–#29)

11 PR birlashtirildi. Testlar 160 → **319**. Headless stsenariylar 6 → **10**.
Eng muhim topilmalar, hammasi haqiqiy o'yin tsikli sinovidan:
- dushman bir marta urilgach **abadiy o'lmas** edi (`Vitals.tick()` chaqirilmagan);
- har bir dushman o'yinchi yeta olmaydigan masofadan urar edi — melee **yutib bo'lmaydigan** jang edi;
- boss o'yinchini **hech qachon** o'ldirmas edi (hodisa bor, zarar yo'q);
- boss o'limi hech narsa bermas edi (loot jadvali bor, chaqiruvchi yo'q);
- `loot.py` butun moduli **hech qayerdan** chaqirilmas edi;
- g'alaba ikki marta e'lon qilinar edi (ikki egasi bir xil hodisaga).
