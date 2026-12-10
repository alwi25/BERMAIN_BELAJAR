#!/usr/bin/env python3
"""Wire 100MilionSeek keys into 9Router as ONE provider node.

Cara A: 1 providerNodes row + N providerConnections rows (1 key = 1 connection).
9Router UI only allows 1 connection per OpenAI Compatible node, but the
DB schema has no UNIQUE constraint on it, so extra connections inserted
here are load-balanced round-robin by 9Router.

Usage:
    python3 import-9router.py --db ~/.9router/db/data.sqlite --keys keys.txt
    python3 import-9router.py --db ~/.9router/db/data.sqlite --keys keys.txt --dry-run

keys.txt: 1 key per line, '#' comments ignored, blank lines ignored.
Keys are read from the file you supply on YOUR machine. They are never
hard-coded in this script.

Safety:
- Stop 9Router before running (so it doesn't write the DB concurrently).
- A timestamped backup <data.sqlite>.bak-YYYYMMDD-HHMMSS is made first.
- Re-running is safe: keys already present under this provider are skipped.
"""
import argparse
import json
import shutil
import sqlite3
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

PROVIDER_NAME = "100MilionSeek"
PROVIDER_TYPE = "openai-compatible"
PREFIX = "msk"
BASE_URL = "https://100milionseek.top/v1"
MODEL = "deepseek-v4.1-flash-free"
API_TYPE = "chat"


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def load_keys(path: Path) -> list[str]:
    keys: list[str] = []
    seen: set[str] = set()
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if line in seen:
            continue
        seen.add(line)
        keys.append(line)
    return keys


def ensure_node(conn: sqlite3.Connection, dry_run: bool) -> str:
    row = conn.execute(
        "SELECT id, data FROM providerNodes WHERE name = ?", (PROVIDER_NAME,)
    ).fetchone()
    if row:
        print(f"provider node sudah ada: {row[0]}")
        return row[0]
    node_id = f"{PROVIDER_TYPE}-{API_TYPE}-{uuid.uuid4()}"
    data = json.dumps({"prefix": PREFIX, "apiType": API_TYPE, "baseUrl": BASE_URL})
    ts = now_iso()
    print(f"buat provider node baru: {node_id}")
    if not dry_run:
        conn.execute(
            "INSERT INTO providerNodes (id, type, name, data, createdAt, updatedAt)"
            " VALUES (?,?,?,?,?,?)",
            (node_id, PROVIDER_TYPE, PROVIDER_NAME, data, ts, ts),
        )
    return node_id


def set_strategy(conn: sqlite3.Connection, dry_run: bool) -> None:
    """Try to set settings.providerStrategies round-robin for this prefix.

    The settings table layout varies by 9Router version, so this is
    best-effort: if the row isn't found, print a manual step instead
    of failing the whole import.
    """
    try:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
    except sqlite3.Error as e:
        print(f"[strategy] tidak bisa baca tabel settings ({e}) — set manual di dashboard: round-robin")
        return
    for key, value in rows:
        if "providerStrategies" not in str(key):
            continue
        try:
            strategies = json.loads(value) if isinstance(value, str) else value
        except Exception:
            continue
        if not isinstance(strategies, dict):
            continue
        strategies[PREFIX] = {"fallbackStrategy": "round-robin", "stickyRoundRobinLimit": 1}
        print(f"[strategy] update settings row {key!r} -> round-robin untuk prefix {PREFIX!r}")
        if not dry_run:
            conn.execute(
                "UPDATE settings SET value = ? WHERE key = ?",
                (json.dumps(strategies), key),
            )
        return
    print("[strategy] baris providerStrategies tidak ditemukan — set manual di dashboard: "
          f"Provider Strategies -> {PREFIX} -> fallbackStrategy round-robin, stickyRoundRobinLimit 1")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", required=True, help="path ke ~/.9router/db/data.sqlite")
    ap.add_argument("--keys", required=True, help="path ke keys.txt (1 key per baris)")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    db_path = Path(args.db).expanduser()
    keys_path = Path(args.keys).expanduser()
    if not db_path.exists():
        print(f"DB tidak ditemukan: {db_path} — pastikan 9Router sudah pernah jalan di mesin ini", file=sys.stderr)
        return 2
    if not keys_path.exists():
        print(f"keys.txt tidak ditemukan: {keys_path}", file=sys.stderr)
        return 2

    keys = load_keys(keys_path)
    if not keys:
        print("keys.txt kosong / tidak ada key yang bisa dibaca", file=sys.stderr)
        return 2
    print(f"key terbaca: {len(keys)} (unik)")

    if not args.dry_run:
        backup = db_path.with_name(
            f"{db_path.name}.bak-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
        )
        shutil.copy2(db_path, backup)
        print(f"backup DB: {backup}")

    conn = sqlite3.connect(db_path)
    try:
        existing = {
            json.loads(r[0]).get("apiKey")
            for r in conn.execute(
                "SELECT data FROM providerConnections WHERE provider IN "
                "(SELECT id FROM providerNodes WHERE name = ?)",
                (PROVIDER_NAME,),
            ).fetchall()
            if r[0]
        }
        # also guard against the same key under any other provider
        all_existing = set()
        for (raw,) in conn.execute("SELECT data FROM providerConnections").fetchall():
            try:
                all_existing.add(json.loads(raw).get("apiKey"))
            except Exception:
                pass

        node_id = ensure_node(conn, args.dry_run)

        max_prio = conn.execute(
            "SELECT COALESCE(MAX(priority), 0) FROM providerConnections WHERE provider = ?",
            (node_id,),
        ).fetchone()[0]
        priority = int(max_prio)
        ts = now_iso()
        added = skipped = 0
        for i, key in enumerate(keys, start=1):
            label = f"msk-{i:02d}"
            if key in existing or key in all_existing:
                print(f"  skip {label}: key sudah ada di DB")
                skipped += 1
                continue
            priority += 1
            data = json.dumps({
                "defaultModel": MODEL,
                "apiKey": key,
                "testStatus": "active",
                "providerSpecificData": {
                    "prefix": PREFIX,
                    "apiType": API_TYPE,
                    "baseUrl": BASE_URL,
                    "nodeName": PROVIDER_NAME,
                    "connectionProxyEnabled": False,
                    "connectionProxyUrl": "",
                    "connectionNoProxy": "",
                },
                "lastUsedAt": ts,
                "consecutiveUseCount": 0,
            })
            cid = str(uuid.uuid4())
            print(f"  + {label}: priority {priority}")
            if not args.dry_run:
                conn.execute(
                    "INSERT INTO providerConnections "
                    "(id, provider, authType, name, email, priority, isActive, data, createdAt, updatedAt)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (cid, node_id, "apikey", label, "", priority, 1, data, ts, ts),
                )
            added += 1

        set_strategy(conn, args.dry_run)
        if not args.dry_run:
            conn.commit()
        print(f"\nselesai: ditambah {added}, dilewati {skipped}, total key di file {len(keys)}")
        print(f"provider: {PROVIDER_NAME}  prefix: {PREFIX}  model: {PREFIX}/{MODEL}")
        print("ingat: restart 9Router, lalu cek dashboard — harus tampil N Connected.")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
