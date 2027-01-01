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


# The owner's WW-12B.2b observations constrain the supported release. They
# locate the review, but do not prove that a list actually authorizes anything.
LINES = {"worker": 22, "content1": 35, "content2": 41, "host": 158}
EDIT = ("worker", "content1", "host")
WINDOWS = {"worker": (1, *range(8, 19)), "content1": (4, *range(16, 36)),
           "host": (13, *range(57, 61), *range(116, 121))}


def insert(source, pos):
    # A single insertion before the original separator or closing bracket.
    extra = "".join(", " + json.dumps(url) for url in GIFS)
    return (source[:pos] + extra + source[pos:]).encode()


def camera_values(values):
    return STILLS.issubset(values) and all(values.count(url) == 1 for url in STILLS)


def literal_collection(value):
    if (isinstance(value, ast.Call) and isinstance(value.func, ast.Name)
            and value.func.id in ("set", "frozenset", "list", "tuple")
            and len(value.args) == 1 and not value.keywords):
        value = value.args[0]
    if isinstance(value, (ast.Set, ast.List, ast.Tuple)):
        return value


def named(node, name):
    return isinstance(node, ast.Name) and node.id == name


def plain_parameter(function, value):
    return (isinstance(value, ast.Name) and len(function.args.args) == 1
            and function.args.args[0].arg == value.id
            and not any(named(n, value.id) and not isinstance(n.ctx, ast.Load)
                        for n in ast.walk(function)))


def message_field(value):
    # Accept only an unmodified message field, with an optional constant default.
    if isinstance(value, ast.Subscript) and isinstance(value.value, ast.Name):
        key = value.slice
    elif (isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute)
          and isinstance(value.func.value, ast.Name) and value.func.attr == "get"
          and not value.keywords and 1 <= len(value.args) <= 2
          and all(isinstance(n, ast.Constant) for n in value.args)):
        key = value.args[0]
    else:
        return False
    return isinstance(key, ast.Constant) and key.value in ("url", "href")


def deny_branch(node):
    # Require an early denial, never infer policy from an arbitrary call.
    if not isinstance(node, ast.If) or node.orelse:
        return False
    last = node.body[-1]
    return (isinstance(last, ast.Raise) or
            isinstance(last, ast.Return) and (last.value is None or
            isinstance(last.value, ast.Constant) and last.value.value in (False, None)))


def host_gate(source, facts):
    tree = ast.parse(source)
    parents = {child: n for n in ast.walk(tree) for child in ast.iter_child_nodes(n)}
    nodes = list(ast.walk(tree))
    collections = []
    for n in nodes:
        body = literal_collection(n)
        if body is not n:
            continue
        values = [e.value for e in body.elts if isinstance(e, ast.Constant)
                  and isinstance(e.value, str)]
        if camera_values(values):
            collections.append((body, values))
    facts["camera_collections"] = [n.lineno for n, _ in collections][:6]
    facts["membership"] = [n.lineno for n in nodes if isinstance(n, ast.Compare)
                           and any(isinstance(op, (ast.In, ast.NotIn)) for op in n.ops)][:16]
    (body, values), = collections
    require(len(values) == len(body.elts) and body.lineno <= 13 <= body.end_lineno)
    parent = parents[body]
    assignment = parents[parent] if isinstance(parent, ast.Call) else parent
    require(assignment in tree.body and isinstance(assignment, (ast.Assign, ast.AnnAssign))
            and literal_collection(assignment.value) is body)
    target, = assignment.targets if isinstance(assignment, ast.Assign) else [assignment.target]
    require(isinstance(target, ast.Name))
    ref, = [n for n in nodes if named(n, target.id) and n is not target]
    check = parents[ref]
    require(isinstance(check, ast.Compare) and check.comparators == [ref]
            and isinstance(check.ops[0], ast.In) and check.lineno in (58, 59))
    verdict = parents[check]
    if isinstance(verdict, ast.BoolOp) and isinstance(verdict.op, ast.Or):
        verdict = parents[verdict]
    if isinstance(verdict, ast.If):
        yes, = verdict.body
        require(verdict.test is check and isinstance(yes, ast.Return)
                and isinstance(yes.value, ast.Constant) and yes.value.value is True)
    else:
        require(isinstance(verdict, ast.Return))
    function = parents[verdict]
    require(isinstance(function, ast.FunctionDef) and function in tree.body
            and not function.decorator_list and plain_parameter(function, check.left))
    # The one policy consumer must reject a failed check at the observed decision.
    use, = [n for n in nodes if named(n, function.name)]
    call = parents[use]
    require(isinstance(call, ast.Call) and call.func is use and not call.keywords
            and call.lineno == 118)
    raw, = call.args
    neg = parents[call]
    require(isinstance(neg, ast.UnaryOp) and isinstance(neg.op, ast.Not))
    decision = parents[neg]
    if isinstance(decision, ast.BoolOp) and isinstance(decision.op, ast.Or):
        decision = parents[decision]
    require(deny_branch(decision))
    scope = parents[decision]
    if isinstance(raw, ast.Name):
        binding, = [n for n in ast.walk(scope) if named(n, raw.id) and isinstance(n.ctx, ast.Store)]
        origin = parents[binding]
        require(isinstance(origin, ast.Assign) and parents[origin] is scope
                and origin.lineno < decision.lineno and message_field(origin.value))
    else:
        require(message_field(raw))
    facts.update(table=assignment.lineno, gate=check.lineno, denial=decision.lineno)
    # AST columns count UTF-8 bytes. Insert after the final literal, retaining
    # comments, indentation, CRLF, Unicode and a possible trailing comma.
    last = body.elts[-1]
    lines = source.encode().split(b"\n")
    pos = sum(len(line)+1 for line in lines[:last.end_lineno-1]) + last.end_col_offset
    candidate = insert(source, len(source.encode()[:pos].decode()))
    body.elts.extend(ast.Constant(value=url) for url in GIFS)
    require(ast.dump(tree) == ast.dump(ast.parse(candidate.decode())))
    return candidate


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
