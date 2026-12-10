#!/usr/bin/env python3
"""Local rotating proxy for 100MilionSeek -> 9Router (Cara B).

9Router sees ONE provider / ONE connection:
    baseUrl: http://127.0.0.1:3456/v1
    prefix:  msk
    model:   msk/deepseek-v4.1-flash-free

This proxy holds all keys and rotates them:
- round-robin per request
- on 401 / 403 / 429 / 5xx, retry the same request with the next key
- a key that returns 429 is cooled down for 60s

Stdlib only, no dependencies.

Usage:
    python3 proxy.py --keys keys.txt --port 3456
    python3 proxy.py --keys keys.txt --port 3456 --host 127.0.0.1

keys.txt: 1 key per line, '#' comments ignored.
Keys are read from the file you supply on YOUR machine.
"""
import argparse
import http.client
import json
import ssl
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

UPSTREAM = "https://100milionseek.top/v1"
HOP_BY_HOP = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "te", "trailer", "transfer-encoding", "upgrade", "host", "content-length",
}
RETRY_STATUS = {401, 403, 429, 500, 502, 503, 504}


def load_keys(path: Path) -> list[str]:
    keys: list[str] = []
    seen: set[str] = set()
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if line and line not in seen:
            seen.add(line)
            keys.append(line)
    return keys


class KeyPool:
    def __init__(self, keys: list[str]):
        self.keys = keys
        self.lock = threading.Lock()
        self.counter = 0
        self.cooldown_until: dict[str, float] = {}

    def next_order(self) -> list[str]:
        """Keys in round-robin order, cooled-down keys last."""
        with self.lock:
            start = self.counter % len(self.keys)
            self.counter += 1
            ordered = self.keys[start:] + self.keys[:start]
        now = time.time()
        fresh = [k for k in ordered if self.cooldown_until.get(k, 0) <= now]
        stale = [k for k in ordered if self.cooldown_until.get(k, 0) > now]
        return fresh + stale

    def cool_down(self, key: str, seconds: float = 60.0) -> None:
        with self.lock:
            self.cooldown_until[key] = time.time() + seconds


POOL: KeyPool | None = None
UPSTREAM_HOST = ""
UPSTREAM_PORT = 443
UPSTREAM_SCHEME = "https"
UPSTREAM_PATH = "/v1"


def set_upstream(url: str) -> None:
    global UPSTREAM_HOST, UPSTREAM_PORT, UPSTREAM_SCHEME, UPSTREAM_PATH
    parsed = urlparse(url)
    UPSTREAM_SCHEME = parsed.scheme or "https"
    UPSTREAM_HOST = parsed.hostname or ""
    UPSTREAM_PORT = parsed.port or (443 if UPSTREAM_SCHEME == "https" else 80)
    UPSTREAM_PATH = parsed.path.rstrip("/") or ""


def forward(method: str, path: str, body: bytes, headers: dict[str, str]):
    """Try keys in order. Returns (status, resp_headers, resp_body_or_stream).

    For streaming responses the body is returned as a generator that
    yields chunks; the caller must not retry after streaming started.
    """
    assert POOL is not None
    upstream_path = UPSTREAM_PATH + path
    last_status, last_headers, last_body = 502, {}, b"upstream unreachable"
    for key in POOL.next_order():
        if UPSTREAM_SCHEME == "https":
            conn = http.client.HTTPSConnection(
                UPSTREAM_HOST, UPSTREAM_PORT, timeout=120,
                context=ssl.create_default_context(),
            )
        else:
            conn = http.client.HTTPConnection(UPSTREAM_HOST, UPSTREAM_PORT, timeout=120)
        try:
            out_headers = {
                k: v for k, v in headers.items()
                if k.lower() not in HOP_BY_HOP
            }
            out_headers["Authorization"] = f"Bearer {key}"
            out_headers["Host"] = UPSTREAM_HOST
            if body:
                out_headers["Content-Length"] = str(len(body))
            conn.request(method, upstream_path, body=body or None, headers=out_headers)
            resp = conn.getresponse()
            status = resp.status
            resp_headers = {k: v for k, v in resp.getheaders()}
            if status in RETRY_STATUS:
                # read + discard so the connection can close cleanly
                try:
                    resp.read()
                except Exception:
                    pass
                if status == 429:
                    POOL.cool_down(key)
                last_status, last_headers, last_body = status, resp_headers, b""
                continue
            # success (or a non-retryable client error): stream it back
            is_stream = "text/event-stream" in resp_headers.get("Content-Type", "")
            if is_stream:
                def gen(r=resp, c=conn):
                    try:
                        while True:
                            chunk = r.read(8192)
                            if not chunk:
                                break
                            yield chunk
                    finally:
                        try:
                            c.close()
                        except Exception:
                            pass
                return status, resp_headers, gen()
            data = resp.read()
            conn.close()
            return status, resp_headers, data
        except Exception as e:  # network error -> try next key
            last_status, last_headers, last_body = 502, {}, str(e).encode()
            try:
                conn.close()
            except Exception:
                pass
            continue
    return last_status, last_headers, last_body


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # keep logs quiet, no keys in logs
        print(f"{self.client_address[0]} {self.command} {self.path}")

    def _handle(self, method: str):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        headers = {k: v for k, v in self.headers.items()}
        status, resp_headers, payload = forward(method, self.path, body, headers)
        self.send_response(status)
        for k, v in resp_headers.items():
            if k.lower() in HOP_BY_HOP or k.lower() == "content-length":
                continue
            self.send_header(k, v)
        if isinstance(payload, bytes):
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            if payload:
                self.wfile.write(payload)
        else:  # streaming generator
            self.end_headers()
            for chunk in payload:
                self.wfile.write(chunk)
                self.wfile.flush()

    do_GET = lambda s: s._handle("GET")
    do_POST = lambda s: s._handle("POST")
    do_PUT = lambda s: s._handle("PUT")
    do_PATCH = lambda s: s._handle("PATCH")
    do_DELETE = lambda s: s._handle("DELETE")


def main() -> int:
    global POOL
    ap = argparse.ArgumentParser()
    ap.add_argument("--keys", required=True)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=3456)
    ap.add_argument("--upstream", default=UPSTREAM)
    args = ap.parse_args()

    keys = load_keys(Path(args.keys).expanduser())
    if not keys:
        print("keys.txt kosong — isi dulu 1 key per baris")
        return 2
    set_upstream(args.upstream)
    POOL = KeyPool(keys)
    print(f"100MilionSeek rotating proxy: {len(keys)} key, upstream {args.upstream}")
    print(f"listen http://{args.host}:{args.port}/v1  -> 9Router baseUrl pakai ini")
    print("tekan Ctrl+C untuk berhenti")
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
