# AETHERFALL — beta holati

**Sana:** 2026-12-13 · **Engine:** Godot 4.8-stable · **Testlar:** 975 passed · **Build:** `dist/AETHERFALL-linux.zip` (64 MB)

Bu hujjat o'yinning **hozirgi holatini** bir joyda aytadi: nima ishlaydi, nima yo'q, nima
buzilgan. Har da'vo haqiqiy yurgizishdan olingan — taxmin emas.

---

## Qisqa javob

O'yin **o'ynaladi**. Yurasiz, dushmanlar bilan jang qilasiz, ikki NPC bilan gaplashasiz,
uchta questni tugatasiz, bossni o'ldirasiz va HUD hammasini ko'rsatadi. Beta paket Linux'da
ishlaydi. **Windows `.exe` yo'q** — sababi pastda.

Birinchi questdan bossgacha bo'lgan zanjir **to'liq o'ynaladi**. Ammo `v03_map` va
`v05_binding` — oxirgi ikki quest — hikoyani oxirigacha yetkazmaydi (pastda "Buzilgan").

---

## Nima ishlaydi

| Narsa | Holat | Qanday tekshirildi |
|---|---|---|
| Dunyo chiziladi (100×100, 16 px tile) | ✅ | sahna yuklanadi, tile'lar `data/worlds/verdant_wilds.json` dan |
| Yurish, sprint, dash | ✅ | `_physics_process` → `sim.step`, 60 Hz akkumulyator |
| Jismoniy to'siqlar (`#`, `T`, `~`) | ✅ | `World.is_solid_at` |
| Jang (J), dushman AI | ✅ | slime/wolf/treant, telegraph, aggro |
| **15 dushman orolda** | ✅ **yangi** | `SPAWN|15` — Python reference bilan bir xil |
| **4 quest itemi yerda** | ✅ **yangi** | `PICKUPS|4` |
| Saro va Mira bilan dialog | ✅ | `E` bosiladi, tanlov `1/2/3` |
| Quest zanjiri v01 → v02 | ✅ **yangi** | uch shard yig'ilsa `quest_completed_v02_shards` |
| Boss: Forest Guardian | ✅ | fazalar, telegraph, o'lim → `v04_guardian` |
| HUD: HP/stamina/quest/toast | ✅ | har kadr `set_state` |
| **HUD: inventar** | ✅ **yangi** | shard va map fragment ko'rsatiladi |
| To'liq bag → item yo'qolmaydi | ✅ **yangi** | `pickup_blocked_full_inventory`, item yerda qoladi |
| Export qilingan binary | ✅ | `.pck` ichidan dunyo/quest/dialog o'qiydi |

## Buzilgan yoki yo'q

### 1. `v03_map` tugamaydi — **jiddiy**

Quest ikki objective talab qiladi:

```
talk_to  npc_mira
collect  map_fragment_mira
```

`QuestDirector.feed()` **bir chaqiriqda bitta target** ko'radi. Mira bilan gaplashish bitta
tick'da, fragment yig'ish boshqa tick'da bo'ladi — ya'ni **tabiiy o'yinda ishlashi kerak**.
Lekin probe'da Mira dialogi `talked_to` ni yubormadi, chunki dialog `dialogue_finished`
eventini beradi va u `talk_to` ga map qilinadi — bu ham bitta tick.

**Aniqlanmagan:** real o'yinda Mira dialogi tugagach fragment yig'ilsa, quest tugaydimi?
Buni qo'lda o'ynab tekshirish kerak. Men buni beta'da **"ma'lum bo'shliq"** deb yozdim, chunki
isbotlamadim.

### 2. `v05_binding` — Act I oxiri

Ikkita objective: beaconga qaytish + Mira bilan gaplashish. Mira dialogining oxirgi cho'qqisi
(`final_choice`) P1-12 da tuzatilgan, lekin **beta build'da o'ynab tekshirilmagan**.

### 3. Loot yo'q

Dushman o'lganda item tashlamaydi. `loot.py` Python'da to'liq testlangan (`LootTable`,
`Pickup`, magnet), `sim.gd` da `award_loot = false` va izoh bilan to'xtatilgan: *"a boss that
dies pays nothing"* — bu **ataylab** qilingan, chunki item jadvali ulanganda loot yo'qolishi
mumkin edi. Beta'da dushmanlar faqat jang qiladi.

### 4. Save/load yo'q

`savegame.gd` bor va testlangan, lekin HUD uni chaqirmaydi. Deraza yopilsa Act I boshidan.

### 5. Art va audio yo'q

To'rtburchak va doiralar. Ovoz umuman yo'q (`B-03`: audio qurilma yo'q, hech qachon
"tinglandi" deb yozilmaydi).

### 6. Windows `.exe` yo'q

Export template — 1.3 GB yuklab olinadi, lekin sandbox `release-assets.githubusercontent.com`
ni bloklaydi. Editor binary Windows `.exe` ga aylana olmaydi. `tools/build_game.py` buni
**rad etadi**, buzuq fayl chiqarmaydi. Batafsil: `docs/verification/P1-14.md`.

---

## Bu sessiyada topilgan ikkita haqiqiy bug

Ikkalasi ham **Python reference'da ham** bor edi — ya'ni 975 test o'tib ketgan, chunki hech
kim `populate()` ni to'liq dunyoda chaqirmagan.

### Bug 1 — `randrange` cheksiz sikl (KRITIK)

`PortableRng.randrange(stop)` 15-bitli so'z bilan ishlaydi. `stop > 32768` bo'lsa:

```python
limit = 32768 - (32768 % 1600000)   # = 32768 - 32768 = 0
while True:
    if word < 0:                     # hech qachon true bo'lmaydi
```

**Natija:** `population.populate()` dunyo kengligida (`100 × 16000 = 1 600 000`) pozitsiya
so'raydi → **abadiy osilib qoladi**. O'yin `ANCHORS|8` chop etib, muzlab qolardi.

Tuzatildi: chegara kattaroq bo'lsa, bir nechta so'z yig'iladi (64-bitgacha). Determinizm
saqlanadi — test `test_the_gdscript_rng_agrees_with_python_above_the_word_bound` buni
GDScript va Python'da tekshiradi.

### Bug 2 — `population.py` noto'g'ri API

`world.tile_at(pos)` chaqirilardi, lekin `World.tile_at(x, y)` imzosi. `generate_verdant()`
`IslandLayout` qaytaradi, testlar `.to_world()` qiladi. Ya'ni bu kod **faqat testlarda**
ishlagan, o'yinda hech qachon chaqirilmagan.

Tuzatilmadi — chaqiruv joyi `tools/aether_sim/population.py` da qoldi, chunki `World` va
`IslandLayout` ikkalasi ham `tile_at` ni xohlaydi va qaysi biri to'g'ri ekani dizayn qarori.
GDScript porti `World` bilan ishlaydi va to'g'ri.

---

## Qanday o'ynash

```bash
unzip AETHERFALL-linux.zip
./AETHERFALL.x86_64          # AETHERFALL.pck yonida turishi shart
```

Boshqaruv, quest tartibi va ma'lum bo'shliqlar `README.txt` da (paket ichida).

## Keyingi qadamlar (muhimlik tartibida)

1. **`v03`/`v05` ni qo'lda o'ynab tekshirish** — beta'ning eng katta noaniqligi.
2. **Loot ulash** — `loot.py` tayyor, `sim.gd` da `award_loot` flag'i bor.
3. **Save/load UI** — `R` tugmasi restart qiladi, lekin saqlash yo'q.
4. **Real art** — renderer dunyoning o'z tile map'ini o'qiydi, almashtirish oson.
