#!/usr/bin/env bash
# install-9router.sh — Install 9Router di VPS, sekali paste di Termius.
# Yang dilakukan: cek user, pasang Node 22 kalau belum ada / terlalu tua,
# install 9router (npm global), jalankan sekali sampai DB kebentuk, lalu verifikasi.
# TIDAK menyentuh API key apa pun. Kalau ada langkah gagal, script berhenti
# dan kasih tahu kenapa — jangan lanjut paksa, kirim hasilnya ke Muse.
#
# Cara pakai: copas SELURUH isi file ini ke terminal Termius, tekan Enter.
# (Baris #!/usr/bin/env bash di paling atas aman di-paste ke shell interaktif.)

set -u

SUDO=""
if [ "$(id -u)" -ne 0 ]; then
  if command -v sudo >/dev/null 2>&1; then
    SUDO="sudo"
  else
    echo "STOP: kamu bukan root dan sudo tidak ada. Login sebagai root, lalu jalankan lagi."
    exit 1
  fi
fi

echo "== user: $(whoami) =="

# --- Node 20+ wajib buat 9Router (CLI sekarang minta >= 20.18.1, Node 22 disarankan) ---
need_node=1
if command -v node >/dev/null 2>&1; then
  MAJOR="$(node -v | sed 's/^v//; s/\..*//')"
  if [ "$MAJOR" -ge 20 ] 2>/dev/null; then
    need_node=0
    echo "== node sudah ada: $(node -v) (npm $(npm -v)) =="
  else
    echo "== node ketemu tapi terlalu tua: $(node -v) — perlu 20+ =="
  fi
fi

if [ "$need_node" -eq 1 ]; then
  echo "== install Node 22 LTS =="
  if [ -f /etc/debian_version ]; then
    if ! command -v curl >/dev/null 2>&1; then
      $SUDO apt-get update -qq
      $SUDO apt-get install -y -qq curl ca-certificates
    fi
    curl -fsSL https://deb.nodesource.com/setup_22.x | $SUDO bash -
    $SUDO apt-get install -y -qq nodejs
  else
    echo "STOP: Node belum ada / terlalu tua, dan VPS ini bukan Debian/Ubuntu."
    echo "Pasang Node 22 manual dulu (https://nodejs.org), lalu jalankan script ini lagi."
    exit 1
  fi
  echo "== node sekarang: $(node -v) (npm $(npm -v)) =="
fi

# --- Install 9Router global ---
echo "== install 9router (npm global) =="
$SUDO npm install -g 9router || {
  echo "STOP: npm install -g 9router gagal. Lihat error di atas."
  exit 1
}
hash -r
ROUTER_BIN="$(command -v 9router || true)"
if [ -z "$ROUTER_BIN" ]; then
  for p in /usr/local/bin/9router "$HOME/.npm-global/bin/9router"; do
    [ -x "$p" ] && ROUTER_BIN="$p" && break
  done
fi
if [ -z "$ROUTER_BIN" ]; then
  echo "STOP: 9router ter-install tapi binary-nya tidak ketemu di PATH."
  echo "Coba: npm config get prefix — lalu cek <prefix>/bin/9router."
  exit 1
fi
echo "== 9router di: $ROUTER_BIN =="
"$ROUTER_BIN" --version 2>/dev/null || true

# --- Jalankan sekali, sampai DB kebentuk, lalu matikan ---
echo "== jalankan 9router sekali (biar DB kebentuk), maks ~90 detik =="
rm -f /tmp/9router-first-run.log
"$ROUTER_BIN" -p 20128 -H 0.0.0.0 -n -l --skip-update >/tmp/9router-first-run.log 2>&1 &
PID=$!
DB_OK=0
for i in $(seq 1 45); do
  if [ -f "$HOME/.9router/db/data.sqlite" ]; then DB_OK=1; break; fi
  sleep 2
done
kill "$PID" 2>/dev/null
wait "$PID" 2>/dev/null
sleep 1

echo ""
echo "===== HASIL — COPAS BLOK INI KE MUSE ====="
echo "user: $(whoami)"
echo "node: $(node -v) | npm: $(npm -v)"
echo "9router: $ROUTER_BIN"
if [ "$DB_OK" -eq 1 ]; then
  echo "DB: ADA — $(ls -la "$HOME/.9router/db/data.sqlite" | awk '{print $5" byte"}')"
else
  echo "DB: TIDAK ADA — kirim log ini ke Muse: tail -30 /tmp/9router-first-run.log"
fi
echo "=========================================="
if [ "$DB_OK" -eq 1 ]; then
  echo "Lanjut: kabarin Muse — langkah berikut auto-start + import 22 key (Cara A)."
else
  echo "DB belum kebentuk, jangan lanjut ke import dulu."
fi
