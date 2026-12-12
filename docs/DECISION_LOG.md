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

---

## 2026-12-12 — Fallback: Python reference simulation while Godot cannot run

**Context:** Godot 4.8 cannot be installed (B-01), there is no display or audio device (B-02, B-03). Writing GDScript
only would mean days of unverifiable code. Owner approved independent choice of a language that actually works in this
environment.

**Variants considered**

| Variant | Verdict |
|---|---|
| A. GDScript only, untested until the environment changes | Rejected — zero evidence, violates the honesty rule |
| B. **Python 3.11 reference simulation + pytest, pygame-ce as optional headless viewer** | **Chosen** |
| C. Build Godot from source (codeload serves the tarball) | Rejected as a plan — no scons, no X11/ALSA/XInput headers, no apt, 2 vCPU. Kept as a long-shot only |
| D. JavaScript/Node | Rejected — same presentation gap, browser CDN blocked, no advantage over B |
| E. Rust/C++ | Rejected — slower iteration, heavier toolchain, no benefit for headless logic tests |

**Chosen:** B. Details and the port contract: `docs/FALLBACK_ENGINE.md`.

**Why B:** the environment already runs Python; PyPI is allowlisted; the standard library alone is enough; `pytest`
gives real pass/fail evidence per commit; C0–C7 already demanded an engine-independent simulation layer, so this
executes an existing requirement rather than inventing a new one.

**Consequences**
- Gameplay rules are written once, tested now in Python, and ported to GDScript when the engine runs.
- Trace hashes from the Python suite become the acceptance oracle for the GDScript port.
- The delivery engine is **unchanged**: Godot 4.8-stable.
- Any Python-only behaviour that would not survive a GDScript port is prohibited by the fallback rules.
- Visual/audio remain BLOCKED; logic tests never substitute for them.

---

## D-08 — CI is a merge gate again, and it now checks the status document

**Date:** 2026-12-12 · **Status:** accepted

**Context.** B-10 blocked GitHub Actions for 41 runs: every job failed in 2 seconds with a
billing annotation and zero steps executed. The project compensated by treating local
evidence as the only evidence and disclosing the red check in every PR. The owner has since
fixed the billing limit; 105 consecutive runs have passed, and `docs/BLOCKERS.md` records
B-10 as resolved with the timing table.

**Decision.** CI is a merge gate again. A PR is merged when both hold: the local suite is
green *and* CI is green. Neither substitutes for the other — CI runs on a clean checkout,
which is the only place a missing file or an unpinned dependency shows up.

**Consequence (the part that matters).** `PROGRESS.md` claimed a test count for 11 PRs
without anyone comparing it to reality; it was caught by hand, once. Closing B-10 makes
that comparison automatic: the `Logic & data` job fails when the header's
`Testlar: **N passed**` disagrees with `pytest --collect-only`. A status document that
cannot go stale is worth more than one that is diligently updated, because diligence is
exactly the thing that lapsed.

The gate was verified by breaking it on purpose: with `PROGRESS.md` edited to claim 123
tests against a real 698, the check fails; restored, it passes.

**Not decided.** Whether to enforce the gate through branch protection. That is B-06 and
still unknown — the API refuses to report protection state.
