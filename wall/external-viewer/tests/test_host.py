import hashlib
import io
import shutil
import time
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
            receipt = source(root)
            for bad in (dict(receipt,origin="wrong"),dict(receipt,host_name="*"),
                        dict(receipt,parent=PARENT+"?"),dict(receipt,child="file:///x")):
                with self.assertRaises(ValueError):
                    bind.bind(bad, root/"out")
            for role in bind.ROLES:
                wrong = dict(receipt["sha256"])
                wrong[role] = "0"*64
                with self.assertRaises(ValueError):
                    bind.bind(dict(receipt,sha256=wrong), root/"out")
            reg = Path(receipt["paths"]["registration"])
            reg.write_text(json.dumps(dict(json.loads(reg.read_bytes()),allowed_origins=[])))
            receipt["sha256"]["registration"] = hashlib.sha256(reg.read_bytes()).hexdigest()
            with self.assertRaises(ValueError):
                bind.inspect(receipt)
            self.assertFalse((root/"out").exists())

    def test_pristine_stage_and_exact_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            receipt = source(root)
            base = root/"bundle"
            before = {p.name:(p.read_bytes(),p.stat().st_mode) for p in base.iterdir()}
            self.assertNotIn(b"WW-LAPSE",before["host"][0])
            for name in ("stage","again"):
                bind.bind(receipt,root/name)
            def inventory(directory):
                return {p.relative_to(directory):(p.read_bytes(),p.stat().st_mode)
                        for p in directory.rglob("*") if p.is_file()}
            self.assertEqual(inventory(root/"stage"), inventory(root/"again"))
            self.assertEqual((root/"stage/candidate/native/ww_r05").read_bytes(),before["host"][0])
            # Simulate the entire replacement and reversal in a disposable copy.
            live = root/"clean"
            shutil.copytree(base,live)
            for stage in ("candidate","rollback"):
                for p in (root/"stage"/stage).glob("*/*"):
                    shutil.copy2(p, live/p.name)
                if stage=="candidate":
                    self.assertEqual(json.loads((live/"manifest.json").read_bytes())["version"],"0.6.0")
                    for new in (*bind.ADDED,"ww-content.js"):
                        (live/new).unlink()
            after = {p.name:(p.read_bytes(),p.stat().st_mode) for p in live.iterdir()}
            self.assertEqual(before,after)
            self.assertEqual(subprocess.check_output([live/"host",receipt["origin"]],
                             input=packet(b'{"op":"fixture"}')),packet(b'{"legacy":true}'))

    def test_fragmented_legacy_and_tamper(self):
        with tempfile.TemporaryDirectory() as tmp:
            out,reg = assemble(Path(tmp),CHILD)
            cmd = [reg["path"],reg["allowed_origins"][0]]
            message = packet(b'{"op":"fixture"}')
            with subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
                proc.stdin.write(message[:2])
                proc.stdin.flush()
                time.sleep(.08)
                proc.stdin.write(message[2:])
                proc.stdin.flush()
                self.assertEqual(view.receive(proc.stdout),{"legacy":True})
            (out/"native/ww_r05").write_text("#!/usr/bin/python3\nprint(42)")
            result = subprocess.run(cmd,input=message,capture_output=True)
            self.assertEqual(result.stdout,b"")
            self.assertNotEqual(result.returncode,0)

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
