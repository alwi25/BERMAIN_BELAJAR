# 100MilionSeek ke 9Router — 1 provider, 22 key rotasi

Provider: **100MilionSeek**
- Base URL: `https://100milionseek.top/v1`
- Model: `deepseek-v4.1-flash-free`
- Format: OpenAI-compatible (`/v1/chat/completions`, `/v1/models`)
- Prefix di 9Router: `msk`
- Model yang dipanggil dari tool: `msk/deepseek-v4.1-flash-free`

> 9Router tidak ada di mesin ini, jadi file ini tidak bisa langsung
> di-wire dari sini. Jalankan script di bawah di mesin tempat
> 9Router jalan (PC / VPS kamu), dengan 9Router berhenti dulu
> untuk cara A, atau 9Router jalan untuk cara B.

> **Jangan commit / share file `keys.txt`.** Key yang kamu kirim
> di chat TIDAK ditulis ke file manapun di project ini.
> Isi `keys.txt` sendiri di mesin kamu, dari daftar yang kamu punya.

## Isi keys.txt (di mesin kamu)

```bash
cp keys.txt.example keys.txt
# lalu isi keys.txt, 1 key per baris, boleh pakai komentar # email
# contoh format:
# hms-XXXX... # akun-1@example.com
```

Jumlah key yang kamu kirim: **22**.

## Cara A (direkomendasikan) — 1 provider node, 22 connection di SQLite

Ini yang paling sesuai permintaanmu: **1 provider, 1 base URL,
key ditumpuk, rotasi native 9Router**.

Kenapa perlu script, bukan dari UI? 9Router di UI cuma boleh
1 connection per node OpenAI Compatible — "Only one connection
is allowed for this OpenAI Compatible node". Batas itu cuma di UI,
skema DB-nya tidak ada UNIQUE constraint, jadi connection tambahan
bisa dimasukkan langsung ke SQLite, lalu 9Router me-round-robin
semuanya.

Struktur yang dipakai script:
- `providerNodes`: 1 baris, type `openai-compatible`, name `100MilionSeek`,
data `{"prefix": "msk", "apiType": "chat", "baseUrl": "https://100milionseek.top/v1"}`
- `providerConnections`: 22 baris, 1 key = 1 connection,
`authType='apikey'`, `priority` 1..22, `isActive=1`,
data JSON berisi `apiKey`, `defaultModel`,
dan `providerSpecificData` (prefix, baseUrl, apiType, nodeName).
Format data ini mengikuti template connection 9Router.
- `settings.providerStrategies`: script mencoba set
`{"msk": {"fallbackStrategy": "round-robin", "stickyRoundRobinLimit": 1}}`
mengikuti pola di panduan 9Router.
Kalau key settings itu tidak ada di DB kamu, script akan bilang
dan kamu bisa set manual di dashboard: Provider Strategies →
round-robin.

Langkah:
```bash
# 1. Stop 9Router dulu (penting, supaya DB tidak ketulis barengan)
# systemctl stop 9router # atau tutup 9Router di PC kamu

# 2. Backup otomatis dibuat script di samping data.sqlite
python3 import-9router.py --db ~/.9router/db/data.sqlite --keys keys.txt

# 3. Start lagi 9Router
# systemctl restart 9router

# 4. Cek di dashboard: provider 100MilionSeek harus tampil "22 Connected"
# Model: msk/deepseek-v4.1-flash-free
```

Script ini idempotent untuk node-nya: kalau node `100MilionSeek`
sudah ada, dia pakai node itu dan hanya menambah connection yang
key-nya belum ada. Jalankan ulang tidak akan menduplikasi key yang sama.

## Cara B (alternatif) — 1 connection, proxy lokal yang rotasi key

Kalau kamu mau benar-benar 1 connection di UI 9Router, pakai proxy
ini. Proxy yang pegang semua key dan me-rotasi-nya, 9Router cuma
lihat 1 endpoint lokal.

```bash
python3 proxy.py --keys keys.txt --port 3456
# lalu di dashboard 9Router, buat provider OpenAI Compatible:
# Name: 100MilionSeek
# Prefix: msk
# API type: chat
# Base URL: http://127.0.0.1:3456/v1
# API key: isi sembarang (proxy yang pakai key asli, header
# Authorization dari 9Router ditimpa proxy)
# Model: msk/deepseek-v4.1-flash-free
```

Proxy: stdlib Python saja, tanpa dependency.
- Round-robin per request.
- Kalau satu key kena 401 / 403 / 429 / 5xx, coba key berikutnya
di request yang sama, key yang kena 429 di-cooldown 60 detik.
- Meneruskan `/v1/chat/completions` (termasuk streaming SSE),
`/v1/models`, dan path `/v1/*` lainnya ke
`https://100milionseek.top/v1`.

Jalankan proxy di background di mesin yang sama dengan 9Router,
misal `nohup python3 proxy.py --keys keys.txt --port 3456 &`
atau systemd. Kalau proxy mati, provider ini ikut mati.

## Verifikasi

```bash
# lewat 9Router (cara A atau B):
curl http://localhost:20128/v1/models \
-H "Authorization: Bearer <KEY-9ROUTER-KAMU>"

# chat test:
curl http://localhost:20128/v1/chat/completions \
-H "Authorization: Bearer <KEY-9ROUTER-KAMU>" \
-H "Content-Type: application/json" \
-d '{"model":"msk/deepseek-v4.1-flash-free","messages":[{"role":"user","content":"hai"}],"stream":false}'
```

Kalau `/v1/models` 200 tapi chat bilang `No active credentials`,
itu biasanya prefix / model routing yang salah, bukan key-nya.

## File

- `README.md` — ini
- `9router-provider.json` — definisi provider (tanpa key)
- `import-9router.py` — cara A, SQLite
- `proxy.py` — cara B, proxy rotasi
- `keys.txt.example` — format keys.txt (placeholder, bukan key asli)
- `test_local.py` — test rotasi proxy + import ke DB palsu, pakai key dummy
