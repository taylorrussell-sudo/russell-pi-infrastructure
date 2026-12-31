"""Disposable loopback fixtures and Chromium group sampling. Run with -B."""
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock, Thread
import base64
import hashlib
import json
import time

import psutil

from scene import build, DELAY, FRAMES, SIZE

ROOT = Path(__file__).resolve().parent
KEYS = ("lodge", "summit", "raven", "glory", "weatherstick")
ROUTES = {"/view/"+key for key in KEYS}
GIFS = {"/webcams/time-lapse/"+key+".gif" for key in KEYS}
PEER_HASH = base64.b64encode(hashlib.sha256((ROOT/"peer.js").read_bytes()).digest()).decode()
STATIC = {"/peer.js": "text/javascript", "/ui.css": "text/css", "/policy.mjs": "text/javascript",
          "/ui.mjs": "text/javascript", "/suite.mjs": "text/javascript",
          "/phone.mjs": "text/javascript"}
ERRORS = {"/missing", "/bad", "/slow", "/denied", "/redirect",
          "/cross", "/other", "/html", "/trap"}
TICKS = ("/idle", "/playing", "/closed", "/end")
lock = Lock()
counts = Counter()
phases = {}


def snapshot():
    # No arguments, environment, profile names, URLs or page contents collected.
    cpu, rss = {}, 0
    for p in psutil.process_iter(["name"]):
        if p.info["name"] != "chromium":
            continue
        try:
            t = p.cpu_times()
            cpu[p.pid] = t.user + t.system
            rss += p.memory_info().rss
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return time.monotonic(), cpu, rss/2**20


def sample():
    while True:
        with lock:
            if phases:
                seq = phases[next(reversed(phases))]
                if len(seq) >= 240:  # Discard an abandoned run within about one minute.
                    phases.clear()
                else:
                    seq.append(snapshot())
        time.sleep(.25)


def summarize(seq):
    t0, t1 = seq[0][0], seq[-1][0]
    cpu = sum(max(0, b.get(pid, v)-v)
              for (_, a, _), (_, b, _) in zip(seq, seq[1:]) for pid, v in a.items())
    return dict(seconds=round(t1-t0, 2), samples=len(seq),
                cpu_pct_one_core=round(100*cpu/max(.001,t1-t0), 1),
                processes_end=len(seq[-1][1]), rss_end_mib=round(seq[-1][2], 1),
                rss_max_mib=round(max(s[2] for s in seq), 1))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, mime, body=b"", code=200, target=None):
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Content-Security-Policy",
                         f"default-src 'none'; script-src 'self' 'sha256-{PEER_HASH}'; style-src 'self' 'unsafe-inline'; "
                         "frame-src 'self'; frame-ancestors 'self'; img-src 'self' blob: data:; "
                         "connect-src 'self'; base-uri 'none'; form-action 'none'")
        if target:
            self.send_header("Location", target)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (ConnectionResetError, BrokenPipeError):
            pass

    def do_GET(self):
        host = self.headers.get("Host")
        wall = host == "127.0.0.1:" + str(self.server.server_port)
        guest = host == "localhost:" + str(self.server.server_port)
        path = self.path
        if not (wall or guest):
            return self.reply("text/plain", code=403)
        if path in STATIC:
            return self.reply(STATIC[path], (ROOT/path[1:]).read_bytes())
        if (wall and path in ("/", "/phone")) or (guest and path in ROUTES | {"/suite"}):
            return self.reply("text/html", (ROOT/"lab.html").read_bytes())
        if wall and path == "/still.jpg":
            return self.reply("image/jpeg", still)
        if wall and path == "/card.js":
            src = (ROOT.parents[1]/"wall/whitewater-access/frontend/russell-wall-whitewater.js").read_text()
            old = "https://webcams.skiwhitewater.com"
            expected = "54662b7d35a2e18126e2a3cafe29842f175707f3739ed3b2487170ac8da7f8d8"
            if hashlib.sha256(src.encode()).hexdigest() != expected or src.count(old) != 5:
                return self.reply("text/plain", code=409)
            # Local destination substitution only, never write the shipped card.
            src = src.replace(old, "http://localhost:" + str(self.server.server_port))
            return self.reply("text/javascript", src.encode())
        if guest and path in GIFS | ERRORS:
            unexpected = False  # Media header counts only.
            with lock:
                counts[path] += 1
                for name in ("Referer", "Cookie", "Authorization"):
                    if self.headers.get(name):
                        counts["unexpected_"+name] += 1
                        unexpected = True
            if unexpected:
                return self.reply("text/plain", code=403)
            if path == "/slow":
                time.sleep(1.2)
            if path in ("/redirect", "/cross", "/other"):
                location = {"/redirect":"/trap", "/other":"/webcams/time-lapse/raven.gif",
                            "/cross":f"http://127.0.0.1:{self.server.server_port}/trap"}[path]
                return self.reply("text/plain", code=302, target=location)
            if path == "/missing":
                return self.reply("text/plain", code=404)
            if path == "/denied":
                return self.reply("text/plain", code=503)
            if path == "/bad":
                return self.reply("image/gif", b"GIF89a")
            if path == "/html":
                return self.reply("text/html", b"<b>fixture</b>")
            return self.reply("image/gif", loop)
        if wall and path == "/trap":
            with lock:
                counts["/trap"] += 1
        if guest and path == "/counts":
            with lock:
                return self.reply("application/json", json.dumps(counts).encode())
        if guest and path in TICKS:
            with lock:
                if path == "/idle":
                    phases.clear()
                if path != TICKS[len(phases)]:
                    return self.reply("text/plain", code=409)
                if phases:
                    phases[next(reversed(phases))].append(snapshot())
                if path == "/end":
                    data = {name: summarize(seq) for name, seq in phases.items()}
                    print(json.dumps(data), flush=True)
                    phases.clear()
                    return self.reply("application/json", json.dumps(data).encode())
                phases[path] = [snapshot()]
            return self.reply("application/json", b"{}")
        return self.reply("text/plain", code=404)


if __name__ == "__main__":
    still, loop = build()
    print(dict(bytes=len(loop), size=SIZE, frames=FRAMES, delay_ms=DELAY))
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        port = server.server_port
        Thread(target=sample, daemon=True).start()
        print(f"Wall http://127.0.0.1:{port}/  Phone http://127.0.0.1:{port}/phone"
              f"  Tests http://localhost:{port}/suite", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
