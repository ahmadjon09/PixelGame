# docs/ — hujjatlar indeksi

Bu papka — loyihaning **versiyalangan haqiqat manbai**. Google Drive — o‘qish va hisobot ko‘zgusi.

| Fayl | Mazmuni |
|---|---|
| [`ENVIRONMENT.md`](./ENVIRONMENT.md) | P0-01: muhit, versiyalar, ruxsatlar, tarmoq cheklovlari. Har band VERIFIED yoki BLOCKED. |
| [`DECISION_LOG.md`](./DECISION_LOG.md) | Har bir texnik/dizayn qarori: variantlar, tanlov, sabab, oqibat. |
| [`BLOCKERS.md`](./BLOCKERS.md) | Ochiq to‘siqlar, nima kerakligi va ta’siri. |
| [`devlogs/`](./devlogs/) | Har vazifa uchun dev log (maqsad → ish → test → natija → keyingi qadam). |
| [`planning/`](./planning/) | Egasining 3 ta loyiha hujjati nusxasi (SHA-256 tasdiqlangan). |

## Hujjat ustuvorligi (o‘zgartirilmaydi)

1. `planning/KATTA_STORY_SOUND_VA_UI.md` — hikoya, ovoz, UI.
2. `planning/AGENT_QOSHIMCHA_VA_STORY.md` — texnik va ish jarayoni (xavfsizlik, ruxsat, faza bog‘liqliklari).
3. `planning/MASTER_PLAN.md` — umumiy reja.

## Ish tartibi (har vazifa uchun majburiy)

1. Maqsad, kiruvchi ma’lumot, **aniq qabul mezonlari**.
2. Rasmiy Godot hujjatlari + boshqa manbalar; **havola va sana** yoziladi.
3. Variantlar taqqoslanadi → qaror → `DECISION_LOG.md`.
4. Kichik, tushunarli o‘zgarishlar.
5. Testlar ishga tushiriladi; **haqiqiy** natija yoziladi.
6. Bug: repro → root cause → fix → regressiya testi. Ogohlantirishni yashirish taqiqlanadi.
7. Buyruqlar va natijalar hujjatlashtiriladi.
8. Faqat gate o‘tgandan keyin keyingi vazifa.

## Halollik qoidalari

- Ko‘rilmagan ekran — `VISUAL_REVIEW_BLOCKED`. Eshitilmagan audio — `AUDIO_REVIEW_BLOCKED`.
- Headless/statik test **vizual yoki game-feel tekshiruvining o‘rnini bosmaydi**.
- Bajarilmagan ish "bajarildi" deb yozilmaydi; bloklangan ish bloklangan deb qoladi.
