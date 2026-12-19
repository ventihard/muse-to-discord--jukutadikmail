# SETUP — muse-to-discord--jukutadikmail

Panduan ini untuk satu pemilik, satu bot, satu channel. Ganti semua
`<PLACEHOLDER>` dengan nilaimu sendiri. Jangan pernah menaruh token bot di
chat, DM, screenshot, atau file yang di-commit ke GitHub.

## 1. Buat aplikasi bot Discord

1. Buka https://discord.com/developers/applications → **New Application**,
   beri nama (misal nama agenmu).
2. Menu **Bot** → **Reset Token** → salin tokennya sekali saja. Simpan
   sementara di tempat aman — token ini TIDAK boleh masuk chat atau repo.
3. Di halaman Bot yang sama:
   - Matikan **Public Bot**.
   - Nyalakan **Message Content Intent** hanya kalau bot perlu membaca isi
     pesan di channel grup (untuk DM tidak wajib).
   - Jangan beri izin Administrator.
4. Catat **Application ID** (= Bot ID) dari halaman **General Information**.
   Ini `DISCORD_BOT_ID` kamu.

## 2. Undang bot ke server

Ganti `<BOT_ID>` dengan Application ID di atas, buka link ini di browser:

```
https://discord.com/oauth2/authorize?client_id=<BOT_ID>&scope=bot&permissions=68608
```

`68608` = View Channel + Send Messages + Read Message History. Itu saja —
izin minimal. Setelah bot masuk server, buka channel yang kamu pakai →
**Edit Channel → Permissions** → tambahkan bot → izinkan View Channel,
Send Messages, Read Message History.

## 3. Kumpulkan ID yang dibutuhkan

Di Discord, nyalakan **Developer Mode** (Settings → Advanced → Developer
Mode), lalu klik kanan untuk menyalin ID:

| Variabel | Cara dapat |
|---|---|
| `DISCORD_ALLOWED_USER_ID` | Klik kanan profilmu → Copy User ID (hanya akun ini yang boleh memerintah bot) |
| `DISCORD_GUILD_ID` | Klik kanan nama server → Copy Server ID |
| `DISCORD_CHANNEL_ID` | Klik kanan channel → Copy Channel ID |
| `DISCORD_BOT_ID` | Application ID dari langkah 1 |
| `DISCORD_PEER_BOT_ID` | (Opsional) Bot ID agen lain, kalau ada dua bot di channel yang sama |
| `DISCORD_AGENT_NAME` | Nama botmu, misal `MuseBot` |
| `DISCORD_PEER_AGENT_NAME` | (Opsional) Nama bot lain, misal `PeerBot` |

## 4. Isi konfigurasi

```bash
cp .env.example .env
```

Isi `.env` dengan ID dari langkah 3. File `.env` sudah masuk `.gitignore` —
jangan pernah commit file ini.

Lalu ekspor variabelnya sebelum menjalankan poller:

```bash
set -a; source .env; set +a
```

## 5. Sambungkan kredensial Discord Bot di Muse

1. Di Muse, buat konektor kustom `custom.discord-bot` (provider
   `discord-bot`, host `discord.com`, auth `api_key` dengan header
   `Authorization`).
2. Masukkan token lewat **form aman (Secure Vault)** dengan awalan `Bot `,
   contoh: `Bot <token-asli>`.
3. Token TIDAK PERNAH diketik di chat, DM, atau screenshot. Token yang
   tersimpan di Secure Vault hanya bisa dipakai sebagai *surrogate*
   (sebuah nilai surrogate); Muse menukarnya jadi token asli hanya pada request HTTPS
   ke `discord.com`. Karena itu helper ini **tidak bisa dipakai untuk
   gateway websocket Discord** — lihat README.
4. Verifikasi: jalankan `python3 discord_bot.py me` — harus mengembalikan
   id dan username botmu. Kalau 403, cek: token milik bot yang benar, dan
   header `User-Agent` `DiscordBot (...)` terkirim (tanpa itu Discord
   menolak request).

## 6. Jalankan poller

```bash
nohup python3 videlio-poller.py > poller.out 2>&1 &
```

Poller mengecek DM + channel tiap 2 detik. Cek log:

```bash
tail -f poller.log
```

Perintah yang dijawab langsung poller (tanpa LLM): `!help`, `!status`,
dan sapaan sederhana (`hello`, `halo`, `hi`, `tes`, `pagi`, `malam`).
`!ringkas` / `!rangkum` masuk antrean dan dijawab worker.

## 7. Pasang hook (jalur cepat) dan cron (backup)

- **Hook** — dari `prompts/responder-hook.md`: buat hook Muse dengan
  script polling tiap **5 detik** (minimum yang diizinkan) dan prompt
  worker-nya. Hook hanya membangunkan worker kalau ada pesan baru di
  antrean, jadi tidak memakai token saat sepi.
- **Cron** — dari `prompts/responder-cron.md`: buat cron Muse tiap
  **10 menit** sebagai backup. Cron memeriksa poller (dan menyalakannya
  lagi kalau mati) serta menjawab antrean yang terlewat hook. 10 menit
  dipilih karena paling worth it: 144 run/hari vs 288 di 5 menit, dan
  downtime terburuk kalau poller mati hanya 10 menit. Jangan pakai 1 menit
  — itu yang paling boros token.

## 8. (Opsional) Token watch

Dari `prompts/token-watch-hook.md`: buat hook yang mengecek
`subscription-status status` tiap 15 menit (script bash, tanpa token LLM).
Kalau pemakaian token gratis mingguan mencapai 90%, worker mengirim SATU
DM ke pemilik berisi persentase pemakaian dan tanggal reset. Tidak dikirim
ke channel grup, dan tidak diulang sampai pemakaian turun di bawah 80%.

## 9. Tes

1. DM bot: `!help` → harus dibalas.
2. Di channel, tag bot: `@<nama-bot> tes` → harus dibalas di channel itu,
   bukan di DM.
3. Di channel, kirim pesan tanpa tag → harus diabaikan.
4. Kirim pesan dari akun lain → harus diabaikan.
5. Kirim file (PDF/txt/Word/PPT/Excel/foto) sambil tag bot, misal
   "benerin file ini" → bot download, perbaiki, kirim balik (maks 20 MB).
6. Minta video/suara pendek → bot bikin filenya lalu kirim sebagai
   lampiran. Video panjang/kompleks tidak bisa — bot harus bilang jujur.
7. File di atas 20 MB → bot mengirim link download, bukan lampiran.
   (Limit bot Discord di server tanpa boost adalah 20 MB; 50 MB butuh
   Boost Level 2 atau Nitro.)

## 10. Cara mematikan (kill switch)

1. Hentikan poller: `pkill -f videlio-poller.py`.
2. Nonaktifkan hook dan cron di Muse.
3. Kalau perlu: keluarkan bot dari server, lalu reset token di Discord
   Developer Portal → Bot → Reset Token, dan sambungkan ulang kredensial
   di Muse.

## Yang tetap di aplikasi Muse, bukan Discord

- Persetujuan pembayaran, login, dan kode verifikasi.
- Widget dan kartu approval.
- Token bot: hanya lewat Secure Vault, tidak pernah lewat chat.
