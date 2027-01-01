import io
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from fixture import assemble, source, bind, ROOT, PARENT
sys.path.insert(0, str(ROOT/"native"))
import ww_view as view

CHILD = "https://edge.example/mountain/"
HELLO = b'{"op":"ww.lapse.v1"}'


def packet(body):
    return struct.pack("=I", len(body))+body


class Host(unittest.TestCase):
    def test_framing(self):
        for case in (b"", b"\x00"*4, packet(b"{}")[:-1], packet(b"x"*385), packet(b"{"),
                     packet(b'{"op":"a","op":"b"}'), packet(b"\xff"), b"\xff"*4):
            with self.assertRaises((struct.error, ValueError)):
                view.receive(io.BytesIO(case))

    def test_exact_action(self):
        for key, href in view.DESTINATIONS.items():
            good = dict(key=key, href=href, nonce="fresh", op="play")
            self.assertEqual(view.authorize(good, "fresh"), key)
            for bad in (None, [], "play", {}, dict(good, url=href), dict(good, nonce="old"),
                        dict(good, key="road"), dict(good, key=[key]), dict(good, op="open"),
                        dict(good, href=href+"?"), dict(good, key=True)):
                with self.assertRaises(ValueError):
                    view.authorize(bad, "fresh")

    def test_identity_and_privilege(self):
        with self.assertRaises(ValueError):
            view.authenticate([view.ORIGIN])
        with patch.object(view, "ORIGIN", "chrome-extension://test/"), patch.object(os, "geteuid", return_value=0):
            with self.assertRaises(ValueError):
                view.authenticate([view.ORIGIN])

    def test_build_gates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base, reg = source(root)
            for invalid in (dict(reg, allowed_origins=[]), dict(reg, type="other"), dict(reg, name="*")):
                with self.assertRaises(ValueError):
                    bind.bind(base, invalid, base/"host", PARENT, CHILD, root/"out")
            for parent, child in ((PARENT+"?", CHILD), (PARENT, "file:///x"), (PARENT, CHILD+"?x")):
                with self.assertRaises(ValueError):
                    bind.bind(base, reg, base/"host", parent, child, root/"out")
            (base/"host").write_text("#!/usr/bin/python3\n")
            with self.assertRaises(ValueError):
                bind.bind(base, reg, base/"host", PARENT, CHILD, root/"out")

    def test_overlay_and_exclusive_session(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out, reg = assemble(root, CHILD)
            ext = json.loads((out/"extension/manifest.json").read_bytes())
            self.assertEqual(ext["version"], "0.6.0")
            self.assertEqual(ext["permissions"], ["nativeMessaging"])
            self.assertEqual([bind.identity(ext["key"])], reg["allowed_origins"])
            cmd = [reg["path"], reg["allowed_origins"][0]]
            legacy = subprocess.check_output(cmd, input=packet(b'{"op":"fixture"}'))
            self.assertEqual(view.receive(io.BytesIO(legacy)), {"legacy":True})
            for argv in (cmd[:1], cmd+["flag"], [cmd[0], cmd[1]+"other"]):
                self.assertFalse(subprocess.run(argv, input=packet(HELLO), capture_output=True).stdout)
            with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
                proc.stdin.write(packet(HELLO))
                proc.stdin.flush()
                nonce = view.receive(proc.stdout)["challenge"]
                self.assertEqual(len(nonce), 32)
                self.assertFalse(subprocess.run(cmd, input=packet(HELLO), capture_output=True).stdout)
                proc.stdin.write(packet(b"{}"))
                proc.stdin.flush()
                self.assertNotEqual(proc.wait(timeout=3), 0)
            reply = subprocess.run(cmd, input=packet(HELLO)+packet(b"[]"), capture_output=True)
            self.assertNotEqual(view.receive(io.BytesIO(reply.stdout))["challenge"], nonce)
            self.assertNotEqual(reply.returncode, 0)

    def test_fit(self):
        for w,h in ((1920,1080),(960,540),(800,600),(500,800)):
            width,height = view.fit(w,h,1920,995)
            self.assertTrue(width <= 1920 and height <= 995)
            self.assertAlmostEqual(width/height,w/h,delta=.003)
