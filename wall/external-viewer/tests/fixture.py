"""Disposable r05 interface double. Contains no installed code or identity."""
import base64
import hashlib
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
                                          run_at="document_start", js=["legacy.js","second.js"])])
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
    (base/"second.js").write_text("// Synthetic legacy helper")
    (base/"launcher").write_text("fixture")
    (base/"host").chmod(0o700)
    registration = dict(name=HOST, description="Synthetic", type="stdio",
                        path=str(base/"host"),
                        allowed_origins=[bind.identity(manifest["key"])])
    (base/(HOST+".json")).write_text(json.dumps(registration))
    paths = dict(zip(bind.ROLES, [base/name for name in
        ("launcher","manifest.json","worker.js","legacy.js","second.js","host",HOST+".json")]))
    return dict(paths={k:str(p) for k,p in paths.items()},
                sha256={k:hashlib.sha256(p.read_bytes()).hexdigest() for k,p in paths.items()},
                origin=registration["allowed_origins"][0], host_name=HOST,
                parent=PARENT, child="https://edge.example/mountain/")


def assemble(root, child):
    receipt = source(root)
    receipt["child"] = child
    base = root/"bundle"
    bind.bind(receipt,root/"stage")
    out = root/"stage/candidate"
    for name in ("legacy.js","second.js"):
        (out/"extension"/name).write_bytes((base/name).read_bytes())
    reg = json.loads((base/(HOST+".json")).read_bytes())
    # A test-only registration in the disposable profile points to the test stage.
    reg["path"] = str(out/"native/host")
    profile = root/"profile"
    (profile/"NativeMessagingHosts").mkdir(parents=True)
    (profile/"NativeMessagingHosts"/(HOST+".json")).write_text(json.dumps(reg))
    return out, reg
