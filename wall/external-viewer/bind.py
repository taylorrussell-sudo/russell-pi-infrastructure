"""Assemble a private overlay in a new empty staging directory. Never install."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
MARKER = "# WW-LAPSE: reviewed first raw frame"


def check(ok):
    if not ok:
        raise ValueError("Incompatible release. Stop for private review.")


def identity(key):
    digest = hashlib.sha256(base64.b64decode(key, validate=True)).hexdigest()[:32]
    return "chrome-extension://" + "".join(chr(97+int(c, 16)) for c in digest) + "/"


def bind(bundle, registration, approved_host, parent, child, out):
    """Only for a reviewed unpacked classic-worker layout. Relative staging paths."""
    manifest = json.loads((bundle/"manifest.json").read_bytes())
    origin = identity(manifest["key"])
    check(manifest["manifest_version"] == 3 and manifest["version"] == "0.5.0")
    check("nativeMessaging" in manifest["permissions"] and "externally_connectable" not in manifest)
    check(registration["allowed_origins"] == [origin] and registration["type"] == "stdio")
    check(re.fullmatch(r"[a-z0-9_]+(?:\.[a-z0-9_]+)*", registration["name"]))
    check(re.fullmatch(r"http://127\.0\.0\.1:8123/[a-zA-Z0-9_/-]+", parent))
    parsed = urlsplit(child)
    check(parsed.hostname and parsed.scheme in ("http", "https") and parsed.username is None)
    check(child == parsed.geturl() and not parsed.fragment and not parsed.query and parsed.path.startswith("/"))
    check(re.fullmatch(r"https?://[a-z0-9.-]+(:[0-9]+)?/[a-zA-Z0-9_./-]*", child))
    check(parsed.netloc != "127.0.0.1:8123")
    site = json.dumps(dict(parent=parent, child=child, host=registration["name"]))
    worker = manifest["background"]["service_worker"]
    check(manifest["background"].get("type", "classic") == "classic")
    groups = manifest["content_scripts"]
    check(all(group.get("world", "ISOLATED") == "ISOLATED" and
              group.get("run_at") == "document_start" and group["js"] for group in groups))
    check(any(group.get("all_frames") is True for group in groups))
    check(all("ww-content.js" not in group["js"] for group in groups))
    check(re.fullmatch(r"[A-Za-z0-9_-]+\.js", worker) and not (bundle/"ww-content.js").exists())
    # Check each native path and the registration privately before this offline build.
    # Python host must already authenticate the caller and retain exact payload bytes.
    source = approved_host.read_text()
    check(source.count(MARKER) == 1 and source.startswith("#!/usr/bin/python3"))
    indent = re.search(r"^( *)" + re.escape(MARKER) + "$", source, re.M)
    check(indent)
    hook = f'''if raw == b'{{"op":"ww.lapse.v1"}}':
    import os as _os, sys as _sys
    if _sys.argv[1:] != [{origin!r}] or _os.getuid() == 0 or _os.getuid() != _os.geteuid():
        _os._exit(1)
    _file = _os.path.join(_os.path.dirname(_os.path.realpath(__file__)), "ww_view.py")
    _env = {{k: _os.environ[k] for k in ("XDG_RUNTIME_DIR", "WAYLAND_DISPLAY", "DISPLAY",
            "XAUTHORITY", "LANG", "LC_ALL") if k in _os.environ}}
    _os.execve("/usr/bin/python3", ["python3", "-IB", _file, _sys.argv[1]], _env)'''
    source = source.replace(MARKER, hook.replace("\n", "\n"+indent[1]))
    compile(source, "host", "exec")
    manifest["version"] = "0.6.0"
    legacy = (bundle/worker).read_text()
    check(legacy.startswith(('"use strict";', "'use strict';")) or "use strict" not in legacy)
    directive = '"use strict";\n' if "use strict" in legacy else ""
    for group in groups:
        group["js"].insert(0, "ww-content.js")

    def script(name):
        text = (ROOT/"extension"/name).read_text()
        check(text.count('"__WW_SITE__"') == 1)
        return text.replace('"__WW_SITE__"', site)

    files = {
        "extension/manifest.json": json.dumps(manifest, indent=2)+"\n",
        "extension/ww-content.js": script("content.js"),
        "extension/"+worker: directive+script("worker.js")+"\n"+legacy,
        "native/host": source,
    }
    for name in ("ww_view.py", "ww_media.py", "ww_decode.py"):
        files["native/"+name] = (ROOT/"native"/name).read_text().replace("__WW_ORIGIN__", origin)
    out.mkdir(mode=0o700, exist_ok=False)
    for relative, text in files.items():
        target = out/relative
        target.parent.mkdir(mode=0o700, exist_ok=True)
        with target.open("x") as file:
            os.fchmod(file.fileno(), 0o700 if relative == "native/host" else 0o600)
            file.write(text)
