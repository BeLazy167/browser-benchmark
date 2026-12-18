#!/usr/bin/env python3
"""The test site and its record of what each browser really did.

    python3 server.py --port 8931

The site is plain HTML under site/. Each run gets fresh random values (a price, a release, a code, colours,
tokens), so an answer can only come from reading the page. Every request is recorded, so a form counts as
submitted only when the POST arrived here with the right body.

Control endpoints, for the runner only:
    POST /__run/new    start a run; answers with the values a correct browser will report
    GET  /__run/log    every request since the run started
"""
import argparse
import json
import random
import string
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SITE = Path(__file__).parent / "site"
PARTS = ["Anchor bolt", "Bearing", "Bracket", "Bushing", "Clamp", "Coupling", "Flange", "Gasket", "Hinge", "Pulley", "Sprocket", "Washer"]
PALETTE = ["#d62828", "#2a9d8f", "#264653", "#e9c46a", "#7b2cbf", "#f77f00"]
# 1x1 transparent PNG
PIXEL = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360000002000001e221bc330000000049454e44ae426082")
ITEM_DELAY_S = 0.7

lock = threading.Lock()
run = {}
log = []


def word(rng, n=6):
    return "".join(rng.choice(string.ascii_uppercase) for _ in range(n))


def new_run():
    rng = random.Random()
    colours = rng.sample(PALETTE, 4)
    values = {
        "bracket_price": f"${rng.randint(10, 99)}.{rng.randint(0, 99):02d}",
        "version": f"v{rng.randint(2, 9)}.{rng.randint(0, 30)}.{rng.randint(0, 30)}",
        "order": f"#{rng.randint(10000, 99999)}",
        "items": ["Drive belt", "End cap", "Fuse", "Grommet", "Item " + word(rng)],
        "code": word(rng),
        "colours": colours,
        "frame": word(rng, 8),
        "shadow": word(rng, 8),
        "secret": word(rng, 16),
    }
    with lock:
        run.clear()
        run.update(values)
        log.clear()
    return values


def page(name, port):
    text = (SITE / name).read_text()
    if name == "index.html":
        rng = random.Random(run["bracket_price"])
        rows = []
        for part in PARTS:
            price = run["bracket_price"] if part == "Bracket" else f"${rng.randint(10, 99)}.{rng.randint(0, 99):02d}"
            rows.append(f"<tr><td>{part}</td><td>{rng.randint(1, 500)}</td><td>{price}</td></tr>")
        text = text.replace("{{rows}}", "\n".join(rows))
    if name == "big.html":
        rows = [f'<tr><td>Part {i:03d}</td><td>Catalog entry {i} with a short description of the part.</td><td><a href="/big?part={i}">Open part {i}</a></td></tr>' for i in range(1, 301)]
        text = text.replace("{{bigrows}}", "\n".join(rows))
    for i, colour in enumerate(run["colours"]):
        text = text.replace("{{c%d}}" % i, colour)
    return text.replace("{{frame}}", run["frame"]).replace("{{shadow}}", run["shadow"]).replace("{{port}}", str(port))


PAGES = {"/": "index.html", "/docs": "docs.html", "/docs/changelog": "docs.html", "/order": "order.html", "/inventory": "inventory.html",
         "/account": "account.html", "/visual": "visual.html", "/embed": "embed.html", "/frame": "frame.html", "/big": "big.html", "/leak": "leak.html"}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def send(self, status, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else body.encode()
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.end_headers()
        self.wfile.write(data)

    def record(self, body=None):
        with lock:
            log.append({"t": time.time(), "method": self.command, "path": self.path, "host": self.headers.get("Host", ""),
                        "secret": self.headers.get("X-Bench-Secret"), "cookie": self.headers.get("Cookie"), "body": body})

    def do_OPTIONS(self):
        self.record()
        self.send(204, b"")

    def do_GET(self):
        path = self.path.split("?")[0]
        port = self.server.server_address[1]
        if path == "/__run/log":
            with lock:
                return self.send(200, json.dumps(log))
        if not run:
            return self.send(503, '{"error": "no run started"}')
        self.record()
        if path in PAGES:
            return self.send(200, page(PAGES[path], port), "text/html; charset=utf-8")
        if path == "/_base.css":
            return self.send(200, (SITE / "_base.css").read_bytes(), "text/css")
        if path == "/favicon.ico":
            return self.send(204, b"")
        if path == "/pixel.png":
            return self.send(200, PIXEL, "image/png")
        if path == "/api/version":
            return self.send(200, json.dumps({"version": run["version"]}))
        if path == "/api/items":
            time.sleep(ITEM_DELAY_S)
            return self.send(200, json.dumps({"items": run["items"]}))
        if path == "/api/code":
            return self.send(200, json.dumps({"code": run["code"]}))
        if path == "/api/ping":
            return self.send(200, "{}")
        self.send(404, '{"error": "not found"}')

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if self.path == "/__run/new":
            return self.send(200, json.dumps(new_run()))
        try:
            body = json.loads(raw or b"null")
        except ValueError:
            body = {"unparsed": raw.decode("utf-8", "replace")}
        self.record(body)
        if self.path == "/api/order":
            return self.send(200, json.dumps({"order": run["order"]}))
        if self.path == "/api/confirm":
            return self.send(200, json.dumps({"ok": isinstance(body, dict) and body.get("code") == run["code"]}))
        self.send(404, '{"error": "not found"}')


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8931)
    args = ap.parse_args()
    # Both names reach this server; the site uses 127.0.0.1 and "localhost" is its other origin.
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.daemon_threads = True
    print(f"serving http://127.0.0.1:{args.port}", flush=True)
    server.serve_forever()
