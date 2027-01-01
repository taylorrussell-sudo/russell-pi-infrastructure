"""Offline end-to-end lab on an empty 1920x1080 X display. No debugger."""
from contextlib import ExitStack
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import signal
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
import time

import psutil

from driver import Display
from fixture import assemble, ROOT, PARENT

CLOUD = ROOT.parents[1]
OLD = "756b747485c983d31bb8a3849478f7b6c98cc1e5"
NEW = "e8d299a2ed29626ade4af596fc4df22264276cdb"
FROZEN = "966e746747bcafd9444a3fcba00998a34eca66d3"
CAMERAS = ("lodge", "summit", "raven", "glory", "weatherstick")
PATHS = ["/webcams/time-lapse/"+key+".gif" for key in CAMERAS]
LAB = "research/ww-12b-wall-timelapse/"
OUT = Path(os.environ["WW_EVIDENCE"]).resolve()
OUT.mkdir(exist_ok=True)
display = Display()


def frozen(path):
    return subprocess.check_output(["git", "-C", CLOUD, "show", FROZEN+":"+LAB+path])


def scene():
    fixture = {}
    exec(compile(frozen("scene.py"), "synthetic-scene", "exec"), fixture)
    return fixture["build"]()


def shot(name):
    image = display.grab()
    image.save(OUT/(name+".jpg"), quality=91, subsampling=0)


def wait(condition, seconds=5):
    start = time.monotonic()
    while not condition():
        if time.monotonic()-start > seconds:
            shot("failure")
            raise AssertionError("Fixture condition timed out")
        time.sleep(.06)


def mountain(rev):
    index = subprocess.check_output(["git", "-C", os.environ["MOUNTAIN"], "show",
                                     rev+":index.html"]).decode()
    assert index.count("const url = source.official;") == 1
    # No live service or provider. Preserve camera render, dialog and event code.
    index = index.replace("const url = source.official;", "const url = '/still.jpg';")
    index = index.replace("<body>", "<body data-live data-whitewater-webcams>", 1)
    index = index.replace("liveCameraMode ? roadCamera : 0", "0")
    assert "<body data-live data-whitewater-webcams>" in index
    assert "https://webcams.skiwhitewater.com/webcams" in index
    return index.replace("</body>", '''<script>
    (() => {
      const selectors = {
        enlargeGallery:"#gallery-frame [data-enlarge]",open:"#camlink a[data-lapse]", expand:"#camhero [data-enlarge]",
        enlarged:"#dialog-camera-links a[data-lapse]", close:"[data-close-camera]",
        plot:"[data-dialog-cam='4']", gallery:"[data-tab=webcams]",
        history:"#gallery-history a[data-lapse]", overview:"[data-tab=overview]",
        refresh:"#camlink [data-refresh-still]", next:"#camchips button:last-child",road:"[data-cam='5']",
        ...Object.fromEntries([0,1,2,3,4].map(i=>["chip"+i,"[data-cam='"+i+"']"])),
        last:"#gallery-chips button:last-child", still:"#camlink a:not([data-lapse])",
        cancel:"#external-link-close", current:"#camera-select",
        ...Object.fromEntries([0,1,2,3,4].map(i=>["cam"+i,"[data-gallery-cam='"+i+"']"]))
      };
      let last = "";
      setInterval(() => {
        const obs = {width:innerWidth,focus:document.activeElement?.dataset?.lapse ?? "-",
          fallback:document.getElementById("external-link-dialog").open,
          modal:document.getElementById("camera-dialog").open,
          scroll:document.getElementById("dashboard-scroll").scrollTop,
          selected:document.querySelector("#camlink")?.dataset?.camera};
        for (const [id, sel] of Object.entries(selectors)) {
          const a = document.querySelector(sel), r = a?.getBoundingClientRect();
          if (r?.width && r.height) obs[id]=[Math.floor(r.left+r.width/2),Math.floor(r.top+r.height/2)];
        }
        const value = JSON.stringify(obs);
        if (value !== last) fetch("/observe",{method:"POST",body:value});
        last=value;
      },90);
      // Synthetic actions have no authority.
      document.querySelector("#camlink a[data-lapse]")?.click();
      addEventListener("keydown",e=>{
        if (e.key === "j") document.querySelector("#camlink a[data-lapse]").setAttribute("href","https://camera.example/bad");
        if (e.key === "k") location.reload();
        if (e.key === "m") document.querySelector("#camlink a[data-lapse]").focus();
      });
    })();
    </script></body>''').encode()


class Peer(BaseHTTPRequestHandler):
    fault = ""
    obs = {}
    media = []
    traps = 0
    unexpected = 0
    mock = ""
    page = None

    def log_message(self, *args):
        pass

    def do_POST(self):
        assert self.path == "/observe"
        Peer.obs = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.send_response(204)
        self.end_headers()

    def do_GET(self):
        status, mime, body = 200, "text/html; charset=utf-8", b""
        if self.path == "/synthetic/mountain":
            body = ('''<!doctype html><meta charset="utf-8"><style>
            body{margin:0;background:#101f2b;color:#dbe7ec;font:18px system-ui}
            iframe{border:none;display:block;width:100%;height:1000px}
            footer{display:flex;justify-content:center;gap:45px;align-items:center;height:80px}
            b{color:#97eedb}</style><iframe src="'''+self.child+'''"></iframe>
            <div style="pointer-events:none;position:fixed;top:0;left:0;width:3px;height:3px;background:#67cda9"></div>
            <footer>Russell Wall &nbsp; / &nbsp; Synthetic lab &nbsp; · &nbsp; 1920 × 1080
            <b>Whitewater</b> &nbsp; External Viewer 0.6.0</footer>''').encode()
        elif self.path == "/mountain/":
            body = Peer.page
        elif self.path == "/still.jpg":
            mime, body = "image/jpeg", still
        elif self.path in PATHS:
            Peer.media.append(self.path)
            if any(k in self.headers for k in ("Cookie","Referer","Authorization","Origin")):
                Peer.unexpected += 1
            mime, body = "image/gif", loop
            if Peer.fault == "slow":
                time.sleep(4)
            if Peer.fault == "redirect":
                status, body = 302, b""
            if Peer.fault == "invalid":
                body = b"GIF89a" + bytes(100)
            if Peer.fault == "offline":
                return
        elif self.path == "/trap":
            Peer.traps += 1
        elif self.path == "/calendar":
            body = (ROOT/"tests/calendar.html").read_text().replace(
                "<title>", Peer.mock+"<title>").encode()
        elif self.path == "/phone":
            body = frozen("lab.html")
        elif self.path in ("/phone.mjs","/peer.js","/ui.mjs","/policy.mjs","/ui.css"):
            mime = "text/css" if self.path.endswith("css") else "text/javascript"
            body = frozen(self.path[1:])
            if self.path == "/peer.js":
                body += b"\naction.focus();"
            if self.path == "/phone.mjs":
                body = body.replace(b"document.body.append(card);", b"""document.body.append(card);
                  setInterval(()=>{if(card.offer?.dialog?.open)fetch("/observe",
                    {method:"POST",body:'{"offer":true}'})},200);""")
        elif self.path == "/card.js":
            mime = "text/javascript"
            card = (ROOT.parent/"whitewater-access/frontend/russell-wall-whitewater.js").read_bytes()
            assert hashlib.sha256(card).hexdigest() == "54662b7d35a2e18126e2a3cafe29842f175707f3739ed3b2487170ac8da7f8d8"
            body = card.replace(b"https://webcams.skiwhitewater.com", self.local.encode())
        else:
            status = 404
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        if status == 302:
            self.send_header("Location", self.local+"/trap")
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self' 'unsafe-inline'; "
                         "img-src 'self' data:; style-src 'self' 'unsafe-inline'; connect-src 'self'; "
                         "frame-src 'self' "+self.local+"; base-uri 'none'; form-action 'none'")
        self.end_headers()
        try:
            self.wfile.write(body)
        except OSError:
            pass


def start(stack, port):
    server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1",port), Peer))
    Thread(target=server.serve_forever, daemon=True).start()
    stack.callback(server.shutdown)
    return server.server_port


def chrome(root, url, extension=True):
    ext = root/"stage/candidate/extension"
    return subprocess.Popen(["/usr/lib/chromium/chromium", "--no-first-run", "--no-default-browser-check",
        "--disable-background-networking", "--disable-component-update", "--disable-sync",
        "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1", "--no-proxy-server",
        "--window-size=1920,1080","--window-position=0,0","--start-maximized",
        "--user-data-dir="+str(root/"profile"), *(["--load-extension="+str(ext),
        "--disable-extensions-except="+str(ext)] if extension else []), "--start-fullscreen", url],
        env=dict(os.environ, HOME=str(root)), start_new_session=True,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


OFFSET = (0,0)


def tap(control):
    wait(lambda: control in Peer.obs)
    x, y = Peer.obs[control]
    assert 0 < x < 1920 and 0 < y < 1000, (control, x, y)
    display.click(x+OFFSET[0], y+OFFSET[1])
    time.sleep(.18)


def stop(browser):
    if browser.poll() is None:
        browser.terminate()
        try:
            browser.wait(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(browser.pid, signal.SIGKILL)
            browser.wait()


def prepare(root, port):
    out, _ = assemble(root, Peer.child)
    # Replace the actual connect path with one fixed numeric loopback socket.
    # No runtime switch or override in the shipping client.
    path = out/"native/ww_media.py"
    src = path.read_text()
    begin, end = src.index("        # Resolve once."), src.index("def download(")
    path.write_text(src[:begin]+f'        self.sock = socket.create_connection(("127.0.0.1", {port}), timeout=2)\n\n\n'+src[end:])


def window_up():
    return display.grab().getpixel((1700,22))[:3] == (163,240,220)


def active():
    return window_up() and display.grab().getpixel((400,200))[2] > 60


def run(root):
    print("Starting isolated Chromium", flush=True)
    browser = chrome(root, PARENT)
    try:
        wait(lambda: "expand" in Peer.obs, 10)
        time.sleep(1)
        print(Peer.obs, flush=True)
        shot("01-preview")
        assert not Peer.media
        position = Peer.obs["scroll"]
        tap("open")
        wait(active)
        shot("browser-lodge")
        display.click(1750,42)
        wait(lambda: not window_up() and Peer.obs.get("focus") == "0")
        assert Peer.obs["scroll"] == position and not Peer.obs["fallback"]
        assert Peer.media == PATHS[:1]
        shot("06-return")
        tap("expand")
        tap("plot")
        wait(lambda: Peer.obs.get("modal"))
        shot("02-enlarged")
        tap("enlarged")
        wait(active)
        display.key("Escape")
        wait(lambda: not window_up() and Peer.obs.get("focus") == "4")
        assert Peer.obs["modal"] and Peer.media[-1] == PATHS[4]
        tap("close")
        tap("gallery")
        for i in range(5):
            tap("cam"+str(i))
            tap("history")
            wait(active)
            display.click(1750,42)
            wait(lambda: not window_up() and Peer.obs.get("focus") == str(i))
        assert Peer.media[2:] == PATHS
        tap("overview")
        display.key("j")
        tap("open")
        time.sleep(.3)
        shot("08-rejected")
        display.key("Escape")
        assert len(Peer.media) == 7
        Peer.page = mountain(NEW)
        Peer.obs = {}
        display.key("k")
        wait(lambda:"current" in Peer.obs)
        display.key("m")
        display.key("Return")
        wait(active)
        display.key("Escape")
        wait(lambda: not window_up())
        assert Peer.media[-1] == PATHS[0] and len(Peer.media) == 8
        print("Camera and focus checks passed",flush=True)
    finally:
        stop(browser)
    browser = chrome(root,Peer.local+"/calendar")
    try:
        time.sleep(3)
        display.key("Return")
        wait(lambda:Peer.obs.get("legacy"))
        shot("09-calendar")
        assert len(Peer.media) == 8
    finally:
        stop(browser)
    browser = chrome(root, Peer.local+"/phone")
    try:
        time.sleep(3)
        display.key("Tab")
        display.key("Return")
        time.sleep(1)
        shot("10-mobile")
        assert len(Peer.media) == 8
    finally:
        stop(browser)


if __name__ == "__main__":
    still, loop = scene()
    Peer.page = mountain(OLD)
    with ExitStack() as stack:
        root = Path(stack.enter_context(TemporaryDirectory()))
        port = start(stack, 0)
        Peer.local = f"http://127.0.0.1:{port}"
        Peer.child = Peer.local+"/mountain/"
        start(stack, 8123)
        prepare(root, port)
        run(root)
