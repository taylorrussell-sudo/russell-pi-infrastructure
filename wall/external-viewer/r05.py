"""Offline r05 inspection and optional staging. Never writes to the installed files."""
import ast
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import warnings

# The public copy takes six independent hashes from a private JSON receipt.
PINS = None
GIFS = (
    "https://webcams.skiwhitewater.com/webcams/time-lapse/lodge.gif",
    "https://webcams.skiwhitewater.com/webcams/time-lapse/summit.gif",
    "https://webcams.skiwhitewater.com/webcams/time-lapse/raven.gif",
    "https://webcams.skiwhitewater.com/webcams/time-lapse/glory.gif",
    "https://webcams.skiwhitewater.com/webcams/time-lapse/weatherstick.gif",
)
KEYS = ("lodge", "summit", "raven", "glory", "weatherstick")
STILLS = {"https://webcams.skiwhitewater.com/webcams/"+k+"/current.jpg" for k in KEYS}
SCRIPTS = ("worker", "content1", "content2", "host")
ROLES = ("launcher", "manifest", *SCRIPTS)
LIMIT = 1024 * 1024


def require(ok):
    if not ok:
        raise ValueError("Unverified r05 input or unsupported rule")


def read(path):
    require(path.is_absolute() and path.resolve(strict=True) == path)
    require(path.parts[1] not in ("dev", "proc", "sys", "run"))
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and 0 < info.st_size <= LIMIT)
    require(info.st_uid == os.getuid() and not info.st_mode & 0o7022)
    fd = os.open(path, os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK | os.O_RDONLY)
    with os.fdopen(fd, "rb") as stream:
        require(os.path.samestat(info, os.fstat(fd)))
        data = stream.read(LIMIT+1)
    require(len(data) == info.st_size)
    return data, stat.S_IMODE(info.st_mode)


def baseline(pins, launcher, manifest, host):
    require(set(pins) == set(ROLES) and len(set(pins.values())) == len(ROLES))
    require(all(re.fullmatch("[0-9a-f]{64}", v) for v in pins.values()))
    files = {}

    def take(role, path):
        data, mode = read(path)
        digest = hashlib.sha256(data).hexdigest()
        if role == "content":
            role, = [k for k in ("content1","content2") if pins[k] == digest]
        require(role not in files and digest == pins[role])
        files[role] = data, mode

    take("launcher", launcher)
    take("manifest", manifest)
    take("host", host)
    require(files["host"][1] == 0o700)
    doc = json.loads(files["manifest"][0])
    require(doc["manifest_version"] == 3 and doc["version"] == "0.5.0"
            and "nativeMessaging" in doc["permissions"] and doc["key"])
    names = {doc["background"]["service_worker"]: "worker"}
    for group in doc["content_scripts"]:
        for name in group.get("js", []):
            require(names.setdefault(name, "content") == "content")
    require(len(names) == 3)
    for name, role in names.items():
        require(not Path(name).is_absolute() and ".." not in Path(name).parts)
        take(role, manifest.parent/name)
    return files


# Recognize only simple, named, all-literal HTTPS collections. No source execution.
JS = re.compile(r"(?m)^[ \t]*const[ \t]+[a-zA-Z_$][\w$]*[ \t]*=[ \t]*(?:new\s+Set\s*\(\s*)?\[")
PYTHON = re.compile(r"(?m)^[ \t]*[a-zA-Z_]\w*[ \t]*=[ \t]*[\[({]")
ENTRY = re.compile(r"""\s*(['"])(https://[a-zA-Z0-9._~:/?&=+%#-]+)\1\s*(,?)""")


def tables(role, source):
    if any(url in source for url in GIFS):
        return
    if role == "host":
        if not re.match(r"^#![^\n]*\bpython3\b", source):
            return
        ast.parse(source)
    pattern = PYTHON if role == "host" else JS
    for start in pattern.finditer(source):
        close = {"[":"]", "{":"}", "(":")"}[source[start.end()-1]]
        pos = start.end()
        values = []
        while item := ENTRY.match(source, pos):
            if not values:
                gap = source[pos:item.start(1)]
            last_quote = item.end(2)+1
            values.append(item[2])
            pos = item.end()
            if not item[3]:
                break
        if not re.match(r"\s*"+re.escape(close), source[pos:]) or not STILLS.issubset(values):
            continue
        if any(values.count(still) != 1 for still in STILLS):
            continue
        line = source.count("\n", 0, start.start()) + 1
        yield line, last_quote, gap


# Output is restricted to fixed labels and line numbers. A hit is a locator, not authority.
HINTS = {
    "camera": r"whitewater|webcams|weatherstick|current[.]jpg",
    "keys": r"lodge|summit|raven|glory|weatherstick",
    "image": r"jpe?g|[.]gif|time-lapse",
    "exact": r"\.has\(|\.includes\(|\bin\b.*(?:allow|url|site)|===.*https",
    "constructed": r"regexp|re\.(?:match|search|fullmatch|compile)|startswith|endswith|\.test\(",
    "parts": r"hostname|pathname|netloc|\.path\b|\.port\b|\.search\b|\.hash\b",
    "dialog": r"external-link-address|external-link-dialog|data-lapse",
    "query_or_fragment": r"\.(?:search|query|hash|fragment)\b",
    "parsed": r"new\s+URL\(|urlsplit|urlparse|\.href\b|\.trim\(|\.strip\(",
    "attribute": r"getattribute\(\s*['\"]href",
    "decision": r"not approved|allowlist|allowed|approved|denied",
    "gesture": r"istrusted|useractivation",
    "transport": r"sendnativemessage|connectnative|--guest|subprocess",
    "redirect": r"redirect|webrequest|declarativenetrequest",
}


def outline(lines, rows):
    # Only emit a fixed vocabulary of operations seen near a camera rule.
    # All literals, identifiers, comments and numbers are withheld.
    operations = re.compile(
        r"\b(?:if|elif|else|return|and|or|not|in|new|Set|URL|urlsplit|urlparse|"
        r"getAttribute|href|hostname|pathname|netloc|path|search|query|hash|fragment|"
        r"includes|has|test|match|fullmatch|startsWith|endsWith|startswith|endswith|"
        r"lower|trim|strip|split|join|map|format)\b|===|!==|==|!=|&&|\|\|")
    summary = {}
    for row in rows[:8]:
        for i in range(max(0,row-3), min(len(lines),row+2)):
            tokens = operations.findall(lines[i])
            if tokens:
                summary[i+1] = " ".join(tokens[:16])
    return summary


def report(files):
    result = {}
    for role in SCRIPTS:
        raw = files[role][0]
        try:
            source = raw.decode()
            require("\0" not in source)
            candidates = [line for line, _, _ in tables(role, source)]
        except (ValueError, SyntaxError):
            result[role] = {"manual_review": True}
            continue
        hits = {}
        lines = source.splitlines()
        for label, pattern in HINTS.items():
            rows = [i for i,s in enumerate(lines,1) if re.search(pattern,s,re.I)]
            if rows:
                hits[label] = rows[:20]
        result[role] = dict(table_lines=candidates, still_literals=sum(s in source for s in STILLS),
                            gif_literals=sum(s in source for s in GIFS), hints=hits,
                            nearby_ops=outline(lines, hits.get("camera", [])))
    return result


def patched(role, data, line):
    require(role in SCRIPTS)
    source = data.decode()
    (pos, gap), = [(offset, gap) for row, offset, gap in tables(role, source) if row == line]
    # Exactly one insertion. Preserve the complete original, including CRLF and final newline.
    addition = "".join("," + gap + json.dumps(url) for url in GIFS)
    result = source[:pos] + addition + source[pos:]
    if role == "host":
        ast.parse(result)
    return result.encode()


def stage(files, selections, out):
    require(selections)
    changes = {}
    for spec in selections:
        role, row = spec.split(":")
        require(role in SCRIPTS and role not in changes and re.fullmatch("[1-9][0-9]*", row))
        changes[role] = patched(role, files[role][0], int(row))
    out.mkdir(mode=0o700, exist_ok=False)
    for role, changed in changes.items():
        original, mode = files[role]
        for name, data in (("original",original),("candidate",changed)):
            path = out/(role+"."+name)
            with path.open("xb") as f:
                os.fchmod(f.fileno(),mode)
                f.write(data)
            require(read(path) == (data,mode))


def main(args):
    require(os.getuid() == os.geteuid() != 0)
    warnings.simplefilter("ignore")
    warnings.simplefilter("error", getpass.GetPassWarning)
    action, *args = args
    require((action == "inspect" and not args) or (action == "stage" and len(args) >= 2))
    ask = lambda label: Path(getpass.getpass(label+" (private absolute path): "))
    pins = PINS or json.loads(read(ask("Independent six-role JSON receipt"))[0])
    files = baseline(pins, ask("Launcher"), ask("Extension manifest"), ask("Registered host"))
    if action == "inspect":
        print(json.dumps(report(files), indent=2))
    else:
        stage(files, args[1:], Path(args[0]))
        print("Staged only. Review each private diff before any installation.")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (Exception, KeyboardInterrupt):
        print("Stop. Check the private inputs, approved fingerprints and exact table locations.")
        raise SystemExit(1)
