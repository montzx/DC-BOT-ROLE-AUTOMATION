# Discord Multi-Server Role Bot (Button / Select Menu Roles)

Bot Discord berbasis `discord.py` v2.x untuk fitur **Auto-Assign Role** melalui
Button atau Dropdown (Select Menu), mendukung banyak server sekaligus dengan
konfigurasi tersimpan di **PostgreSQL** (aman untuk deploy di PaaS seperti
Render yang filesystem-nya ephemeral).

## 📁 Struktur Proyek

```
discord-role-bot/
├── main.py                     # Entry point bot
├── database.py                 # Layer database PostgreSQL (asyncpg)
├── requirements.txt
├── render.yaml                  # Infra-as-code untuk deploy ke Render
├── .env.example                 # Panduan menyimpan token bot & DATABASE_URL
└── cogs/
    ├── __init__.py
    ├── role_management.py       # Slash command & logic toggle role
    └── views.py                 # Komponen Button & Select dinamis (persistent)
```

## 🚀 Instalasi

1. **Clone/salin folder ini**, lalu masuk ke direktorinya.
2. **Buat virtual environment** (opsional tapi disarankan):
   ```bash
   python -m venv venv
   source venv/bin/activate   # Windows: venv\Scripts\activate
   ```
3. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```
4. **Siapkan PostgreSQL** (untuk development lokal, paling gampang pakai Docker):
   ```bash
   docker run --name role-bot-pg -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=role_bot -p 5432:5432 -d postgres:16
   ```
5. **Buat bot Discord**:
   - Buka https://discord.com/developers/applications → **New Application**.
   - Masuk ke tab **Bot** → klik **Reset Token** → salin token.
   - Di tab **Bot**, aktifkan **Server Members Intent** (disarankan, tidak wajib untuk fitur role toggle).
6. **Siapkan file environment**:
   ```bash
   cp .env.example .env
   ```
   Isi `DISCORD_TOKEN=` dengan token bot kamu, dan `DATABASE_URL=` dengan connection
   string Postgres (default di `.env.example` sudah cocok dengan container Docker di atas).
7. **Invite bot ke server** dengan scope `bot` + `applications.commands`, dan
   permission minimal:
   - `Manage Roles`
   - `Send Messages`
   - `Embed Links`

   Contoh URL invite (ganti `CLIENT_ID`):
   ```
   https://discord.com/api/oauth2/authorize?client_id=CLIENT_ID&permissions=268437504&scope=bot%20applications.commands
   ```
8. **Jalankan bot**:
   ```bash
   python main.py
   ```

## ☁️ Deploy ke Render (Free Tier)

Render **Free** hanya menyediakan tipe **Web Service** (Background Worker &
Cron Job perlu plan berbayar). Karena itu, `main.py` sudah dilengkapi server
HTTP kecil (`aiohttp`) yang listen di endpoint `/` — cuma untuk lolos sebagai
"Web Service" di mata Render, bukan untuk melayani trafik sungguhan.

### 1. Push kode ke GitHub
Pastikan `.env` **tidak** ikut ter-push (sudah di `.gitignore`).

### 2. Buat Blueprint di Render
1. https://dashboard.render.com → **New +** → **Blueprint**
2. Pilih repo `discord-role-bot`
3. Render membaca `render.yaml`, lalu preview 2 resource:
   - `discord-role-bot` (**Web Service**, plan Free)
   - `role-bot-db` (PostgreSQL, plan Free)
4. Klik **Apply**

### 3. Isi `DISCORD_TOKEN`
Saat Apply, Render minta isi variabel yang `sync: false` — masukkan token bot
Discord kamu. Kalau terlewat, isi manual belakangan di tab **Environment**
service `discord-role-bot`.

### 4. Cek Logs
Tab **Logs**, tunggu sampai muncul:
```
Health-check web server berjalan di 0.0.0.0:XXXX
Slash command tersinkron: 2 command (global).
Login sebagai NamaBotKamu (ID: ...)
```

### 5. ⚠️ WAJIB: Pasang Uptime Pinger
Web Service Free Render otomatis **sleep** setelah ~15 menit tanpa ada
request HTTP masuk. Kalau bot sleep, koneksi ke Discord ikut terputus.
Supaya bot tetap online 24 jam, pakai layanan gratis untuk ping URL bot
secara berkala:

1. Salin URL service kamu dari dashboard Render, contoh:
   `https://discord-role-bot-xxxx.onrender.com`
2. Daftar gratis di salah satu:
   - **UptimeRobot**: https://uptimerobot.com → **Add New Monitor** → tipe
     `HTTP(s)` → masukkan URL di atas → interval **5 menit** (minimum di plan gratis)
   - **cron-job.org**: alternatif lain, bisa atur interval lebih fleksibel
3. Selesai — selama monitor ini aktif, bot akan terus "dibangunkan" sebelum
   sempat sleep.

> 💡 **Kejujuran soal keterbatasan cara ini**: ini tetap solusi *best-effort*,
> bukan garansi 100% uptime. Kalau sekali saja ping terlambat/gagal saat bot
> sudah terlanjur sleep, akan ada jeda beberapa detik-menit sebelum bot online
> lagi (Render perlu "cold start" ulang). Untuk bot komunitas besar/serius
> yang butuh keandalan tinggi, upgrade service ke plan **Starter** (~$7/bulan)
> jauh lebih stabil karena tidak pernah sleep dan bisa pakai tipe **Background
> Worker** yang memang didesain untuk proses non-HTTP seperti bot Discord.

**Kenapa PostgreSQL, bukan SQLite, di Render?** Filesystem Render bersifat
*ephemeral* — setiap redeploy akan menghapus file lokal seperti `role_bot.db`.
Dengan PostgreSQL (baik add-on Render maupun provider lain seperti Supabase/Neon),
data menu & role kamu tetap aman walau bot di-redeploy atau instance-nya diganti.

> 💡 Tanpa `render.yaml`, kamu juga bisa setup manual: buat **PostgreSQL** instance
> baru di Render, salin **Internal Database URL**-nya, lalu buat **Web Service**
> terpisah dan isi env var `DATABASE_URL` + `DISCORD_TOKEN` secara manual di tab
> Environment.

> ⚠️ **Penting — Role Hierarchy**: Di *Server Settings > Roles*, pastikan role
> bot berada **di atas** semua role yang ingin dibagikan lewat menu ini. Jika
> tidak, bot akan otomatis menolak dengan pesan error hierarki saat
> `/add_role_option` atau saat user mengklik komponen.

## 🧩 Cara Pakai

### 1. `/setup_role_menu`
Membuat pesan menu role baru (masih kosong).
- `judul` — judul embed
- `deskripsi` — instruksi untuk member
- `tipe` — `Button` atau `Select Menu (Dropdown)`
- `channel` *(opsional)* — channel tujuan, default channel saat ini

Bot akan membalas secara ephemeral dengan **Menu ID**, contoh: `Menu ID: 1`.

### 2. `/add_role_option`
Menambahkan opsi role ke menu yang sudah dibuat.
- `menu_id` — pilih dari autocomplete (menampilkan judul & tipe menu)
- `role` — role Discord yang akan diberikan/dicopot
- `label` — teks pada tombol/dropdown
- `emoji` *(opsional)*
- `gaya` *(opsional, khusus tipe Button)` — primary/secondary/success/danger

Ulangi command ini untuk menambah opsi lain ke menu yang sama (maks 25 opsi
per menu, sesuai batas Discord).

### 3. Interaksi User
Saat member mengklik tombol atau memilih opsi di dropdown:
- Jika **belum** punya role → role diberikan + pesan ephemeral "➕ Role ... berhasil ditambahkan!"
- Jika **sudah** punya role → role dicopot + pesan ephemeral "➖ Role ... dicopot!"

## 🔒 Keamanan & Ketahanan

- **Permission check**: `/setup_role_menu` dan `/add_role_option` hanya bisa
  dijalankan oleh member dengan izin **Administrator** atau **Manage Roles**
  (dicek lewat `app_commands.check`).
- **Role hierarchy check**: sebelum menambahkan opsi maupun saat toggle
  role, bot memeriksa apakah `bot.top_role` lebih tinggi dari role target.
  Jika tidak, user/admin diberi pesan error yang jelas beserta solusinya.
- **Role khusus**: role `@everyone` dan role yang `managed` (misalnya role
  bot lain / Nitro Booster) otomatis ditolak saat ditambahkan sebagai opsi.
- **Persistent Views**: semua menu yang sudah dibuat disimpan di SQLite dan
  didaftarkan ulang otomatis saat bot restart (`cog_load` di
  `role_management.py`), sehingga tombol/dropdown lama tetap berfungsi tanpa
  perlu dibuat ulang.
- **Multi-server**: setiap baris di tabel `role_menus`/`role_options`
  terikat ke `guild_id` masing-masing, sehingga aman dipakai di banyak
  server dari satu instance bot yang sama.

## 🗄️ Skema Database (PostgreSQL)

```sql
role_menus (
    menu_id     BIGSERIAL PRIMARY KEY,
    guild_id    BIGINT,
    channel_id  BIGINT,
    message_id  BIGINT,
    menu_type   TEXT,   -- 'button' | 'select'
    title       TEXT,
    description TEXT
)

role_options (
    option_id BIGSERIAL PRIMARY KEY,
    menu_id   BIGINT REFERENCES role_menus(menu_id) ON DELETE CASCADE,
    role_id   BIGINT,
    label     TEXT,
    emoji     TEXT,
    style     TEXT   -- primary | secondary | success | danger (untuk button)
)
```

Tabel dibuat otomatis (`CREATE TABLE IF NOT EXISTS`) saat bot pertama kali
konek ke database — tidak perlu migrasi manual. ID Discord (snowflake)
disimpan sebagai `BIGINT`, bukan `INTEGER`, karena nilainya jauh melebihi
batas `INTEGER` 32-bit.
