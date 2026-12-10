# Install 9Router + Cara A di VPS, dari HP via Termius

Pasangan dari `TERMIUS.md` (itu buat buka dashboard dari HP).
File ini buat install-nya sampai Hermes bisa pakai model
`msk/deepseek-v4.1-flash-free`.

Semua perintah di bawah diketik di terminal Termius yang sudah
connect ke VPS. Kalau satu perintah error, berhenti di situ dan
kirim screenshot error-nya ke Muse, jangan lanjut paksa.

## 0. Cek dulu: siapa kamu, apa sudah ada node/npm

```bash
whoami
node -v
npm -v
```

- `whoami` — ingat jawabannya (root / nama user). Ini menentukan
  `User=` di file `9router.service` dan lokasi `~/.9router`.
- Kalau `node` / `npm` tidak ketemu: di VPS Debian/Ubuntu,
  `sudo apt update && sudo apt install -y nodejs npm`, lalu cek
  lagi `node -v`. Kalau VPS kamu distro lain, sesuaikan cara
  install Node-nya.

## 1. Pindahin project ini ke VPS

### Cara 1 — GitHub (paling gampang dari HP) — SIAP, SUDAH DI-PUSH 2026-12-10

Folder ini sudah di-push ke `alwi25/BERMAIN_BELAJAR` di subfolder
`9router-100milionseek/`. Clone dari VPS:

```bash
git clone https://github.com/alwi25/BERMAIN_BELAJAR.git ~/BERMAIN_BELAJAR
cd ~/BERMAIN_BELAJAR/9router-100milionseek
```

Aman: file `keys.txt` TIDAK ada di repo (cuma `keys.txt.example`
berisi placeholder, dan `.gitignore` sudah menutup `keys.txt`).
Key asli cuma kamu yang pegang.

### Cara 2 — Paste langsung (kalau nggak mau lewat GitHub)

`import-9router.py` isinya ~8 KB — bisa di-paste ke Termius,
tapi panjang dan rawan kepotong di tengah. Cuma pakai ini kalau
Cara 1 tidak jadi.

## 2. Install 9Router, jalankan sekali (biar DB-nya kebentuk)

```bash
npm install -g 9router
9router -p 20128 -H 0.0.0.0 -n -l --skip-update
```

Tunggu sampai dashboard kebuka / log jalan, lalu stop pakai
`Ctrl+C`. Langkah ini penting: file database
`~/.9router/db/data.sqlite` baru ada setelah 9Router jalan
sekali. Import Cara A butuh file itu.

Cek DB-nya ada:

```bash
ls -la ~/.9router/db/data.sqlite
```

## 3. Biar 9Router auto-start (systemd)

File `9router.service` sudah ada di folder ini. Isi `User=`-nya
dengan jawaban `whoami` tadi (default di file: `root`), dan cek
dulu lokasi binary-nya:

```bash
which 9router
```

Kalau hasilnya bukan `/usr/local/bin/9router`, ubah baris
`ExecStart=` di `9router.service` ke hasil `which` itu sebelum
di-copy.

```bash
sudo cp 9router.service /etc/systemd/system/9router.service
sudo systemctl daemon-reload
sudo systemctl enable 9router
sudo systemctl start 9router
systemctl status 9router --no-pager | head -20
```

Kalau `status` bilang `active (running)`, lanjut. Kalau gagal,
cek log: `journalctl -u 9router -n 50 --no-pager`.

## 4. Isi keys.txt (22 key)

```bash
cd ~/BERMAIN_BELAJAR/9router-100milionseek
cp keys.txt.example keys.txt
nano keys.txt
```

Di `nano`: hapus baris contoh, paste 22 key kamu (1 key per
baris, dari chat yang sama dengan yang kamu kirim ke Muse).
Simpan: `Ctrl+O`, `Enter`, keluar: `Ctrl+X`.

Cek jumlahnya harus 22:

```bash
grep -c '^hms-' keys.txt
```

## 5. Import Cara A (9Router HARUS berhenti dulu)

```bash
systemctl stop 9router
python3 import-9router.py --db ~/.9router/db/data.sqlite --keys keys.txt
systemctl start 9router
```

Script ini backup DB dulu (`data.sqlite.bak-<waktu>`) dan aman
di-run ulang — key yang sudah ada dilewati, tidak duplikat.

## 6. Verifikasi

```bash
curl -s http://127.0.0.1:20128/v1/models | head -c 1000
```

Harusnya muncul `msk/deepseek-v4.1-flash-free`. Lalu cek di
dashboard (lewat port forwarding Termius, lihat `TERMIUS.md`):
provider `100MilionSeek` harus tampil **22 Connected**.

Chat test (pakai API key 9Router kamu dari dashboard, bukan
key MSK):

```bash
curl http://127.0.0.1:20128/v1/chat/completions \
  -H "Authorization: Bearer <KEY-9ROUTER-KAMU>" \
  -H "Content-Type: application/json" \
  -d '{"model":"msk/deepseek-v4.1-flash-free","messages":[{"role":"user","content":"hai"}],"stream":false}'
```

## 7. Arahkan Hermes ke 9Router

Di VPS yang sama, di `~/.hermes/config.yaml` tambah provider
9Router (`base_url: http://localhost:20128/v1`,
`api_mode: chat_completions`), lalu:

```bash
hermes config set model.provider 9router
hermes config set model.default msk/deepseek-v4.1-flash-free
```

## Kalau error

- `/v1/models` 200 tapi chat bilang `No active credentials`:
  biasanya routing prefix / model salah, bukan key-nya. Cek
  prefix `msk` dan nama model di dashboard.
- `data.sqlite` tidak ketemu: 9Router belum pernah jalan —
  balik ke langkah 2, jalankan sekali dulu.
- `systemctl` tidak ada / VPS bukan systemd: jalankan manual
  di `tmux` (lihat `TERMIUS.md` bagian bawah).
- Dashboard `123456` itu password default instalasi baru —
  ganti langsung di Settings setelah pertama kali login.
