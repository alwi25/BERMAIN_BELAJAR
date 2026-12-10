#!/usr/bin/env python3
"""Local tests with DUMMY keys only — never put real keys in this file.

1. Proxy rotation end-to-end: fake upstream on 127.0.0.1:18081
   returns 429 for the first key and 200 for the second; proxy on
   127.0.0.1:18082 must retry with the next key and return 200.
   Second request must start from the next key (round-robin).
2. SQLite import: build a fake 9Router DB with the real schema,
   run import-9router.py against it with dummy keys, check
   1 provider node + N connections, re-run = no duplicates.

Run: python3 test_local.py
"""
import json
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).parent
DUMMY_KEYS = [f"hms-DUMMY{i:02d}" + "x" * 20 for i in range(1, 6)]


class FakeUpstream(BaseHTTPRequestHandler):
    seen: list[str] = []

    def log_message(self, *a):
        pass

    def do_GET(self):
        self._handle()

    def do_POST(self):
        self._handle()

    def _handle(self):
        auth = self.headers.get("Authorization", "")
        FakeUpstream.seen.append(auth)
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)
        if auth == f"Bearer {DUMMY_KEYS[0]}":
            body = json.dumps({"error": "rate limited"}).encode()
            self.send_response(429)
        else:
            body = json.dumps({"ok": True, "key": auth}).encode()
            self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def test_proxy(tmp: Path) -> None:
    keys_file = tmp / "keys.txt"
    keys_file.write_text("\n".join(DUMMY_KEYS) + "\n")
    upstream = ThreadingHTTPServer(("127.0.0.1", 18081), FakeUpstream)
    threading.Thread(target=upstream.serve_forever, daemon=True).start()

    proc = subprocess.Popen(
        [sys.executable, str(HERE / "proxy.py"), "--keys", str(keys_file),
         "--port", "18082", "--upstream", "http://127.0.0.1:18081/v1"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    try:
        # wait for proxy to listen (TCP only, so no request is consumed)
        import socket
        for _ in range(50):
            try:
                with socket.create_connection(("127.0.0.1", 18082), timeout=1):
                    break
            except Exception:
                time.sleep(0.1)
        # request 1: first key 429 -> retry with key 2 -> 200
        FakeUpstream.seen.clear()
        req = urllib.request.Request(
            "http://127.0.0.1:18082/v1/chat/completions",
            data=json.dumps({"model": "deepseek-v4.1-flash-free"}).encode(),
            headers={"Content-Type": "application/json"}, method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as r:
            data = json.loads(r.read())
        assert r.status == 200 and data["ok"], data
        assert FakeUpstream.seen[0] == f"Bearer {DUMMY_KEYS[0]}", FakeUpstream.seen
        assert FakeUpstream.seen[1] == f"Bearer {DUMMY_KEYS[1]}", FakeUpstream.seen
        # request 2: round-robin moves on (must NOT start again at key 1)
        FakeUpstream.seen.clear()
        with urllib.request.urlopen(req, timeout=5) as r:
            assert r.status == 200
        assert FakeUpstream.seen[0] == f"Bearer {DUMMY_KEYS[1]}", FakeUpstream.seen
        print("proxy rotation + 429 fallback + round-robin: OK")
    finally:
        proc.terminate()
        proc.wait(timeout=5)
        upstream.shutdown()


def make_fake_db(path: Path) -> None:
    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE TABLE providerNodes (id TEXT PRIMARY KEY, type TEXT, name TEXT,"
        " data TEXT, createdAt TEXT, updatedAt TEXT)"
    )
    conn.execute(
        "CREATE TABLE providerConnections (id TEXT PRIMARY KEY, provider TEXT,"
        " authType TEXT, name TEXT, email TEXT, priority INTEGER, isActive INTEGER,"
        " data TEXT, createdAt TEXT, updatedAt TEXT)"
    )
    conn.execute("CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT)")
    conn.execute(
        "INSERT INTO settings VALUES ('providerStrategies', ?)",
        (json.dumps({"opencode": {"fallbackStrategy": "round-robin"}}),),
    )
    conn.commit()
    conn.close()


def test_import(tmp: Path) -> None:
    db = tmp / "data.sqlite"
    make_fake_db(db)
    keys_file = tmp / "keys.txt"
    keys_file.write_text("\n".join(DUMMY_KEYS) + "\n# comment line\n\n")
    for run in (1, 2):
        r = subprocess.run(
            [sys.executable, str(HERE / "import-9router.py"),
             "--db", str(db), "--keys", str(keys_file)],
            capture_output=True, text=True,
        )
        assert r.returncode == 0, r.stdout + r.stderr
    conn = sqlite3.connect(db)
    nodes = conn.execute("SELECT id, type, name, data FROM providerNodes").fetchall()
    assert len(nodes) == 1, nodes
    assert nodes[0][2] == "100MilionSeek"
    assert json.loads(nodes[0][3])["baseUrl"] == "https://100milionseek.top/v1"
    conns = conn.execute(
        "SELECT name, priority, isActive, data FROM providerConnections ORDER BY priority"
    ).fetchall()
    assert len(conns) == len(DUMMY_KEYS), f"expected {len(DUMMY_KEYS)} connections, got {len(conns)}"
    assert [c[1] for c in conns] == list(range(1, len(DUMMY_KEYS) + 1))
    assert all(c[2] == 1 for c in conns)
    assert {json.loads(c[3])["apiKey"] for c in conns} == set(DUMMY_KEYS)
    assert all(json.loads(c[3])["defaultModel"] == "deepseek-v4.1-flash-free" for c in conns)
    strat = json.loads(
        conn.execute("SELECT value FROM settings WHERE key='providerStrategies'").fetchone()[0]
    )
    assert strat["msk"]["fallbackStrategy"] == "round-robin", strat
    conn.close()
    print(f"sqlite import: OK — 1 node, {len(conns)} connections, re-run tidak duplikat, strategy round-robin")


def main() -> int:
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        test_proxy(tmp)
        test_import(tmp)
    print("SEMUA TEST LOKAL LOLOS (key dummy saja)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
