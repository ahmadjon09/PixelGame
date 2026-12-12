# ENVIRONMENT — P0-01: muhit, versiyalar va ruxsatlar tekshiruvi

**Sana:** 2026-12-12 (UTC)
**Vazifa:** P0-01 (AGENT_QOSHIMCHA_VA_STORY.md §6 mikro-backlog)
**Holat:** YAKUNLANDI — har bir band uchun natija **VERIFIED** yoki **BLOCKED** deb belgilangan.
**Repo:** `ahmadjon09/PixelGame` (private) · **Branch:** `arena/6e02614d-pixelgame` · **Baza commit:** `df1019aa97cd3f408903b27fc697af7ffb2d7236`

> Bu hujjat faqat **o‘lchangan, tekshirilgan** narsalarni yozadi. Tekshirilmagan narsa "ishlayapti" deb yozilmagan.
> Gate talabi (P0-01): *"har biri versiya yoki BLOCKED"* — quyidagi jadval shu talabni bajaradi.

---

## 0. Qisqa xulosa

| Band | Natija | Holat |
|---|---|---|
| Uchta loyiha hujjati | O‘qildi (to‘liq), SHA-256 bilan repo ichida saqlandi | ✅ VERIFIED |
| Git | 2.39.5, remote ulangan, push ruxsati bor | ✅ VERIFIED |
| GitHub auth (`gh`) | `ahmadjon09`, token bilan ishlaydi, repo **admin** ruxsati | ✅ VERIFIED |
| GitHub repo mavjudligi | `ahmadjon09/PixelGame` **private**, branch `main` | ✅ VERIFIED |
| Google Drive | Connector enabled, papka strukturasi mavjud, **yozish tasdiqlandi** | ✅ VERIFIED |
| Godot engine binary | Sandbox tarmog‘i binary yuklashni bloklaydi | ❌ **BLOCKED** |
| Godot versiyasi tanlandi | **4.8-stable** (2026-12-10), rasmiy sayt + GitHub API bilan tasdiqlangan | ✅ VERIFIED |
| Godot’da loyiha ishga tushirish | Godot yo‘q → bajarilmadi | ❌ **BLOCKED** |
| GDScript statik tekshiruvi | `gdtoolkit 4.5.0` (gdlint/gdparse) sandbox ichida ishlaydi | ⚠️ QISMAN (engine o‘rnini bosmaydi) |
| Visual/audio tekshiruv | DISPLAY yo‘q, audio qurilma yo‘q | ❌ **BLOCKED** |

---

## 1. O‘qilgan hujjatlar (belgilangan tartibda)

Barchasi Google Drive’dan `download_file` orqali olindi (native Google Doc emas — binary `text/markdown` fayllar;
`export_file` bu turdagi fayllarda ishlamaydi, `not_exportable_binary` qaytaradi).

| # | Hujjat | Drive file ID | Hajm | SHA-256 | Repo nusxasi |
|---|---|---|---|---|---|
| 1 | `MASTER_PLAN.md` | `1GBXVGdU_90x9ICoZgtUKP3dk6FV9vwoh` | 32 341 B | `4c538de0ae592fb08f1bdd10396227c3c6b569081ab84b8567ac1c5c48067b80` | `docs/planning/MASTER_PLAN.md` |
| 2 | `AGENT_QOSHIMCHA_VA_STORY.md` | `17FluGuZJNt3CbYTNpRsozgIuz3Ap3eAW` | 15 951 B | `ed3f19be344b213799a4ff2aa8ef527951f0cb284dab475d7db527bf9dc5072b` | `docs/planning/AGENT_QOSHIMCHA_VA_STORY.md` |
| 3 | `KATTA_STORY_SOUND_VA_UI.md` | `1ac4aF4JDt7d7kBD-ANpkel7Wm_6f6lDn` | 28 447 B | `87faad5361790031955c69d34a27a98735b058c20f7e85bbad4b147317aee29b` | `docs/planning/KATTA_STORY_SOUND_VA_UI.md` |

### Ziddiyat ustuvorligi (hujjatlardan olingan qoida, o‘zgartirilmagan)

1. `KATTA_STORY_SOUND_VA_UI.md` — **hikoya, ovoz, UI** bo‘yicha ustun.
2. `AGENT_QOSHIMCHA_VA_STORY.md` — **texnik va ish jarayoni** bo‘yicha ustun (xavfsizlik, ruxsat, fazalar orasidagi bog‘liqlik).
3. `MASTER_PLAN.md` — umumiy reja; yuqoridagilar bilan ziddiyatda ikkinchi o‘rinda.

### Asosiy talablar (qisqa jamlanma)

- **Engine:** Godot 4, **GDScript** (typed), Compatibility renderer, 1280×720, `canvas_items` stretch.
- **Janr:** 2D pixel-art, top-down, open-world. Texture grid **16×16**.
- **Nishon:** desktop, **avvalo Windows**; Linux/macOS keyin — har biri alohida sinov yoki BLOCKED.
- **Arxitektura:** gameplay logikasi **input va transportdan ajratilgan** (P1 dan boshlab), shunda Phase 13 da 2–4 kishilik online co-op qo‘shiladi. 13-gacha LAN spike, yakuniy online keyin.
- **Hikoya:** "AETHERFALL: Echoes of the Shattered Heart" — Aether Heart parchalanishi (The Sundering), Warden, Echo lar, Void = nosoz tozalash protokoli (yovuz xudo emas). 3 yakun: Ochiq arxiv / Tarqoq xotiralar / Jim bog‘.
- **Fazalar:** 0→14 ketma-ket, har birida Gate Check. Phase 0 ichida kichik vazifalar: **P0-01 … P0-05**, keyin **P1-01**.
- **Qat’iy taqiqlar:** bosqichsiz ishlash, ruxsatsiz public qilish/nashr/xarajat/o‘chirish, branch protection’ni chetlab o‘tish, litsenziyasi noaniq asset, "ko‘rildi/tinglandi" deb yolg‘on da’vo.
- **Sifat dalili:** CI green, headless import, testlar, export smoke test, qo‘lda sinov — **har biri alohida dalil**. Headless test vizual/game-feel o‘rnini bosmaydi.

> ⚠️ Eslatma: `MASTER_PLAN.md` Phase 0 da "public repo yaratish" deydi, lekin repo **allaqachon mavjud va private**.
> Yangi public repo ochish — qaytarib bo‘lmaydigan ommaviy harakat, shu sababli **egasining roziligisiz qilinmaydi** (§9, B-05).

---

## 2. Repo holati va ruxsatlar — VERIFIED

| Band | Natija |
|---|---|
| Repo | `https://github.com/ahmadjon09/PixelGame.git` |
| Ko‘rinishi | **private** (`"private": true`) |
| Default branch | `main` |
| Issues | yoqilgan (`hasIssuesEnabled: true`) |
| Mavjud branchlar (remote) | faqat `main` = `df1019aa…` |
| Ochiq issue / PR | 0 / 0 |
| CI workflow | 0 ta (`actions/workflows.total_count = 0`) |
| Mening ruxsatim (`permissions`) | `admin: true`, `maintain: true`, `push: true`, `triage: true`, `pull: true` |
| Branch protection | **aniqlanmadi** — API `403 Resource not accessible by integration` (token bu endpoint’ga yetarli emas, protection **yo‘q** degani emas) |
| Lokal holat | branch `arena/6e02614d-pixelgame`, tree toza, faqat `README.md` (`# PixelGame`) mavjud edi |

**Mavjud ish yo‘q qilinmadi:** tekshiruv vaqtida repoda `README.md` dan boshqa hech narsa yo‘q edi; hech qanday fayl o‘chirilmadi yoki ustidan yozilmadi.

**Commit identifikatsiyasi:** `user.name=ahmadjon09`, `user.email=154054435+ahmadjon09@users.noreply.github.com`.

---

## 3. Apparat va OS — VERIFIED

| Parametr | Qiymat |
|---|---|
| OS | Debian GNU/Linux 12 (bookworm), x86_64 |
| CPU | 2 vCPU |
| RAM | 3.8 GiB |
| Disk | 21 GB (20 GB bo‘sh) |
| Grafik muhit | **yo‘q** — `DISPLAY` va `WAYLAND_DISPLAY` o‘rnatilmagan, `/tmp/.X11-unix` mavjud emas |
| Audio qurilma | **yo‘q** (tinglash imkonsiz) |

**Natija:** bu muhit **headless CI** sifatida ishlatiladi. O‘yinni "ko‘rib/eshitib" tekshirish bu yerda **mumkin emas** —
bunday tekshiruv o‘rniga hech qachon avtomatik testni "vizual review" deb yozmaymiz (`VISUAL_REVIEW_BLOCKED`, `AUDIO_REVIEW_BLOCKED`).

---

## 4. Vositalar — VERIFIED

| Vosita | Versiya | Holat | Izoh |
|---|---|---|---|
| Git | 2.39.5 | ✅ | commit/push/branch ishlaydi |
| `gh` CLI | 2.23.0 | ✅ | `ahmadjon09` sifatida token bilan autentifikatsiya qilingan |
| Python | 3.11.2 | ✅ | yordamchi skriptlar uchun |
| `curl` / `wget` / `unzip` / `zip` | mavjud | ✅ | |
| Node/npm | mavjud | ✅ | npm orqali Godot **topilmadi** (pastga qarang) |
| OpenSSL/CA | mavjud | ⚠️ | ayrim hostlarga TLS ulanish sandbox tomonidan yopiladi (§7) |

---

## 5. Godot: versiya qarori va engine holati

### 5.1 Rasmiy sayt tekshiruvi — VERIFIED

Manbalar (2026-12-12 da olindi):

- Rasmiy yuklab olish sahifasi: <https://godotengine.org/download/linux/> — sahifada **Godot Engine 4.8**, sana **10 December 2026**, export templates bilan birga ko‘rsatilgan.
- GitHub Releases API: <https://api.github.com/repos/godotengine/godot/releases> —

```
4.8-stable   | 4.8-stable   | prerelease=False | 2026-12-10T19:16:23Z   ← eng yangi stable
3.6.3-stable | 3.6.3-stable | prerelease=False | 2026-08-22T14:05:19Z
4.7.2-stable | 4.7.2-stable | prerelease=False | 2026-08-18T16:12:28Z
```

Ikkala manba bir xil natija berdi: **4.8-stable — bugungi eng yangi barqaror Godot 4 versiyasi.**

### 5.2 Qabul qilingan qaror

> **PINNED ENGINE: Godot 4.8-stable (2026-12-10), flavor: standard (non-.NET).**
> Export templates: `Godot_v4.8-stable_export_templates.tpz` — **shu versiya bilan majburiy juftlikda**.
> Bu versiya alohida test va PR qilinmasdan **o‘zgartirilmaydi** (foydalanuvchi talabi + hujjat talabi).

Sababi: (a) eng yangi stable — hujjat "latest stable" talab qiladi; (b) 4.8 chiqqaniga 2 kun bo‘lgani uchun **regressiya riski** bor,
shuning uchun keyingi vazifada birinchi headless import testi shu versiyaning ishlashini dalillaydi; agar import muvaffaqiyatsiz bo‘lsa —
sabab yoziladi va **4.7.2-stable** ga tushirish alohida PR bilan taklif qilinadi (jimgina almashtirilmaydi).

### 5.3 Engine binary holati — ❌ BLOCKED

`godot`, `godot4`, `Godot`, `godot-headless` — PATH’da **yo‘q**. `/opt` va `/usr/local/bin` da ham yo‘q.

Yuklab olishga urinishlar va **haqiqiy** natijalari:

```
# 1) GitHub release asset (rasmiy)
$ curl -L "https://github.com/godotengine/godot/releases/download/4.8-stable/Godot_v4.8-stable_linux.x86_64.zip"
curl: (35) OpenSSL SSL_connect: SSL_ERROR_SYSCALL in connection to
        release-assets.githubusercontent.com:443
# exit code 35

# 2) Rasmiy sayt hosti
$ curl -s -o /dev/null -w "%{http_code}" https://godotengine.org/download/
000                                              # exit code 35 (TLS yopildi)

# 3) Boshqa tarqatish kanallari
downloads.godotengine.org  → TLS bloklangan
objects.githubusercontent.com → TLS bloklangan
```

Sabab: bu sandbox’ning chiqish tarmog‘i **allowlist** bilan cheklangan (faqat `github.com`, `codeload.github.com`,
`api.github.com`, `registry.npmjs.org`, `pypi.org`, `files.pythonhosted.org`). GitHub **metadata** (`api.github.com`) ochiladi,
lekin **release asset haqiqiy fayli** `release-assets.githubusercontent.com` orqali ketadi va u yopilgan.

**Muqobil kanallar ham tekshirildi (ishlamadi):**
- `pip`: `godot` (DOT tili, aloqasi yo‘q), `godot-engine` / `godot4` → **404** (mavjud emas).
- `npm`: `godot` = streaming event processor (aloqasi yo‘q), `godot-bin` → **404**.
- Godot’ni manbadan kompilatsiya qilish: scons + ~20–40 daqiqa build + GB’lab dependency kerak; 2 vCPU/3.8 GB muhitda bu
  **CI uchun ishonchsiz** va repo uchun og‘ir. Buni "yechim" sifatida da’vo qilmayman.

### 5.4 Vaqtinchalik statik tekshiruv vositasi — ⚠️ QISMAN

Engine o‘rnini bosish uchun emas, **faqat GDScript sintaksisi va uslubini** tekshirish uchun sandbox ichida o‘rnatildi:

```
$ /home/user/.godot-tools/bin/gdlint --version
gdlint 4.5.0        # gdparse 4.5.0, gdformat 4.5.0  (gdtoolkit 4.5.0, PyPI)
```

Ishlash dalili (haqiqiy chiqish):

```
$ gdlint /tmp/gdtest/sample.gd
/tmp/gdtest/sample.gd:6: Error: unused function argument 'delta' (unused-argument)
Failure: 1 problem found            # exit 1

$ gdlint /tmp/gdtest/broken.gd
Unexpected token Token('TYPE_HINT', 'print') at line 4, column 2.
Failure: 1 problem found            # exit 1  (sintaksis xatosini ushladi)
```

**Cheklovlar (yashirmayman):**
1. Bu **parser/linter**, Godot engine emas — `project.godot` import, sahna ochilishi, `--headless --quit`, FPS, fizika, rendering **tekshirilmaydi**.
2. `gdtoolkit` 4.5.x — target 4.8 dan orqada; 4.8 da qo‘shilgan yangi sintaksis noto‘g‘ri "xato" deb ko‘rsatilishi mumkin. Shubha bo‘lsa, natija engine testi bilan tasdiqlanishi shart.
3. O‘rnatilgan joyi: `/home/user/.godot-tools/` — **repo tashqarisida**, commit qilinmaydi, `requirements` da ham yo‘q (versiya repo siyosatiga aralashmasin).

**Xulosa:** P0-03 gate’i ("editor headless import, exit code 0") bu muhitda **bajarilmaydi** — u Godot binary talab qiladi.
Buning uchun aniq nima kerakligi §9, B-01 da yozilgan.

---

## 6. Google Drive holati — ⚠️ PARTIAL

| Band | Natija |
|---|---|
| Connector | **enabled** (google_drive) |
| Loyiha papkasi | `1enNQAmOsTsYWQewEFqatbwClQ_PPf_Qb` — mavjud |
| Ichidagi struktura | `00_MASTER_PLAN`, `01_DevLogs`, `02_Assets`, `03_DesignDocs`, `04_Releases` — **5 ta papka allaqachon yaratilgan** |
| `00_MASTER_PLAN` ichi | 3 ta hujjat (yuqoridagi jadval) — `PROGRESS.md` **hali yo‘q** |
| O‘qish | ✅ ishlaydi (`download_file`, `list_files`) |
| **Yozish testi** | ✅ **o‘tkazildi (2026-12-12):** `upload_file` → `01_DevLogs/DevLog_P0-01_2026-12-12.md` (ID `1Be2d-6BbrAtFC9FIvKwzIVg_9EjwotKo`) va `00_MASTER_PLAN/PROGRESS.md` (ID `1c-J_t76uh-tiE3cpnt7WLSNZArmreRaC`) — ikkalasi `success: true` |
| Maxfiy ma’lumot | Token/kalit hech qayerga yozilmagan |

---

## 7. Tarmoq allowlist (o‘lchangan)

| Host | HTTP | Holat |
|---|---|---|
| `api.github.com` | 200 | ✅ ruxsat |
| `github.com` | 200/302 | ✅ ruxsat (metadata) |
| `codeload.github.com` | 301 | ✅ ruxsat |
| `pypi.org` | 200 | ✅ ruxsat |
| `files.pythonhosted.org` | 404 (host javob berdi) | ✅ ruxsat |
| `registry.npmjs.org` | 200 | ✅ ruxsat |
| `release-assets.githubusercontent.com` | TLS xatosi (35) | ❌ bloklangan |
| `godotengine.org` | TLS xatosi (35) | ❌ bloklangan |
| `downloads.godotengine.org` | TLS xatosi | ❌ bloklangan |
| `objects.githubusercontent.com` | TLS xatosi | ❌ bloklangan |

**Amaliy oqibat:** asset (CC0 paketlar, audio) yuklab olish ham shu sabab bilan **bloklangan** bo‘lishi mumkin.
P0-05 (asset pack) va Phase 11 (audio) ishlaridan oldin har bir host alohida sinaladi; ishlamasa — BLOCKED yoziladi, "litsenziya tekshirildi" deb da’vo qilinmaydi.

---

## 8. Nima ishlaydi / nima yo‘q

**✅ Ishlaydi:**
- Git bilan lokal ishlash, branch, commit, push (ruxsat tasdiqlangan).
- GitHub API: repo/issue/branch boshqaruvi.
- Hujjatlarni Drive’dan o‘qish, papka strukturasini ko‘rish.
- GDScript fayllarini yozish va **sintaksis/uslub** bo‘yicha statik tekshirish (`gdlint`).
- Markdown hujjatlar, `docs/` yuritish.

**❌ Yo‘q (BLOCKED):**
- Godot engine binary (import, `--headless --quit`, sahna ishga tushirish, FPS o‘lchash).
- O‘yinni vizual ko‘rish (DISPLAY yo‘q) → `VISUAL_REVIEW_BLOCKED`.
- Audio tinglash va miks balansini quloq bilan tekshirish → `AUDIO_REVIEW_BLOCKED`.
- Real Windows/Linux/macOS export va smoke test.
- Asset/audio pack yuklab olish (allowlist → hozircha blok).
- GitHub **Issue** yaratish (token ruxsati — B-09); PR yaratish hali sinalmagan.

---

## 9. Blockerlar va egadan aniq nima kerak

| ID | Blocker | Kerak bo‘lgan narsa (aniq) | Kim hal qiladi |
|---|---|---|---|
| **B-01** | Godot binary yo‘q, yuklab bo‘lmaydi | Sandbox tarmog‘iga `release-assets.githubusercontent.com` (yoki `downloads.godotengine.org`) ni qo‘shish; **yoki** `Godot_v4.8-stable_linux.x86_64.zip` ni qo‘lda repo tashqarisiga joylash; **yoki** sandbox’ni Godot o‘rnatilgan obrazda qayta ishga tushirish | Ega / platforma |
| **B-02** | Vizual tekshiruv yo‘q | Virtual display (`xvfb`) + screenshot olish imkoni; yoki Godot’ni egasining Windows mashinasida ochib natija yuborishi | Ega / platforma |
| **B-03** | Audio tinglash yo‘q | Audio qurilma yoki egasi tomonidan tinglab tasdiqlash | Ega / platforma |
| ~~B-04~~ | ~~Drive’ga yozish sinalmagan~~ → **RESOLVED 2026-12-12** | — | Agent (bajarildi) |
| **B-05** | Repo private, MASTER_PLAN esa "public repo" deydi | Repo’ni public qilish yoki private qoldirish — **faqat egasining qarori** (qaytarib bo‘lmaydigan ommaviy harakat) | **Ega** |
| **B-06** | Branch protection holati noma’lum (403) | `admin:repo` scope’li token yoki egasining tasdiqlashi; protection bor bo‘lsa — CI talabini qanoatlantirish | Ega |
| **B-09** | GitHub **Issue** yaratilmaydi: `gh issue create` va REST `POST /issues` → `403 Resource not accessible by integration`. Token scope’i bo‘sh (GitHub App token, `issues: write` yo‘q) | Arena’da GitHub’ni `issues: write` (yoki `repo`) ruxsati bilan qayta ulash; yoki egasi issue’ni o‘zi ochishi | Ega / platforma |

**Muhim:** B-01..B-03 va B-05 **hech qanday kod yozishni to‘xtatmaydi** — loyiha papkasi, `project.godot`, skriptlar,
`data/`, test-loyihalari engine’siz ham yozilishi va `gdlint` bilan statik tekshirilishi mumkin. Faqat **gate’ni "import ishladi"** deb yopish mumkin emas.

---

## 10. Bajarilgan buyruqlar (takrorlash uchun)

```bash
# Repo holati
git -C /home/user/PixelGame status --porcelain
git -C /home/user/PixelGame branch --show-current
git ls-remote --heads origin

# GitHub ruxsatlari
gh auth status
gh api repos/ahmadjon09/PixelGame --jq '{name,private,permissions}'
gh api repos/ahmadjon09/PixelGame/branches/main/protection

# Muhit
cat /etc/os-release; uname -m; nproc; free -h; df -h /home/user
for c in godot godot4 Godot godot-headless; do command -v $c; done
echo "DISPLAY=${DISPLAY:-<unset>}"

# Godot versiyasi (rasmiy)
curl -s "https://api.github.com/repos/godotengine/godot/releases?per_page=15"
# → 4.8-stable | prerelease=False | 2026-12-10T19:16:23Z

# Statik tekshiruv vositasi
python3 -m venv /home/user/.godot-tools
/home/user/.godot-tools/bin/pip install "gdtoolkit==4.5.0"
/home/user/.godot-tools/bin/gdlint --version
```

---

## 11. Keyingi yagona kichik vazifa

> **P0-02 — Repo sozlash (mavjud ishni saqlash bilan):** Godot 4 uchun `.gitignore` (rasmiy Godot 4 template asosida),
> `LICENSE` (MIT — kod uchun; assetlar alohida), `CONTRIBUTING.md` (Golden Rules), `README.md` yangilash,
> `docs/` indeksi + `assets/CREDITS.md` skeleti, `docs/DECISION_LOG.md` va `docs/BLOCKERS.md` ni yozish.
> **Gate:** `git status` toza bo‘ladi, ignore qoidalari `.godot/` va export artefaktlarini to‘g‘ri ushlaydi,
> mavjud `README.md` va `docs/planning/*` **o‘chirilmaydi**, commit + PR ochiladi.
> Bu vazifa **engine talab qilmaydi** → B-01 ga bog‘liq emas.
