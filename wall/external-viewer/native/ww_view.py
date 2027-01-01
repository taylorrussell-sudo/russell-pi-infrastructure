"""External Viewer 0.6.0. One native messaging port owns one top-level window."""
from contextlib import suppress
import fcntl
import json
import os
from pathlib import Path
import resource
import secrets
import signal
import struct
import subprocess
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from ww_media import CAMERAS, DESTINATIONS, download, inspect_gif, require

ORIGIN = "__WW_ORIGIN__"  # privately bound from the existing manifest key
VERSION = "0.6.0"
DEADLINE = 12
LIFETIME = 180


def unique(pairs):
    require(len(pairs) == len(dict(pairs)))
    return dict(pairs)


def read_exact(stream, count):
    data = bytearray()
    while len(data) < count:
        chunk = stream.read(count-len(data))
        require(chunk)
        data.extend(chunk)
    return bytes(data)


def receive(stream):
    length, = struct.unpack("=I", read_exact(stream, 4))
    require(0 < length <= 384)
    raw = read_exact(stream, length)
    return json.loads(raw.decode("ascii"), object_pairs_hook=unique)


def send(**message):
    body = json.dumps(message, separators=(",", ":")).encode("ascii")
    os.write(1, struct.pack("=I", len(body)) + body)


def authorize(request, nonce):
    require(type(request) is dict and set(request) == {"op", "nonce", "key", "href"})
    key = request["key"]
    require(request["op"] == "play" and request["nonce"] == nonce)
    require(type(key) is str and key in DESTINATIONS and request["href"] == DESTINATIONS[key])
    return key


def authenticate(args):
    require(os.getuid() == os.geteuid() != 0 and ORIGIN.startswith("chrome-extension://"))
    require(args == [ORIGIN])


def read_surface(stream, count):
    data = stream.read(count)
    require(len(data) == count)
    return data


def fit(w, h, box_w, box_h):
    factor = min(box_w / w, box_h / h)
    return max(1, int(w * factor)), max(1, int(h * factor))


class Window:
    def __init__(self, key):
        import gi
        gi.require_version("Gtk", "3.0")
        gi.require_version("Gdk", "3.0")
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import Gdk, GdkPixbuf, GLib, Gtk
        self.glib, self.pix = GLib, GdkPixbuf
        self.key = key
        self.decoder = None
        self.done = self.failed = self.started = self.playing = False
        self.next_frame = threading.Event()
        self.created = time.monotonic()
        self.last_tick = self.created
        self.window = win = Gtk.Window(title="Whitewater · Time-lapse")
        win.set_decorated(False)
        win.set_default_size(960, 540)
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        bar = Gtk.Box(spacing=18)
        bar.set_name("bar")
        brand = Gtk.Label(label="WHITEWATER")
        brand.set_name("brand")
        title = Gtk.Label(label=CAMERAS[key] + "  ·  Time-lapse")
        title.set_name("title")
        button = Gtk.Button.new_with_label("×   Close & return")
        button.get_accessible().set_name("Close & return")
        button.set_size_request(238, 62)
        button.connect("clicked", lambda *_: self.close())
        bar.pack_start(brand, False, False, 0)
        bar.pack_start(title, False, False, 0)
        bar.pack_end(button, False, False, 0)
        root.pack_start(bar, False, False, 0)
        self.stage = Gtk.Overlay()
        self.message = Gtk.Label(label="Opening time-lapse…")
        self.image = Gtk.Image()
        self.image.set_halign(Gtk.Align.CENTER)
        self.image.set_valign(Gtk.Align.CENTER)
        self.stage.add(self.message)
        self.stage.add_overlay(self.image)
        root.pack_start(self.stage, True, True, 0)
        win.add(root)
        css = Gtk.CssProvider()
        css.load_from_data(b"""
          window {background:#080f15; color:#ecf6f8; font: 22px Sans;}
          #bar {background:#10232e; padding:11px 22px; border-bottom:1px solid #314855;}
          #brand {color:#91dfd0; font:bold 16px Sans; letter-spacing:2px;}
          #title {font:bold 25px Sans;}
          button {background:#a3f0dc; color:#092b33; padding:0 15px; border:none;
                  box-shadow:none; border-radius:14px; font:bold 21px Sans; text-shadow:none;}
          button:focus {outline:3px solid #ffc778; outline-offset:4px;}
          button:active {background:#7ddbc4;}
        """)
        Gtk.StyleContext.add_provider_for_screen(win.get_screen(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        win.connect("delete-event", lambda *_: self.close())
        win.connect("key-press-event", lambda _, e: self.close() if e.keyval == Gdk.KEY_Escape else False)
        win.connect("notify::is-active", lambda *_: self.activity())
        win.connect("unmap", lambda *_: self.close())
        win.fullscreen()
        win.show_all()
        button.grab_focus()
        win.present()
        GLib.timeout_add(200, self.watch)
        # EOF, a second command or a malformed frame ends this one-use session.
        GLib.io_add_watch(0, GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, lambda *_: self.close())
        Gtk.main()

    def activity(self):
        if not self.window.is_active():
            if self.started:
                self.close()
        elif not self.started and not self.done:
            self.started = True
            send(state="opened")
            threading.Thread(target=self.load, daemon=True).start()

    def watch(self):
        now = time.monotonic()
        if now - self.last_tick > 3 or now - self.created > LIFETIME:
            self.close()
        self.last_tick = now
        if not self.started and now - self.created > 3:
            self.close("failed")
        if not self.playing and not self.failed and now - self.created > DEADLINE:
            self.error("The animation took too long. Try again later.")
        if self.playing and now > self.due:
            self.error()
        return not self.done

    def stop_decoder(self):
        self.next_frame.set()
        if self.decoder is not None:
            proc, self.decoder = self.decoder, None
            proc.kill()
            proc.wait(timeout=1)
            for stream in (proc.stdin, proc.stdout):
                with suppress(OSError):
                    stream.close()

    def close(self, state="closed"):
        if self.done:
            return True
        self.done = True
        try:
            self.stop_decoder()
            send(state=state)
        finally:
            # This process is disposable, including a possible blocked DNS/TLS thread.
            os._exit(0)

    def error(self, label="Animation unavailable. Try again later."):
        if not self.done and not self.failed:
            self.failed = True
            self.playing = False
            self.stop_decoder()
            self.image.clear()
            self.message.set_text(label)
        return False

    def load(self):
        try:
            data = download(self.key, DESTINATIONS[self.key])
            size = inspect_gif(data)
            self.glib.idle_add(self.start_decoder, data, size)
        except TimeoutError:
            self.glib.idle_add(self.error, "The animation took too long. Try again later.")
        except Exception:
            self.glib.idle_add(self.error)

    def start_decoder(self, data, size):
        if self.failed or self.done:
            return False
        try:
            self.decoder = subprocess.Popen(
                ["/usr/bin/python3", "-IB", str(HERE/"ww_decode.py"), str(os.getpid())],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                close_fds=True, cwd="/", env={"LANG": "C.UTF-8"})
            threading.Thread(target=self.render, args=(self.decoder, data, *size), daemon=True).start()
        except Exception:
            self.error()
        return False

    def render(self, proc, data, w, h, delays):
        try:
            proc.stdin.write(struct.pack(">IHHH", len(data), w, h, len(delays)))
            proc.stdin.write(data)
            del data
            i = 0
            while not (self.done or self.failed):
                proc.stdin.write(b"+")
                proc.stdin.flush()
                pixels = read_surface(proc.stdout, 3*w*h)
                self.glib.idle_add(self.show, pixels, w, h, delays[i])
                i = (i + 1) % len(delays)
                self.next_frame.wait()
                self.next_frame.clear()
        except Exception:
            self.glib.idle_add(self.error)

    def show(self, pixels, w, h, delay):
        if self.done or self.failed:
            return False
        try:
            rect = self.stage.get_allocation()
            target = fit(w, h, rect.width, rect.height)
            frame = self.pix.Pixbuf.new_from_bytes(
                self.glib.Bytes.new(pixels), self.pix.Colorspace.RGB, False, 8, w, h, w*3)
            self.image.set_from_pixbuf(frame.scale_simple(*target, self.pix.InterpType.BILINEAR))
            self.message.set_text("")
            self.playing = True
            self.due = time.monotonic() + delay/1000 + 3
            self.glib.timeout_add(delay, self.next_frame.set)
        except Exception:
            self.error()
        return False


def main():
    authenticate(sys.argv[1:])
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    signal.alarm(5)
    with open(__file__, "rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        nonce = secrets.token_hex(16)
        send(challenge=nonce)
        key = authorize(receive(sys.stdin.buffer.raw), nonce)
        signal.alarm(LIFETIME + 5)
        Window(key)


if __name__ == "__main__":
    try:
        main()
    except BaseException:
        os._exit(1)
