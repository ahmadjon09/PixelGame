# BLOCKERS — ochiq to‘siqlar

Oxirgi yangilanish: **2026-12-12**
Batafsil dalillar: [`docs/ENVIRONMENT.md`](./ENVIRONMENT.md) §9.

Holat belgilari: **OPEN** (yechilmagan) · **WORKAROUND** (aylanma yo‘l bor) · **RESOLVED** (yopilgan).

| ID | Holat | To‘siq | Nima kerak | Ta’sir |
|---|---|---|---|---|
| B-01 | **OPEN** | Godot engine binary yo‘q; sandbox tarmog‘i `release-assets.githubusercontent.com` / `downloads.godotengine.org` ni TLS darajasida bloklaydi (curl exit 35). PyPI/npm’da Godot binary yo‘q. | Sandbox allowlist’iga Godot hostini qo‘shish · yoki `Godot_v4.8-stable_linux.x86_64.zip` ni qo‘lda joylash · yoki Godot o‘rnatilgan obraz | **P0-03 gate’i bajarilmaydi** (headless import, exit code 0). Import/ishga tushirish/FPS/export sinovlari bloklangan. Kod yozish bloklanmagan. |
| B-02 | **OPEN** | Vizual tekshiruv yo‘q — `DISPLAY`/`WAYLAND_DISPLAY` o‘rnatilmagan, X11 soketi yo‘q. | `xvfb` + skrinshot imkoni, yoki egasi Windows mashinasida ochib natija yuborishi | Barcha UI/sahna ko‘rinishi `VISUAL_REVIEW_BLOCKED`. Hech qachon "ko‘rildi" deb yozilmaydi. |
| B-03 | **OPEN** | Audio qurilma yo‘q — musiqa/SFX ni tinglab baholash imkonsiz. | Audio chiqish yoki egasi tomonidan tinglab tasdiqlash | Audio tanlovi `AUDIO_REVIEW_BLOCKED`; faqat metadata va litsenziya tekshiriladi, "tinglandi" deb yozilmaydi. |
| B-04 | **RESOLVED** (2026-12-12) | Drive’ga yozish sinalmagan edi. | — | **Tasdiq:** `upload_file` bilan `DevLog_P0-01_2026-12-12.md` → file ID `1Be2d-6BbrAtFC9FIvKwzIVg_9EjwotKo` (`01_DevLogs`), `PROGRESS.md` → `1c-J_t76uh-tiE3cpnt7WLSNZArmreRaC` (`00_MASTER_PLAN`). Ikkalasi ham `success: true`. Drive yozish ishlaydi. |
| B-05 | **OPEN — ega qarori kerak** | Repo `ahmadjon09/PixelGame` **private**; `MASTER_PLAN.md` Phase 0 esa "**public** repo" deydi. Public qilish — qaytarib bo‘lmaydigan ommaviy harakat. | Egasining aniq qarori: private qoldirish yoki public qilish (va qachon) | GitHub issue/PR oqimi private repoda ham to‘liq ishlaydi; faqat tashqi ko‘rinish/tarqatish bloklangan. |
| B-06 | **OPEN** | Branch protection holati noma’lum: API `403 Resource not accessible by integration`. | `admin:repo` scope’li token yoki egasining tasdiqlashi | Protection bor bo‘lsa, CI talabini qanoatlantirmasdan merge qilinmaydi. Protection **yo‘q** deb taxmin qilinmaydi. |
| B-07 | **WORKAROUND** | Godot yo‘qligi sababli GDScript faqat statik tekshiriladi. | `gdtoolkit 4.5.0` (`/home/user/.godot-tools/`, repo tashqarisida) | Sintaksis/uslub ushlanadi; engine xatti-harakati **tekshirilmaydi**. Parser 4.5.x, target 4.8 — yangi sintaksisda yolg‘on xato bo‘lishi mumkin. B-01 yopilgach engine testi ustuvor. |
| B-08 | **OPEN** | Asset/audio pack yuklab olish tarmoq allowlist’i sababli ishlamasligi mumkin (B-01 bilan bir xil sabab). | P0-05 dan oldin har bir host alohida sinaladi | P0-05 va Phase 11 (`assets/CREDITS.md` dalillari) kechiktirilishi mumkin. Litsenziyasi tekshirilmagan asset **hech qachon** ishlatilmaydi. |
| B-10 | **RESOLVED** (2026-12-12, o‘z-o‘zidan) | **GitHub Actions billing bloki.** 2026-12-12 16:14–16:26 UTC orasida 41 ta run qulagan; har bir job 2 soniyada `failure` bo‘lgan (0 qadam). Annotation (aniq matn): *"The job was not started because recent account payments have failed or your spending limit needs to be increased"*. 16:28:45 UTC dan boshlab runlar o‘tadi — blok **egasi tomonidan** tuzatilgan, kod o‘zgarmagan. | — (allaqachon hal bo‘ldi) | **Tasdiq:** 146 run, `conclusion` bo‘yicha: **41 failure, 105 success**, vaqt bo‘yicha uzluksiz — oxirgi failure `16:26:30Z`, birinchi success `16:28:45Z`, undan keyin **105/105 success** (18:22 gacha, 2 soat). Yaqin dalil: run `49009498958` (`main`, CI #54 merge) — `Logic & data` **10 qadam**, `GDScript static analysis` **8 qadam**, `Documentation sanity` **6 qadam**, hammasi `success`; qulagan runlarda qadamlar soni **0** edi. **CI endi merge gate sifatida ishlatiladi** va PR’da lokal dalil bilan birga CI holati ham yoziladi. |
| B-09 | **OPEN** | GitHub **Issue** yaratib bo‘lmaydi: `gh issue create` va REST `POST /repos/.../issues` ikkalasi ham `403 Resource not accessible by integration`. Token `x-oauth-scopes:` bo‘sh — bu GitHub App tokeni bo‘lib, `issues: write` ruxsati berilmagan. | Arena’da GitHub ulanishini `issues: write` (yoki `repo`) ruxsati bilan qayta ulash; yoki egasi issue’ni o‘zi ochishi | Hujjat talab qilgan "har vazifa uchun GitHub Issue" bajarilmaydi. **Vaqtinchalik yechim:** issue matni `docs/issues/` da yuritiladi va PR tavsifiga havola qilinadi. PR yaratish ham shu token bilan sinalishi kerak. |

## Qoidalar

- Har bir blocker uchun **haqiqiy xato matni va buyruq** `docs/ENVIRONMENT.md` yoki tegishli dev logda saqlanadi.
- Blocker yopilganda: dalil (buyruq + chiqish) yoziladi, keyin holat `RESOLVED` ga o‘zgartiriladi. "Bo‘lishi kerak" asosida yopilmaydi.
- Blocker ishni to‘liq to‘xtatmaydi: engine talab qilmaydigan ishlar davom etadi.
