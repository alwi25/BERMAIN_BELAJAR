# Buka Dashboard 9Router dari HP via Termius (Port Forwarding)

Kamu SSH ke VPS dari HP pakai Termius. 9Router jalan di VPS di
`127.0.0.1:20128`, Hermes juga di VPS yang sama. Dashboard itu
tidak bisa dibuka langsung dari browser HP — harus lewat SSH
tunnel (local port forwarding) di Termius.

Prinsipnya: port `20128` di HP kamu diteruskan lewat SSH ke
port `20128` di VPS. Di Termius: **Port Forwarding → Local →
local port `20128`, remote host `localhost`, remote port `20128`.**

## Langkah di Termius (Android)

1. Buka Termius, pastikan host VPS kamu sudah tersimpan dan
bisa connect (SSH port 22, user + password / key).
2. Buka host VPS itu → cari **Port Forwarding**.
- Kalau belum ada: tap **+ / Add Rule**.
3. Isi rule-nya persis begini:
- **Type: Local**
- **Local Port: 20128**
- **Remote Host: localhost** (atau `127.0.0.1` — artinya
localhost *dari sisi VPS*, bukan dari HP kamu)
- **Remote Port: 20128**
- Simpan.
4. Connect ke host VPS seperti biasa. Termius akan membuka
tunnel-nya bareng koneksi SSH itu.
5. **Biarkan Termius tetap jalan** (jangan di-swipe tutup).
Buka browser di HP (Chrome), ketik:
```
http://127.0.0.1:20128/dashboard
```
atau `http://localhost:20128/dashboard`
6. Login dashboard 9Router. Password default instalasi baru
adalah `123456` — **ganti langsung di Settings** setelah
pertama kali masuk.

Kenapa port-nya disamakan 20128 ↔ 20128? Banyak dashboard
bikin redirect / URL absolut yang mengandung port-nya sendiri,
jadi map port yang sama di kedua sisi lebih aman.

## Kalau tunnel putus / dashboard tidak kebuka

- **Cek 9Router jalan di VPS dulu, dari terminal Termius:**
```bash
ss -tlnp | grep 20128
curl -s http://127.0.0.1:20128/v1/models | head -c 500
```
Kalau curl di VPS keluar daftar model, berarti 9Router jalan,
yang bermasalah tunnel-nya, bukan 9Router-nya.
- **Termius di-background Android bisa dimatikan sistem.**
Di HP: Settings → Apps → Termius → Battery → jangan
dioptimasi / Unrestricted. Termius sendiri menyarankan
matikan battery optimization di Android supaya koneksi
panjang tidak dibunuh sistem.
- **Jangan pakai port lokal di bawah 1024** (misal 80 / 443).
Aplikasi HP tidak bisa bind port itu. 20128 sudah di atas
1024, aman.
- **Buka dashboard di tab yang sama selama tunnel aktif.**
Kalau Termius disconnect, tunnel ikut mati dan dashboard
tidak bisa dibuka lagi sampai reconnect.

## Biar 9Router + Hermes tidak mati saat Termius putus

Jalankan di dalam `tmux` di VPS, supaya sesi tetap hidup
walaupun SSH dari HP putus:
```bash
tmux new -s router
9router -p 20128 -H 0.0.0.0 -n -l --skip-update
# lepas sesi: Ctrl+B lalu D
# balik lagi: tmux attach -t router
```
Yang lebih bagus untuk jangka panjang: systemd service
`9router` dengan `Restart=always` (lihat README.md).

## Alternatif (tidak disarankan)

Buka port 20128 ke internet di firewall VPS lalu buka
`http://IP-VPS:20128/dashboard` dari HP. Ini bisa, tapi
dashboard kamu jadi terekspos ke publik. Tunnel Termius
lebih aman karena tidak ada port yang dibuka ke internet.
