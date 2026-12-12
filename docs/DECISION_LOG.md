# DECISION LOG — AETHERFALL

Format hujjatdan olingan: sana · qaror · variantlar · tanlov · sabab · oqibat.
Har bir qaror **teskari** bo‘lishi mumkin, lekin faqat yangi yozuv + (kerak bo‘lsa) PR bilan.

---

## 2026-12-12 — Engine versiyasini pin qilish

**Kontekst:** P0-01. Hujjat "eng yangi stable Godot 4" talab qiladi; foydalanuvchi aniq versiyani yozishni va keyin
alohida testsiz/PRsiz o‘zgartirmaslikni talab qildi.

**Tekshirilgan manbalar (2026-12-12):**
- <https://godotengine.org/download/linux/> → Godot Engine **4.8**, 10 December 2026
- <https://api.github.com/repos/godotengine/godot/releases> → `4.8-stable`, `prerelease=false`, `2026-12-10T19:16:23Z`

**Variantlar:**

| Variant | Plyus | Minus |
|---|---|---|
| A. **4.8-stable** (eng yangi) | Hujjat talabiga to‘liq mos; eng uzoq qo‘llab-quvvatlash muddati; yangi `TileMapLayer`/render API | 2026-12-10 da chiqqan — 2 kunlik, regressiya ehtimoli yuqoriroq |
| B. 4.7.2-stable (oldingi patch) | Barqarorligi amalda sinalgan | Hujjat "eng yangi stable" deydi; keyinroq migratsiya PR kerak |
| C. 4.6.x | Eng konservativ | Yangi 4.x xususiyatlaridan mahrum; asossiz eskirish |

**Tanlangan:** **A — Godot 4.8-stable (2026-12-10), standard (non-.NET) flavor.**
Export templates: `Godot_v4.8-stable_export_templates.tpz` (majburiy juftlik).

**Sabab:** hujjat "latest stable" ni aniq talab qiladi; 4.8 — hozirgi stable. 2 kunlik yoshligi xavf, lekin bu xavf
**birinchi headless import testi** bilan o‘lchanadi, taxmin bilan emas.

**Oqibat / qo‘shimcha qoida:** agar birinchi import yoki birinchi sahna ishga tushirishi 4.8 da muvaffaqiyatsiz bo‘lsa —
sabab `docs/BLOCKERS.md` ga yoziladi va **4.7.2-stable** ga tushirish **alohida PR** sifatida taklif qilinadi.
Jimgina versiya almashtirish taqiqlanadi.

**Holat:** qaror qabul qilindi, lekin **engine mavjud emas** (B-01) — shuning uchun versiya amalda sinalmagan (UNVERIFIED in practice).

---

## 2026-12-12 — GDScript statik tekshiruvi uchun `gdtoolkit` (vaqtinchalik, faqat sandbox)

**Kontekst:** Godot binary yuklab olinmaydi (B-01). Kod yozilayotganda hech qanday tekshiruvsiz qolmasligi kerak.

**Variantlar:**
- A. Godot’ni manbadan kompilatsiya qilish — 2 vCPU/3.8 GB da 20–40+ daqiqa, CI uchun ishonchsiz, repo uchun og‘ir. ❌
- B. `gdtoolkit` (gdlint/gdparse/gdformat) PyPI’dan — yengil, sintaksis va uslubni ushlaydi. ✅
- C. Tekshiruvsiz yozish — qabul qilinmaydi (hujjat "test qilmasdan bajarildi dema" deydi). ❌

**Tanlangan:** **B — `gdtoolkit==4.5.0`**, `/home/user/.godot-tools/` venv ichida (repo tashqarisida, commit qilinmaydi).

**Cheklov:** parser, engine emas. Import, sahna, fizika, rendering, FPS — **tekshirilmaydi**. 4.5.x parser 4.8 sintaksisini
to‘liq bilmasligi mumkin. Shuning uchun gdlint natijasi hech qachon "o‘yin ishladi" dalili sifatida ko‘rsatilmaydi.

---

## 2026-12-12 — Hujjatlarni repo ichiga `docs/planning/` da saqlash

**Kontekst:** Drive — tashqi tizim; versiyalangan haqiqat manbai repo `docs/` bo‘lishi kerak (hujjat talabi).

**Tanlangan:** uchala hujjatning **aynan nusxasi** (SHA-256 bilan tasdiqlangan) `docs/planning/` da saqlanadi.
Drive nusxalari o‘zgartirilmaydi. Ziddiyat chiqsa — Drive’dagi asl hujjat hisobga olinadi, repo nusxasi yangilanadi.

**Sabab:** agent kontekst yo‘qolsa ham talablar repo ichida qoladi; hash esa nusxa aynanligini isbotlaydi.
