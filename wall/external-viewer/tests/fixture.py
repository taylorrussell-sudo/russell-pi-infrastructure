"""Disposable r05 interface double. Contains no installed code or identity."""
import base64
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import bind

PARENT = "http://127.0.0.1:8123/synthetic/mountain"
HOST = "example.viewer"
HOST_SOURCE = '''#!/usr/bin/python3 -IB
import struct, sys
length, = struct.unpack("=I", sys.stdin.buffer.read(4))
if 0 < length <= 384:
    raw = sys.stdin.buffer.read(length)
    if len(raw) != length:
        sys.exit(1)
    # WW-LAPSE: reviewed first raw frame
    if raw != b'{"op":"fixture"}':
        sys.exit(1)
    reply = b'{"legacy":true}'
    sys.stdout.buffer.write(struct.pack("=I",len(reply))+reply)
'''


def source(root):
    base = root/"bundle"
    base.mkdir()
    key = subprocess.check_output(["openssl", "genpkey", "-algorithm", "ED25519"])
    public = subprocess.check_output(["openssl", "pkey", "-pubout", "-outform", "der"], input=key)
    manifest = dict(name="Synthetic viewer", version="0.5.0", manifest_version=3,
                    key=base64.b64encode(public).decode(), permissions=["nativeMessaging"],
                    background={"service_worker":"worker.js"},
                    content_scripts=[dict(matches=["http://127.0.0.1/*"], all_frames=True,
                                          run_at="document_start", js=["legacy.js"])])
    (base/"manifest.json").write_text(json.dumps(manifest))
    (base/"worker.js").write_text("// Legacy worker stand-in\n")
    (base/"legacy.js").write_text("""
      addEventListener("click", e => {
        const a = e.target.closest("a[data-legacy]");
        if (!a || !e.isTrusted) return;
        e.preventDefault();
        document.querySelector("#passed").hidden = false;
      }, true);
    """)
    (base/"host").write_text(HOST_SOURCE)
    registration = dict(name=HOST, description="Synthetic", type="stdio",
                        path=str(root/"candidate/native/host"),
                        allowed_origins=[bind.identity(manifest["key"])])
    return base, registration


def assemble(root, child):
    base, reg = source(root)
    out = root/"candidate"
    bind.bind(base, reg, base/"host", PARENT, child, out)
    (out/"extension/legacy.js").write_bytes((base/"legacy.js").read_bytes())
    profile = root/"profile"
    (profile/"NativeMessagingHosts").mkdir(parents=True)
    (profile/"NativeMessagingHosts"/(HOST+".json")).write_text(json.dumps(reg))
    return out, reg
