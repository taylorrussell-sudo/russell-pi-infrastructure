"""Private, offline r05 reconciliation and staging. No application or installation."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
ROLES = ("launcher", "manifest", "worker", "content1", "content2", "host", "registration")
ADDED = ("ww_r05", "ww_view.py", "ww_media.py", "ww_decode.py")


def check(ok):
    if not ok:
        raise ValueError("Incompatible release. Stop for private review.")


def identity(key):
    digest = hashlib.sha256(base64.b64decode(key, validate=True)).hexdigest()[:32]
    return "chrome-extension://" + "".join(chr(97+int(c, 16)) for c in digest) + "/"


def unique(items):
    check(len(items) == len(dict(items)))
    return dict(items)


def read(path):
    check(path.is_absolute() and path.resolve(strict=True) == path)
    check(path.parts[1] not in ("dev","proc","sys","run"))
    info = path.lstat()
    check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and 0 < info.st_size <= 2**20)
    check(info.st_uid == os.getuid() and not info.st_mode & 0o7022)
    for directory in path.parents:
        entry = directory.lstat()
        # Allow the system sticky temp root above a private lab directory.
        check(entry.st_uid in (Path("/").stat().st_uid, os.getuid()) and
              (not entry.st_mode & 0o022 or directory == Path("/tmp") and entry.st_mode & stat.S_ISVTX))
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as file:
        check(os.path.samestat(info, os.fstat(fd)))
        data = file.read(2**20+1)
        check(len(data) == info.st_size)
    return data, stat.S_IMODE(info.st_mode)


def inspect(receipt):
    """The independent private receipt is the trust root, never generated here."""
    check(set(receipt) == {"paths","sha256","parent","child","host_name","origin"})
    check(set(receipt["paths"]) == set(receipt["sha256"]) == set(ROLES))
    paths = {k:Path(v) for k,v in receipt["paths"].items()}
    check(len(set(paths.values())) == len(paths))
    files, modes = {}, {}
    for role in ROLES:
        files[role], modes[role] = read(paths[role])
        check(hashlib.sha256(files[role]).hexdigest() == receipt["sha256"][role])
    check(modes["host"] == 0o700)
    reg = json.loads(files["registration"], object_pairs_hook=unique)
    manifest = json.loads(files["manifest"], object_pairs_hook=unique)
    origin = identity(manifest["key"])
    check(manifest["manifest_version"] == 3 and manifest["version"] == "0.5.0")
    check("nativeMessaging" in manifest["permissions"] and "externally_connectable" not in manifest)
    check(reg["allowed_origins"] == [origin] and reg["type"] == "stdio")
    check(reg["path"] == str(paths["host"]) and reg["name"] == receipt["host_name"])
    check(receipt["origin"] == origin and re.fullmatch(r"[a-z0-9_]+(?:\.[a-z0-9_]+)*", reg["name"]))
    check(paths["registration"].name == reg["name"]+".json")
    parent, child = receipt["parent"], receipt["child"]
    check(re.fullmatch(r"http://127\.0\.0\.1:8123/[a-zA-Z0-9_/-]+", parent))
    parsed = urlsplit(child)
    check(parsed.hostname and parsed.scheme in ("http", "https") and parsed.username is None)
    check(child == parsed.geturl() and not parsed.fragment and not parsed.query and parsed.path.startswith("/"))
    check(re.fullmatch(r"https?://[a-z0-9.-]+(:[0-9]+)?/[a-zA-Z0-9_./-]*", child))
    check(parsed.netloc != "127.0.0.1:8123")
    worker = manifest["background"]["service_worker"]
    check(manifest["background"].get("type", "classic") == "classic")
    groups = manifest["content_scripts"]
    check(all(group.get("world", "ISOLATED") == "ISOLATED" and
              group.get("run_at") == "document_start" and group["js"] for group in groups))
    check(any(group.get("all_frames") is True for group in groups))
    bundle = paths["manifest"].parent
    check(paths["manifest"].name == "manifest.json" and paths["worker"] == bundle/worker)
    scripts = {s for group in groups for s in group["js"]}
    check({bundle/s for s in scripts} == {paths["content1"], paths["content2"]})
    check(all(re.fullmatch(r"[A-Za-z0-9_-]+\.js", s) for s in scripts | {worker}))
    check(not os.path.lexists(bundle/"ww-content.js"))
    for name in ADDED:
        check(not os.path.lexists(paths["host"].parent/name))
    legacy = files["worker"].decode()
    check(legacy.startswith(('"use strict";', "'use strict';")) or "use strict" not in legacy)
    return manifest, files, modes


def bind(receipt, out):
    """Construct only from the exact bytes read and hashed above."""
    manifest, files, modes = inspect(receipt)
    worker = manifest["background"]["service_worker"]
    origin = receipt["origin"]
    site = json.dumps(dict(parent=receipt["parent"], child=receipt["child"], host=receipt["host_name"]))
    directive = b'"use strict";\n' if b"use strict" in files["worker"] else b""
    manifest["version"] = "0.6.0"
    for group in manifest["content_scripts"]:
        group["js"].insert(0, "ww-content.js")

    def script(name):
        text = (ROOT/"extension"/name).read_text()
        check(text.count('"__WW_SITE__"') == 1)
        return text.replace('"__WW_SITE__"', site).encode()

    overlay = {
        "extension/manifest.json": (json.dumps(manifest, indent=2)+"\n").encode(),
        "extension/ww-content.js": script("content.js"),
        "extension/"+worker: directive+script("worker.js")+b"\n"+files["worker"],
        "native/ww_r05": files["host"],
    }
    for name in ("dispatch.py", "ww_view.py", "ww_media.py", "ww_decode.py"):
        data = (ROOT/"native"/name).read_text().replace("__WW_ORIGIN__", origin)
        dest = "native/host" if name == "dispatch.py" else "native/"+name
        overlay[dest] = data.replace("__WW_LEGACY__", receipt["sha256"]["host"]).encode()
    restore = {"extension/manifest.json":"manifest", "extension/"+worker:"worker", "native/host":"host"}
    out.mkdir(mode=0o700, exist_ok=False)
    for prefix, members in (("candidate", overlay), ("rollback",{k:files[v] for k,v in restore.items()})):
        for relative, data in members.items():
            target = out/prefix/relative
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            mode = modes[restore[relative]] if relative in restore else (0o700 if relative=="native/ww_r05" else 0o600)
            with target.open("xb") as file:
                os.fchmod(file.fileno(), mode)
                file.write(data)
            check(target.read_bytes() == data and stat.S_IMODE(target.stat().st_mode) == mode)


if __name__ == "__main__":
    try:
        check(len(sys.argv) in (2,3) and os.getuid() == os.geteuid() != 0)
        config, mode = read(Path(sys.argv[1]))
        check(mode == 0o600)
        approved = json.loads(config, object_pairs_hook=unique)
        if len(sys.argv) == 2:
            inspect(approved)
            print("Pinned files and static layout match. Runtime qualification pending.")
        else:
            bind(approved, Path(sys.argv[2]))
            print("Staged privately. No installed changes.")
    except Exception:
        print("Stop. Private inputs, layout or staging failed verification.")
        raise SystemExit(1)
