import http.client
import io
from pathlib import Path
import socket
import struct
import subprocess
import sys
import unittest
from unittest.mock import patch

from PIL import Image

NATIVE = Path(__file__).resolve().parents[1] / "native"
sys.path.insert(0, str(NATIVE))
import ww_media as media


def animation():
    output = io.BytesIO()
    a, b = (Image.new("RGB", (48, 32), c) for c in ("#dd8056", "#2e6e91"))
    a.save(output, "GIF", save_all=True, append_images=[b], loop=0, duration=160)
    return output.getvalue()


class Policy(unittest.TestCase):
    def test_addresses(self):
        for ip in ("127.0.0.1", "::1", "10.0.0.1", "0.0.0.0", "224.1.1.1",
                   "100.64.0.1", "fe80::2", "fd00::2", "::ffff:127.0.0.1",
                   "192.0.2.33", "169.254.169.254", "64:ff9b::a00:1", "2002:7f00:1::"):
            with self.subTest(ip=ip), self.assertRaises(ValueError):
                media.check_address(ip)
        with patch("socket.socket") as connect, patch("socket.getaddrinfo", return_value=[
                (2, 1, 6, "", ("8.8.8.8", 443)), (2, 1, 6, "", ("127.0.0.1", 443))]):
            with self.assertRaises(ValueError):
                media.Direct(media.HOST).connect()
            connect.assert_not_called()

    def test_gif(self):
        data = animation()
        self.assertEqual(media.inspect_gif(data), (48, 32, (160, 160)))
        for bad in (b"<html>", data[:80], data+b"<script>", data[:-1], data[:6]+b"\xff"*4+data[10:],
                    data.replace(b"\x10\x00", b"\x01\x00"), data.replace(b"NETSCAPE", b"FAKECODE"),
                    data.replace(b"\x21\xf9", b"\x21\x01"), data*60000):
            with self.assertRaises(ValueError):
                media.inspect_gif(bad)

    def test_independent_policy(self):
        with patch.object(media, "Direct") as connect:
            for key in ("road", "__proto__", None, "snowplot", "lodge", "summit"):
                with self.assertRaises(ValueError):
                    media.download(key, media.DESTINATIONS["lodge"] + ("" if key != "lodge" else "#"))
            connect.assert_not_called()

    def check_response(self, status=200, mime="image/gif", extra="", length=None):
        data = animation()
        raw = (f"HTTP/1.1 {status} Fixture\r\nContent-Type: {mime}\r\n"
               f"Content-Length: {len(data) if length is None else length}\r\n{extra}\r\n").encode()+data
        calls = []

        class Socket:
            def makefile(self, *args):
                return io.BytesIO(raw)

            def sendall(self, request):
                calls.append(request)

            def close(self):
                pass

        def connect(client):
            client.sock = Socket()

        with patch.object(media.Direct, "connect", connect):
            try:
                self.assertEqual(media.download("lodge", media.DESTINATIONS["lodge"]), data)
            finally:
                self.assertEqual(len(calls), 1)
                self.assertEqual(calls[0].split(b"\r\n")[0], b"GET /webcams/time-lapse/lodge.gif HTTP/1.1")
                for forbidden in (b"Authorization", b"Cookie", b"Referer", b"Origin", b"Range"):
                    self.assertNotIn(forbidden, calls[0])

    def test_response(self):
        self.check_response()
        for status in (204, 206, 300, 301, 302, 303, 307, 308, 401, 404, 407, 503):
            for destination in (*media.DESTINATIONS.values(), "/trap", "file:///x",
                                "https://other.example/", "http://127.0.0.1/"):
                with self.assertRaises(ValueError):
                    self.check_response(status, extra="Location: "+destination+"\r\n")
        for h in ("Location: /", "Content-Type: image/gif", "Content-Length: 4",
                  "Content-Disposition: attachment", "Content-Encoding: gzip",
                  "Refresh: 0", "Content-Range: bytes 0-1/2", "Transfer-Encoding: chunked",
                  "WWW-Authenticate: Basic", "Upgrade: websocket"):
            with self.subTest(h=h), self.assertRaises(ValueError):
                self.check_response(extra=h+"\r\n")
        for n in ("-1", 0, 8388609, "99,99", 99999):
            with self.assertRaises((ValueError, http.client.IncompleteRead)):
                self.check_response(length=n)
        for mime in ("image/png", "text/html", "image/gif; charset=utf-8", "application/octet-stream"):
            with self.assertRaises(ValueError):
                self.check_response(mime=mime)

    def test_confined_playback(self):
        import os
        data = animation()
        packet = struct.pack(">IHHH", len(data), 48, 32, 2) + data + b"+++"
        result = subprocess.run(["/usr/bin/python3", "-IB", NATIVE/"ww_decode.py", str(os.getpid())],
                                input=packet, capture_output=True, timeout=5)
        self.assertEqual(result.returncode, 0)
        frame = 48 * 32 * 3
        self.assertEqual(len(result.stdout), 3*frame)
        self.assertNotEqual(result.stdout[:frame], result.stdout[frame:2*frame])
        self.assertEqual(result.stdout[:frame], result.stdout[-frame:])


if __name__ == "__main__":
    unittest.main()
