# muse-to-discord--jukutadikmail

Jembatan pribadi antara Muse dan Discord: Muse kamu bisa diajak chat lewat DM
Discord dan di satu channel grup — tapi hanya kalau ditag. Dibuat untuk satu
pemilik, satu bot, satu channel. Bukan layanan publik.

> **Bukan produk resmi Meta atau Muse.** Ini proyek pribadi yang jalan di VM
> Muse kamu sendiri, memakai token bot Discord kamu sendiri.

## Apa yang dilakukan

- **DM privat:** chat normal dengan bot, hanya dari satu User ID yang kamu
  izinkan. DM dari orang lain diabaikan.
- **Channel grup, tag-only:** di channel grup, bot hanya membalas kalau ditag
  (`@<nama-bot>`). Pesan tanpa tag diabaikan, begitu juga pesan bot lain yang
  tidak men-tag bot ini.
- **Typing heartbeat:** begitu pesan masuk antrean, bot langsung menampilkan
  "sedang mengetik" dan mengirim reaksi 👀, lalu mengulang typing tiap ~8 detik
  sampai 90 detik selagi Muse berpikir — jadi tidak terasa diam.
- **Balasan pendek, tidak nge-ping:** balasan panjang dipecah tiap 1950 karakter,
  dan balasan tidak pernah me-mention `@everyone`, `@here`, atau pengguna lain
  (`allowed_mentions: {"parse": []}`).
- **Tahan 429:** kalau Discord membatasi (429), bot memakai header
  `Retry-After` (maks 45 detik) dan backoff eksponensial 1 detik digandakan
  sampai 30 detik.
- **Log disamarkan:** log poller hanya menyimpan message ID, nama author, dan
  preview maksimal 60 karakter. Token tidak pernah masuk log.
- **Grup berurutan + `!ringkas`:** kalau dua bot ditag bersamaan, bot ini
  memeriksa dulu apakah bot lain sudah menjawab — kalau sudah, ia hanya memberi
  follow-up / ringkasan, bukan mengulang jawaban. `!ringkas` / `!rangkum`
  membuat ringkasan moderator dari percakapan channel.
- **Kirim file:** video, suara (TTS), foto, PDF, txt, Word (.docx), PowerPoint
  (.pptx), dan Excel (.xlsx) bisa dikirim sebagai lampiran, maksimal 20 MB.
  File yang kamu kirim ke bot bisa di-download, diperbaiki, lalu dikirim balik.
- **File besar:** di atas 20 MB, bot tidak memaksa upload ke Discord (pasti
  ditolak) — file di-upload ke penyimpanan Muse dan bot mengirim link
  download-nya beserta tanggal kedaluwarsa link.
- **Token watch:** hook yang mengecek pemakaian token gratis mingguan tiap
  15 menit (tanpa memakai token LLM) dan mengirim SATU DM ke pemilik kalau
  pemakaian mencapai 90%, lengkap dengan tanggal reset.

## Apa yang TIDAK dilakukan

- **Tidak ada auto-approve.** Persetujuan pembayaran, login, dan kode
  verifikasi tidak pernah dilakukan lewat Discord — tetap di aplikasi Muse.
- **Tidak ada gateway Discord dari dalam Muse.** Bot ini memakai REST polling
  (mengecek pesan tiap 2 detik), bukan gateway websocket. Kenapa? Token bot
  di Muse disimpan sebagai *surrogate* yang hanya ditukar jadi
  token asli pada request HTTPS ke `discord.com`. Gateway websocket mengirim
  token di dalam frame `Identify` ke `gateway.discord.gg`, jadi surrogate
  tidak ditukar dan Discord menolak login dengan "Improper token has been
  passed". Ini sudah dicoba langsung (discord.py 2.7.1): koneksi gateway
  berhasil, login gagal. Kalau kamu mau gateway, jalankan bot di server
  sendiri dengan token asli — bukan lewat Muse.
- **Tidak ada relay multi-agen, API lokal, atau buka link otomatis.** Semua
  itu sengaja dimatikan di awal; nyalakan satu per satu kalau kamu butuh.

## Kebutuhan

- Akun Discord dan satu server + channel privat milikmu
- Aplikasi bot Discord (lihat `SETUP.md`)
- Muse dengan konektor Discord Bot (token lewat Secure Vault)
- Python 3.11+ di VM Muse (sudah tersedia)

## Mulai cepat

Lihat [`SETUP.md`](SETUP.md). Ringkasnya:

1. Buat aplikasi bot di Discord Developer Portal, matikan Public Bot, beri
   izin minimal: View Channel, Send Messages, Read Message History.
2. Undang bot ke server dan beri akses ke channel.
3. Isi `.env.example` menjadi `.env` (jangan pernah commit `.env`).
4. Sambungkan kredensial Discord Bot di Muse lewat Secure Vault (token lewat
   form aman, jangan pernah lewat chat).
5. Jalankan `videlio-poller.py`, pasang hook 5 detik dan cron backup 10 menit
   dari `prompts/`, lalu tes dengan tag bot di channel.

## Struktur

```
muse-to-discord--jukutadikmail/
├── videlio-poller.py      # poller REST: DM + channel tag-only, typing heartbeat
├── discord_bot.py         # helper Discord API: send / sendfile / download / typing
├── prompts/
│   ├── responder-cron.md  # prompt responder cron (backup, tiap 10 menit)
│   ├── responder-hook.md  # prompt + script hook (jalur cepat, tiap 5 detik)
│   └── token-watch-hook.md# prompt + script peringatan token 90%
├── .env.example
├── SETUP.md
└── LICENSE
```

## Biaya token

Poller dan hook adalah script biasa (Python/bash) — tidak memakai token LLM
sama sekali. Token LLM baru terpakai saat ada pesan masuk antrean dan worker
Muse bangun untuk menjawab. Cron backup tiap 10 menit adalah satu-satunya
biaya diam: 144 run/hari, bandingkan 1.440 run/hari kalau tiap 1 menit.

---

## English (short version)

**muse-to-discord--jukutadikmail** is a private bridge between Muse and Discord: your Muse
answers DMs from one allowed user, and answers in one group channel only when
tagged. It uses REST polling (every 2s) with a typing heartbeat, 1950-char
message splitting, anti-ping replies, 429 Retry-After + exponential backoff,
redacted logs, sequential two-bot replies with a `!ringkas` moderator summary,
and file upload/download up to 20 MB (larger files are sent as a link).

It does **not** auto-approve anything, never handles payments/logins/codes in
Discord, and does **not** use the Discord gateway from inside Muse — the
Secure Vault token surrogate is only swapped into HTTPS requests to
`discord.com`, not into the gateway websocket `Identify` frame, so gateway
login is rejected ("Improper token has been passed"). See `SETUP.md` for the
full setup.
