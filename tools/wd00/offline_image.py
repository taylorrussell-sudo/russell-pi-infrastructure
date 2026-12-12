"""Verify removable image recovery through an empty offline Docker engine."""
import json
import os
from pathlib import Path
import platform
import re
import tempfile
import time
import uuid

from artifacts import Refuse, disjoint, need
from host import Host
from images import import_archive
from removable import restore_image
from runtime_capture import comparable, inspect_source


def isolated_host(primary, socket, pid):
    path = Path(socket)
    need(not path.samefile(primary.socket), "Use a separate offline Docker socket.")
    process = Path("/proc") / str(pid)
    need((process / "comm").read_text().strip() == "dockerd"
         and not (process / "ns/net").samefile("/proc/self/ns/net"),
         "Use a disposable dockerd in a separate network namespace.")
    # Verify the specified PID owns this listening socket, not just another namespace.
    listeners = set()
    for line in (process / "net/unix").read_text().splitlines()[1:]:
        fields = line.split(maxsplit=7)
        if len(fields) == 8 and fields[-1] == str(path) and fields[3] == "00010000":
            listeners.add(f"socket:[{fields[6]}]")
    descriptors = set()
    for entry in (process / "fd").iterdir():
        try:
            descriptors.add(os.readlink(entry))
        except FileNotFoundError:
            pass
    need(bool(listeners.intersection(descriptors)), "The offline daemon does not own the selected socket.")
    links = json.loads(primary.run("nsenter", "--target", pid, "--net", "ip", "-j", "link", "show", timeout=20))
    need(len(links) == 1 and links[0]["ifname"] == "lo",
         "The disposable daemon namespace must contain only loopback.")
    offline = Host(path)
    fields = ("docker", "info", "--format", "{{.DockerRootDir}}")
    normal = Path(primary.run(*fields, timeout=20).decode().strip()).resolve()
    fresh = Path(offline.run(*fields, timeout=20).decode().strip()).resolve()
    need(disjoint(normal, fresh) and not offline.image_ids()
         and not offline.run("docker", "container", "ls", "--all", "--quiet", timeout=20).strip(),
         "The offline engine must use a separate empty image and container store.")
    return offline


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
                host.run("docker", "exec", identifier, "python3", "-c",
                         "import importlib,sys; [importlib.import_module(n) for n in sys.argv[1:]]",
                         *capture["smoke_imports"], timeout=60)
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


def qualify_image(transaction, socket, pid, key, timeout):
    transaction.phase("prepared")
    receipt = transaction.state["image_media"]
    need(platform.machine() == "aarch64" and os.sysconf("SC_PAGE_SIZE") == 16384,
         "Independent qualification requires native ARM64 and 16 KiB pages.")
    host = isolated_host(transaction.host, socket, pid)
    with tempfile.TemporaryDirectory(dir=transaction.run, prefix=".media-restore-") as directory:
        archive = restore_image(transaction.root, transaction.host, receipt, key, Path(directory))
        ids = import_archive(host, archive, receipt["image"]["pin"], clean=True)
        boot_smoke(host, ids[0], transaction.runtime_receipt(), timeout)
    proven = {**receipt, "offline": {"repository": receipt["repository"], "snapshot": receipt["snapshot"],
                                      "archive": receipt["image"]["sha256"], "image": ids[0],
                                      "native_pages": 16384, "frontend": True}}
    transaction.write(image_media=proven)
    return {"image": ids[0], "archive_bytes": receipt["image"]["bytes"], "offline": True}
