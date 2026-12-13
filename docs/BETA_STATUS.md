# AETHERFALL — beta holati

**Sana:** 2026-12-13 · **Engine:** Godot 4.8-stable · **Testlar:** 979 passed
**Build'lar:** Linux `AETHERFALL-linux.zip` (64 MB, 2 fayl) · Windows `AETHERFALL-windows.zip` (36 MB, **1 fayl**)

Bu hujjat o'yinning **hozirgi holatini** bir joyda aytadi: nima ishlaydi, nima yo'q, nima
buzilgan. Har da'vo haqiqiy yurgizishdan olingan — taxmin emas.

---

## Yuklab olish

| Platforma | Fayl | Hajm | Fayl soni |
|---|---|---|---|
| **Windows** | `AETHERFALL-beta-windows.zip` | 37 415 656 B | **1** — `AETHERFALL.exe` |
| **Linux** | `AETHERFALL-beta-linux.zip` | 67 287 903 B | **2** — binary + `.pck`, birga turishi shart |

Ikkalasi ham Dropbox (`/AETHERFALL-beta-*.zip`) va Google Drive'da, ommaviy.

Windows `.exe` sha256: `36920bf0fb9471eaa41e11cfc71db47c680dd071359fe44cb4520d8766af7a16`
(`main` `2c2835c` dan qurilgan, `windows-latest` da ishga tushirilgan).

---

## Qisqa javob

O'yin **boshidan oxirigacha o'ynaladi**. Yurasiz, dushmanlar bilan jang qilasiz, ikki NPC
bilan gaplashasiz, beshta questni tugatasiz, **bossni o'ldirasiz** va Act I yakunlanadi.
Beta **Linux va Windows**'da ishlaydi. Windows build — bitta `.exe`, yonida hech narsa kerak
emas (ma'lumot ichida).

**Act I to'liq o'ynaladi: v01 → v02 → v03 → v04 → v05**, `act1_complete=true` bilan tugaydi.
Besh quest, boss jangi, Mira'ning yakuniy tanlovi — hammasi simulyatsiya orqali o'ynalgan.

Bu P1-16 da qo'lga kiritildi: beta'ning oldingi versiyasida act **tugamasdi**, va buning
sababi **beshta alohida xato** edi. P1-17 Windows build'ni qo'shdi — endi beta ikki
platformada.

---

## Nima ishlaydi

| Narsa | Holat | Qanday tekshirildi |
|---|---|---|
| Dunyo chiziladi (100×100, 16 px tile) | ✅ | sahna yuklanadi, tile'lar `data/worlds/verdant_wilds.json` dan |
| Yurish, sprint, dash | ✅ | `_physics_process` → `sim.step`, 60 Hz akkumulyator |
| Jismoniy to'siqlar (`#`, `T`, `~`) | ✅ | `World.is_solid_at` |
| Jang (J), dushman AI | ✅ | slime/wolf/treant, telegraph, aggro |
| **15 dushman orolda** | ✅ **yangi** | `SPAWN\|15` — Python reference bilan bir xil |
| **6 quest itemi yerda** | ✅ **yangi** | `PICKUPS\|6` — uch shard + uch map fragment |
| Saro va Mira bilan dialog | ✅ | `E` bosiladi, tanlov `1/2/3` |
| **Quest zanjiri v01 → v05, oxirigacha** | ✅ **yangi** | `act1_complete=true` — besh quest, boshidan oxirigacha |
| **Boss: Forest Guardian — o'ldirsa bo'ladi** | ✅ **yangi** | 120 HP, 15 zarba. `RESULT\|ticks=297 defeated=true boss_hp=0 player_hp=2 hits=15` |
| HUD: HP/stamina/quest/toast | ✅ | har kadr `set_state` |
| **HUD: inventar** | ✅ **yangi** | shard va map fragment ko'rsatiladi |
| To'liq bag → item yo'qolmaydi | ✅ **yangi** | `pickup_blocked_full_inventory`, item yerda qoladi |
| Export qilingan binary | ✅ | `.pck` ichidan dunyo/quest/dialog o'qiydi |

## Buzilgan yoki yo'q

### 1. ~~`v03_map` tugamaydi~~ — **TUZATILDI (P1-16)**

Uch sabab bor edi, uchalasi ham tuzatildi:

- Quest `collect map_fragment_mira` **amount 3** talab qiladi, sahnada **1** dona turardi.
  Endi 3 dona qo'yiladi (`ITEM_PLACEMENTS`).
- Mira dialogi `talked_to` ni keyingi tick'da yuboradi — bu ishlaydi, lekin bitta tick kutish
  kerak. Probe buni hisobga olmagan edi.
- `v04` va `v05` orasidagi o'tish `guardian_defeated` flag'iga bog'liq — boss o'lmagani
  uchun u hech qachon o'rnatilmagan.

**Tasdiqlangan:** `V03|completed=["v01_beacon", "v02_shards", "v03_map"]|active=["v04_guardian"]`

### 2. ~~`v05_binding` — Act I oxiri~~ — **TUZATILDI (P1-16)**

`v05` ikkita objective talab qiladi: beaconga qaytish + Mira bilan gaplashish. Mira dialogining
`final_choice` cho'qqisi `guardian_defeated` + `mira_map_found` flag'larini talab qiladi.
Boss o'lmagani uchun `final_choice` hech qachon ochilmagan.

**Tasdiqlangan:** `FINAL_FLAGS|act1_complete=true`, `V05|completed=[v01..v05]|active=[]`

#### Boss jangi — uchta alohida xato

1. **Boss yaratilmagan.** `game.gd` `sim.boss` ni **chizardi**, lekin hech qachon
   yaratmasdi. Arenada halqa bor edi, qo'riqchi yo'q.
2. **Swing boss'ga yetmasdi.** `targets` faqat `enemies` dan olinardi; boss alohida
   maydonda yashaydi.
3. **Boss bir zarbadan keyin abadiy immunitet olardi.** `take_damage` 20 tick i-frames
   beradi, lekin `Vitals.tick` **hech qachon** chaqirilmagan — i-frames kamaymaydi.
4. **Jang arifmetikada yutib bo'lmaydigan edi.** 200 HP boss = 25 zarba × 21 tick = 525
   tick; o'yinchi 464 tickda o'ladi. Boss 120 HP ga tushirildi: 15 zarba, 297 tick.

**Natija:** `RESULT|ticks=297 defeated=true boss_hp=0 player_hp=2 hits=15` — o'yinchi jangni
**yutadi**, lekin dodge qilmasa 2 HP bilan.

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

### 6. ~~Windows `.exe` yo'q~~ — **TUZATILDI (P1-17)**

Bu P1-14 da "mumkin emas" deb yozilgan edi. **Ikki alohida to'siq** bor edi:

1. Godot platforma eksportini faqat **shu platformaning o'z export template**'i bilan qiladi.
   1.3 GB arxiv `release-assets.githubusercontent.com` dan keladi — sandbox buni
   TLS darajasida ko'rmaydi.
2. Editor binary'sini "template" qilib berish ishlamaydi — eksporter faylni ochib
   architecture'ini o'qiydi va **rad etadi**:

   ```
   ERROR: Mismatching custom export template executable architecture:
          found "invalid", expected "x86_64".
   ```

**Yechim:** `.github/workflows/windows-build.yml` — `windows-latest` runner'ida tarmoq
ochiq. U template'larni yuklaydi, `.exe` eksport qiladi, **keyin `.exe` ni Windows'da
ishga tushiradi** va boot logida `SPAWN|`, `PICKUPS|`, `GUARDIAN|` borligini talab qiladi.

Run `49144438379`: `Export -> success`, **`Run the .exe on Windows -> success`**.

| | |
|---|---|
| hajm | 104 565 976 bayt (99.7 MB) |
| sarlavha | `MZ`, `PE\0\0`, `machine=0x8664` — x86_64 |
| ma'lumot | `.pck` **ichida** (`GDPC` @ `0x29c3018`) — bitta fayl |
| sha256 | `24c3fd3a394a43ae65f4fb73114ea30a6d7eefad0105c1d25ae4eebe2eeca12a` |

**Hali yo'q:** oyna **ko'rilmagan** (run `--headless`; runner'da displey yo'q), imzo yo'q
(SmartScreen ogohlantiradi), ikonka va versiya resursi yo'q. B-02 ochiq qoladi.

---

## Bu sessiyada topilgan ikkita haqiqiy bug

Ikkalasi ham **Python reference'da ham** bor edi — ya'ni o'sha paytdagi butun test to'plami o'tib ketgan, chunki hech kim
`populate()` ni to'liq dunyoda chaqirmagan.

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

**Windows:**

```
AETHERFALL-windows.zip ni oching → AETHERFALL.exe ni ikki marta bosing
```

Bitta fayl. Hech narsa o'rnatilmaydi, yonida hech narsa turmaydi — ma'lumot ichida.
SmartScreen ogohlantiradi (imzo yo'q) → "More info" → "Run anyway".

**Linux:**

```bash
unzip AETHERFALL-linux.zip
./AETHERFALL.x86_64          # AETHERFALL.pck yonida turishi shart
```

Linux paketi **ikki fayl** — buning sababi: sandbox'da haqiqiy export template yo'q, shuning
uchun `.pck` binary ichiga singdirilmaydi. Windows build'da template haqiqiy, shuning uchun
bitta fayl.

Boshqaruv, quest tartibi va ma'lum bo'shliqlar `README.txt` da (ikkala paketda ham).

## Keyingi qadamlar (muhimlik tartibida)

1. **Loot ulash** — `loot.py` tayyor, `sim.gd` da `award_loot` flag'i bor.
2. **Save/load UI** — `R` tugmasi restart qiladi, lekin saqlash yo'q.
3. **Oynani ko'rish** — Windows `.exe` ishga tushadi, lekin renderer hali **ko'z bilan
   ko'rilmagan** (B-02). Bu eng katta qolgan noaniqlik.
4. **Real art** — renderer dunyoning o'z tile map'ini o'qiydi, almashtirish oson.
