"""Verify removable image recovery through an empty offline Docker engine."""
import os
from pathlib import Path
import platform
import re
import tempfile
import time
import uuid

from artifacts import Refuse, need
from lab import check_lab
from images import import_archive
from removable import restore_image
from runtime_capture import SMOKE_IMPORTS, comparable, inspect_source


def isolated_host(primary, socket):
    return check_lab(primary, socket, empty=True)


DEPENDENCY_CHECK = """
import importlib, sys
from authlib.jose import jwt
from mcp.types import JSONRPCRequest
from starlette.responses import JSONResponse
import uvicorn

for module in sys.argv[1:]:
    importlib.import_module(module)
secret = "synthetic-wd00-fixture-key-not-used-in-production"
token = jwt.encode({"alg": "HS256"}, {"sub": "wd00-fixture"}, secret)
assert jwt.decode(token, secret)["sub"] == "wd00-fixture"
message = JSONRPCRequest(jsonrpc="2.0", id=1, method="tools/list")
assert JSONResponse(message.model_dump(exclude_none=True)).status_code == 200
assert uvicorn.Config("fixture:app", host="127.0.0.1").host == "127.0.0.1"
"""


def boot_smoke(host, image, capture, timeout):
    name = "wd00-offline-" + uuid.uuid4().hex[:12]
    identifier = None
    try:
        output = host.run("docker", "run", "--detach", "--rm", "--name", name,
                          "--network", "none", "--pull", "never",
                          "--security-opt", "no-new-privileges", image, timeout=45)
        identifier = output.decode().strip()
        need(re.fullmatch(r"[0-9a-f]{64}", identifier), "Unexpected disposable container identity.")
        deadline = time.monotonic() + timeout
        request = ("import urllib.request; "
                   "r=urllib.request.urlopen('http://127.0.0.1:8123/',timeout=3); assert r.status == 200")
        while time.monotonic() < deadline:
            need(host.container(identifier)["State"]["Running"], "Offline Core exited before startup.")
            try:
                host.run("docker", "exec", identifier, "python3", "-c", request, timeout=5)
            except Refuse:
                time.sleep(1)
                continue
            if capture:
                host.run("docker", "exec", identifier, "python3", "-c", DEPENDENCY_CHECK,
                         *SMOKE_IMPORTS, timeout=60)
                _, packages = inspect_source(host, identifier, ())
                need(comparable(packages) == capture["packages"],
                     "Recovered Core has different installed Python distribution metadata.")
            return
        raise Refuse("Offline Core did not reach its local frontend in time.")
    finally:
        # Explicitly stop only this qualified disposable container, whose --rm also removes its volume.
        if identifier and re.fullmatch(r"[0-9a-f]{64}", identifier):
            try:
                host.stop(identifier, 15)
            except Refuse:
                if host.run("docker", "container", "ls", "--all", "--quiet", "--no-trunc",
                            "--filter", "name=^/" + name + "$", timeout=15).strip():
                    raise


def qualify_image(transaction, socket, key, timeout, *, media_timeout=1800, progress=None):
    transaction.phase("prepared")
    receipt = transaction.state["image_media"]
    need(platform.machine() == "aarch64" and os.sysconf("SC_PAGE_SIZE") == 16384,
         "Independent qualification requires native ARM64 and 16 KiB pages.")
    host = isolated_host(transaction.host, socket)
    capture = transaction.runtime_receipt()
    with tempfile.TemporaryDirectory(dir=transaction.run, prefix=".media-restore-") as directory:
        started = time.monotonic()
        archive = restore_image(transaction.root, transaction.host, receipt, key, Path(directory), timeout=media_timeout)
        if progress:
            progress(f"Exact encrypted USB restore took {time.monotonic() - started:.1f}s. Import and boot in the empty lab.")
        ids = import_archive(host, archive, receipt["image"]["pin"], clean=True)
        boot_smoke(host, ids[0], capture, timeout)
    proven = {**receipt, "offline": {"repository": receipt["repository"], "snapshot": receipt["snapshot"],
                                      "archive": receipt["image"]["sha256"], "image": ids[0],
                                      "native_pages": 16384, "frontend": True,
                                      "dependency_smoke": list(SMOKE_IMPORTS) if capture else []}}
    transaction.write(image_media=proven)
    return {"image": ids[0], "archive_bytes": receipt["image"]["bytes"], "offline": True}
