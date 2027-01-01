"""Offline r05 gate verification and private staging. No installed code is run."""
import ast
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tokenize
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
           "host": (12, 13, 14, *range(56, 62), *range(115, 121))}


ADDITION = "".join(", " + json.dumps(url) for url in GIFS).encode()


def insert(source, pos):
    # A single insertion before the original separator or closing bracket.
    return source[:pos].encode() + ADDITION + source[pos:].encode()


def camera_values(values):
    return STILLS.issubset(values) and all(values.count(url) == 1 for url in STILLS)


def verify_insertion(original, candidate):
    require(candidate.count(ADDITION) == 1 and candidate.replace(ADDITION, b"", 1) == original)
    require(all(candidate.count(url.encode()) == 1 for url in GIFS))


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
    return isinstance(key, ast.Constant) and key.value == "url"


def deny_branch(node):
    # Require an early denial, never infer policy from an arbitrary call.
    if not isinstance(node, ast.If) or node.orelse or len(node.body) != 1:
        return False
    last = node.body[-1]
    return (isinstance(last, ast.Raise) or
            isinstance(last, ast.Return) and (last.value is None or
            isinstance(last.value, ast.Constant) and last.value.value in (False, None)))


def validated_field(tree, check, parents, facts):
    """r05 rejects a bad one-field message before returning its exact URL."""
    condition = parents[check]
    denial = parents[condition]
    function = parents[denial]
    require(isinstance(function, ast.FunctionDef) and function in tree.body
            and function.lineno == 57 and not function.decorator_list)
    arg, = function.args.args
    message = arg.arg
    table = check.comparators[0].id
    expected = ast.parse(
        f"not isinstance({message}, dict) or set({message}) != {{'url'}} or "
        f"not isinstance({message}['url'], str) or {message}['url'] not in {table}",
        mode="eval").body
    require(ast.dump(condition) == ast.dump(expected))
    guard, result = function.body
    require(guard is denial and deny_branch(guard) and isinstance(guard.body[0], ast.Raise)
            and guard.body[0].lineno == 59 and isinstance(result, ast.Return)
            and result.lineno == 60 and isinstance(result.value, ast.Subscript)
            and ast.dump(result.value) == ast.dump(check.left))
    require(any(isinstance(n, ast.Call) and named(n.func, function.name) for n in ast.walk(tree)))

    # The later rejection checks the native caller, independently of the URL.
    entry, = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.lineno == 115]
    payload, caller, launch = entry.args.args
    setup, validate, dispatch = entry.body
    require(isinstance(setup, ast.Expr) and isinstance(setup.value, ast.Call)
            and deny_branch(validate) and isinstance(validate.body[0], ast.Raise)
            and validate.body[0].lineno == 118)
    test = validate.test
    require(isinstance(test, ast.Compare) and len(test.ops) == 1
            and isinstance(test.ops[0], ast.NotEq) and named(test.left, caller.arg)
            and isinstance(test.comparators[0], ast.Name) and test.comparators[0].id != caller.arg)
    require(isinstance(dispatch, ast.Return) and dispatch.lineno == 119
            and isinstance(dispatch.value, ast.Call) and not dispatch.value.keywords)
    data, guest = dispatch.value.args
    require(named(data, payload.arg) and named(guest, launch.arg))
    facts.update(gate=58, denial=59, validated_return=60, caller_denial=118)


def host_gate(source, facts, effective=None):
    tree = ast.parse(source)
    parents = {child: n for n in ast.walk(tree) for child in ast.iter_child_nodes(n)}
    nodes = list(ast.walk(tree))
    collections = []
    # A mapping may encode labels or privileges. Report its shape, never
    # synthesize values or treat it as a simple collection.
    facts["camera_mapping"] = any(
        isinstance(n, ast.Dict) and camera_values(
            [k.value for k in n.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)])
        for n in nodes)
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
    require(len(set(values)) == len(values) == len(body.elts) == (20 if effective else 19)
            and (not effective or set(values) == effective)
            and body.lineno <= 13 <= body.end_lineno
            and not facts["camera_mapping"])
    parent = parents[body]
    assignment = parents[parent] if isinstance(parent, ast.Call) else parent
    require(assignment in tree.body and isinstance(assignment, (ast.Assign, ast.AnnAssign))
            and literal_collection(assignment.value) is body)
    target, = assignment.targets if isinstance(assignment, ast.Assign) else [assignment.target]
    require(isinstance(target, ast.Name))
    require(not any(isinstance(n, ast.arg) and n.arg == target.id for n in nodes))
    if isinstance(parent, ast.Call):
        require(not any(named(n, parent.func.id) and isinstance(n.ctx, ast.Store)
                        or isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name == parent.func.id
                        for n in nodes))
    ref, = [n for n in nodes if named(n, target.id) and n is not target]
    check = parents[ref]
    facts["table_reference"] = ref.lineno
    require(isinstance(check, ast.Compare) and check.comparators == [ref])
    if isinstance(check.ops[0], ast.NotIn):
        require(check.lineno == 58 and assignment.lineno == 13 and isinstance(body, ast.List)
                and isinstance(parent, ast.Call) and named(parent.func, "frozenset"))
        validated_field(tree, check, parents, facts)
        facts["table"] = assignment.lineno
    else:
        positive_membership(check, parents, nodes, tree, assignment, facts)

    # AST columns count UTF-8 bytes. Insert after the final literal, retaining
    # comments, indentation, CRLF, Unicode and a possible trailing comma.
    last = body.elts[-1]
    lines = source.encode().split(b"\n")
    pos = sum(len(line)+1 for line in lines[:last.end_lineno-1]) + last.end_col_offset
    candidate = insert(source, len(source.encode()[:pos].decode()))
    body.elts.extend(ast.Constant(value=url) for url in GIFS)
    require(ast.dump(tree) == ast.dump(ast.parse(candidate.decode())))
    return candidate


def positive_membership(check, parents, nodes, tree, assignment, facts):
    require(isinstance(check.ops[0], ast.In) and check.lineno in (58, 59))
    test = check
    if isinstance(parents[test], ast.BoolOp) and isinstance(parents[test].op, ast.Or):
        test = parents[test]
    verdict = parents[test]
    if isinstance(verdict, ast.If):
        yes, = verdict.body
        require(verdict.test is test and isinstance(yes, ast.Return)
                and isinstance(yes.value, ast.Constant) and yes.value.value is True)
    else:
        require(isinstance(verdict, ast.Return))
    function = parents[verdict]
    require(isinstance(function, ast.FunctionDef) and function in tree.body
            and not function.decorator_list and plain_parameter(function, check.left))
    require(sum(isinstance(n, ast.FunctionDef) and n.name == function.name for n in nodes) == 1)
    # The one policy consumer must reject a failed check at the observed decision.
    use, = [n for n in nodes if named(n, function.name)]
    facts["consumer"] = use.lineno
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
    require(isinstance(raw, ast.Name))
    binding, = [n for n in ast.walk(scope) if named(n, raw.id) and isinstance(n.ctx, ast.Store)]
    origin = parents[binding]
    facts["input"] = origin.lineno
    require(isinstance(origin, ast.Assign) and parents[origin] is scope
            and origin.lineno < decision.lineno and message_field(origin.value))
    # A check used only for logging is insufficient. The same variable must
    # reach a later call in the same branch. The private reviewer confirms
    # the actual guest executable and its unchanged arguments.
    require(any(isinstance(n, ast.Call) and n.lineno > decision.end_lineno
                and any(named(arg, raw.id) for arg in ast.walk(n))
                for n in ast.walk(scope)))
    facts.update(table=assignment.lineno, gate=check.lineno, denial=decision.lineno)


# Narrow JS recognizer, not a general JS parser. Comments and quoted text
# cannot supply a declaration, a guard or a call. Reject ambiguous lexing.
TOKEN = re.compile(r"""
    (?P<skip>\s+|//[^\r\n]*|/\*[\s\S]*?\*/)
  | (?P<string>"(?:\\.|[^"\\\r\n])*"|'(?:\\.|[^'\\\r\n])*'|`(?:\\.|[^`\\])*`)
  | (?P<regex>/(?![*/])(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\[\n])+/[a-z]*)
  | (?P<name>[a-zA-Z_$][a-zA-Z0-9_$]*) | (?P<number>[0-9]+)
  | (?P<op>===|!==|==|!=|=>|\|\||&&|\?\.|\?\?|\+\+|--|[{}()\[\];:,.=!?+*%<>|&~-])
  | (?P<unknown>.)
""", re.X)
IDENT = re.compile(r"[a-zA-Z_$][a-zA-Z0-9_$]*")


def lex(source):
    row = 1
    for m in TOKEN.finditer(source):
        if m.lastgroup != "skip":
            yield row, m.group(), m.lastgroup, m.end()
        row += m.group().count("\n")


def structure(tokens):
    # Match delimiters and record enclosing scopes before each token.
    stack, pairs, scopes = [], {}, []
    for i, token in enumerate(tokens):
        require(len(stack) < 64)
        scopes.append(tuple(stack))
        if token in ("(", "[", "{"):
            stack.append(i)
        if token in (")", "]", "}"):
            require(stack)
            start = stack.pop()
            require(tokens[start] == {")": "(", "]": "[", "}": "{"}[token])
            pairs[start] = i
            pairs[i] = start
    require(not stack)
    return pairs, scopes


def worker_read(line, table, facts):
    """Only accept a secondary read whose result cannot change with the five additions."""
    # A literal membership probe must keep its answer. Never accept an alias,
    # size assertion, mutation, second dynamic policy or arbitrary method.
    if (len(line) == 10 and line[0] == "const" and line[2:7] == ("=", table, ".", "has", "(")
            and line[8:] == (")", ";") and line[7][0] in "'\"" and "\\" not in line[7]
            and line[7][1:-1] not in GIFS):
        facts["secondary"] = "fixed membership unchanged"
        return

    # A Set of origins/host names derived from the URL list stays identical.
    # Each GIF has the same scheme and authority as an existing still. A
    # sequence, count, full path or arbitrary callback would not be equivalent.
    require(line[:1] == ("const",) and line[2:6] == ("=", "new", "Set", "(")
            and line[-2:] == (")", ";"))
    inner = line[6:-2]
    prefix, = [p for p in (
        ("[", ".", ".", ".", table, "]", ".", "map", "("),
        ("Array", ".", "from", "(", table, ")", ".", "map", "("),
        ("Array", ".", "from", "(", table, ","),
    ) if inner[:len(p)] == p]
    callback = inner[len(prefix):]
    param, attr = callback[-5], callback[-2]
    require(IDENT.fullmatch(param) and attr in ("origin", "hostname", "host"))
    require(callback[:-9] in ((param,), ("(", param, ")"))
            and callback[-9:] == ("=>", "new", "URL", "(", param, ")", ".", attr, ")"))
    require(all(any(url.split("/")[:3] == still.split("/")[:3] for still in STILLS)
                for url in GIFS))
    facts["secondary"] = "unchanged " + attr + " set"


def dialog_gate(line, table, raw):
    # The UI reports availability first, then checks it again on trusted click.
    available, state, label, click = map(line, (16, 17, 18, 28))
    require(len(raw) == 3 and raw[1] == "." and IDENT.fullmatch(raw[0])
            and IDENT.fullmatch(raw[2]) and raw[2] != "href")
    flag = available[1]
    require(available == ("const", flag, "=", table, ".", "has", "(", *raw, ")", ";"))
    disabled, busy, dialog = state[:3], state[4], state[7:10]
    require(disabled[1] == dialog[1] == "." and IDENT.fullmatch(busy)
            and state == (*disabled, "=", busy, "||", "!", *dialog, "||", "!", flag, ";"))
    require(label[1] == "." and label[3:6] == ("=", flag, "?") and label[7] == ":")
    require(click[:8] == ("if", "(", "!", click[3], ".", "isTrusted", "||", "!")
            and click[8:13] == (*dialog, "||", "!")
            and click[14:18] == (".", "userActivation", ".", "isActive")
            and click[18:] == ("||", *disabled, "||", busy, "||", "!", table,
                               ".", "has", "(", *raw, ")", ")", "return", ";"))


def js_gate(role, source, facts, effective=None):
    rows, t, kinds, offsets = zip(*lex(source))
    require("unknown" not in kinds and not any(s.startswith("`") and "${" in s for s in t))
    require(all(i and t[i-1] in ("(", "=", ",", "return", "!", "||", "&&", ":")
                for i, kind in enumerate(kinds) if kind == "regex"))
    pairs, scopes = structure(t)

    def refs(name):
        return [i for i, token in enumerate(t) if token == name]

    def end_of_rejection(start):
        end = pairs[start] if t[start] == "{" else t.index(";", start) + 1
        body = t[start+1:end] if t[start] == "{" else t[start:end]
        require(not any(keyword in body for keyword in ("if", "else", "switch", "for", "while")))
        require(any(body[-len(tail):] == tail for tail in
                    (("return", ";"), ("return", "false", ";"), ("return",), ("return", "false"))))
        require("else" not in t[end:end+1] and "else" not in t[end+1:end+2])
        return end

    def rejecting_if(first, last):
        # A standalone negated term or one top-level OR alternative.
        require(t[first-1] == "!" and scopes[first] == scopes[last+1])
        parent = scopes[first][-1]
        end = pairs[parent]
        require(t[parent-1:parent+1] == ("if", "(")
                and t[parent-2] in (";", "{", "}")
                and (first-2 == parent or t[first-2] == "||")
                and (last+1 == end or t[last+1] == "||")
                and not any(t[i] in ("?", ",", "=") and scopes[i] == scopes[first]
                            for i in range(parent+1, end)))
        return parent-1, end_of_rejection(end+1)

    decl_line, first, last = (1, 8, 13) if role == "worker" else (4, 16, 28)
    decl, = [i for i in refs("const") if rows[i] == decl_line
             and t[i+2:i+7] == ("=", "new", "Set", "(", "[")]
    name = t[decl+1]
    close = pairs[decl+6]
    require(t[close+1] == ")" and IDENT.fullmatch(name)
            and (t[close+2] == ";" or rows[close+2] > rows[close+1]))
    literals = list(range(decl+7, close, 2))
    require(all(t[i] == "," for i in range(decl+8, close, 2)))
    require(all(kinds[i] == "string" and t[i][0] in "'\"" and t[i][1:].startswith("https://")
                and "\\" not in t[i] for i in literals))
    values = [t[i][1:-1] for i in literals]
    require(len(set(values)) == len(values) == 19 and camera_values(values))
    facts["table"] = decl_line
    uses = [i for i in refs(name) if i != decl+1]
    facts["table_references"] = [rows[i] for i in uses[:8]]
    paired = len(uses) == 2
    if paired:
        require(facts["table_references"] == ([3, 8] if role == "worker" else [16, 28]))

        def line(n):
            return tuple(token for row, token in zip(rows, t) if row == n)

        use = uses[1]
    else:
        use, = uses
    require(first <= rows[use] <= last and t[use+1:use+4] == (".", "has", "("))
    end = pairs[use+3]
    raw = t[use+4:end]
    facts["gate"] = rows[use]
    if paired and role == "worker":
        # The Set rejection sits inside the two-argument sender validator.
        guard, _ = rejecting_if(use, end)
        require(len(raw) == 3 and raw[1:] == (".", "url")
                and t[guard:guard+5] == ("if", "(", "!", raw[0], "||")
                and t[end+1:end+5] == (")", "return", "false", ";"))
        call = line(16)
        validator, sender = call[3], call[7]
        require(call[:10] == ("if", "(", "!", validator, "(", raw[0], ",", sender, ")", ")"))
        body = scopes[guard][-1]
        params = ("(", raw[0], ",", sender, ")")
        require(t[body] == "{" and (t[body-7:body] == ("function", validator, *params)
                or t[body-9:body] == ("const", validator, "=", *params, "=>")))
        definition, check = refs(validator)
        require(definition < guard and rows[check] == 16 and check > pairs[body])
        end = pairs[check+1]
    elif paired:
        dialog_gate(line, name, raw)
        facts["availability"] = 16
        check = use
    elif t[use-1] == "!":
        check = use
    else:
        # A pure positive membership return in a named helper. Require one
        # direct consumer that exits on false. Never infer meaning from names.
        require(len(raw) == 1 and IDENT.fullmatch(raw[0]))
        if t[use-1] == "(":
            require(t[use-2] == "if" and t[end+1] == ")")
            after = end+2
            if t[after] == "{":
                after += 1
            require(t[after:after+3] == ("return", "true", ";"))
        else:
            require(t[use-1] in ("return", "=>") and t[end+1] in (";", "||", "}"))
            require(t[use-1] != "return" or rows[use-1] == rows[use])
            if t[end+1] == "||":
                terminator = t.index(";", end)
                require(not any(t[i] in ("?", ",", "=") and scopes[i] == scopes[use]
                                for i in range(end+1, terminator)))
        # function policy(x) {...}, const policy = (x) => ... or x => ...
        definitions = []
        for i in refs(raw[0]):
            if not (close < i < use):
                continue
            if t[i-3] == "function" and t[i-1] == "(" and t[i+1:i+3] == (")", "{"):
                definitions.append((i-2, i+2))
            if t[i-4] == "const" and t[i-2:i] == ("=", "(") and t[i+1:i+3] == (")", "=>"):
                definitions.append((i-3, i+3))
            if t[i-3] == "const" and t[i-1] == "=" and t[i+1] == "=>":
                definitions.append((i-2, i+2))
        (definition, body), = definitions
        require(body == use or [i for i in scopes[use] if t[i] == "{"][-1] == body)
        require(not any(t[i+1] == "=" for i in refs(raw[0]) if body <= i < use))
        check, = [i for i in refs(t[definition]) if i != definition]
        facts["consumer"] = rows[check]
        require(check > end and t[check+1] == "(")
        end = pairs[check+1]
        raw = t[check+2:end]
    guard, rejected = rejecting_if(check, end)
    facts["denial"] = rows[guard]
    # Demand the same unmodified binding at the gate and message boundary.
    require(len(raw) in (1, 3) and IDENT.fullmatch(raw[0]))
    origin = raw
    if len(raw) == 1:
        binding, = [i for i in refs(raw[0]) if i < guard and t[i-1] == "const" and t[i+1] == "="]
        require(scopes[binding] == scopes[guard])
        origin = t[binding+2:t.index(";", binding)]
        facts["input"] = rows[binding]
    if role == "content1":
        require(paired or (len(origin) == 6 and IDENT.fullmatch(origin[0])
                and origin[1:4] == (".", "getAttribute", "(")
                and origin[4] in ('"href"', "'href'") and origin[5] == ")"))
        trusted, = refs("isTrusted")
        require(rows[trusted] == 28 and t[trusted-1] == ".")
        gesture, done = rejecting_if(trusted-2, trusted)
        require(scopes[gesture] == scopes[guard])
        rejected = max(rejected, done)
        facts["gesture"] = rows[trusted]
        method = "sendMessage"
    else:
        require(len(origin) == 3 and IDENT.fullmatch(origin[0]) and origin[1:] == (".", "url"))
        method = "sendNativeMessage"
    send, = refs(method)
    require(send > rejected and scopes[send] == scopes[guard]
            and t[send-4:send] == ("chrome", ".", "runtime", ".") and t[send+1] == "(")
    require(role != "worker" or rows[send] == 17)
    require(role != "content1" or not paired or rows[send] == 30)
    # Require a literal message argument with one unambiguous URL field.
    start = send+2 if role == "content1" else send+4
    require(t[start] == "{" and (role == "content1" or t[start-1] == ","))
    keys = [i for i in range(start+1, pairs[start]) if t[i-1] in ("{", ",")
            and scopes[i][-1] == start]
    require(all(IDENT.fullmatch(t[i]) and t[i+1] in (":", ",", "}") for i in keys))
    fields = [i for i in keys if t[i] == "url"]
    if paired:
        require(len(keys) == (1 if role == "worker" else 2))
    field, = fields
    if t[field+1] == ":":
        require(t[field+2:field+2+len(raw)] == raw and t[field+2+len(raw)] in ("}", ","))
    else:
        require(raw == (t[field],) and t[field+1] in ("}", ","))
    facts["send"] = rows[send]
    if paired and role == "worker":
        facts["secondary"] = "unverified"
        if line(3)[:3] == (name, ".", "add"):
            # Only the verified, top-level constant declaration immediately
            # followed by its single insertion. Never evaluate JavaScript.
            declaration = line(2)
            require(effective is not None and not effective and len(declaration) == 5)
            _, arg, _, q, _ = declaration
            require(declaration == ("const", arg, "=", q, ";") and IDENT.fullmatch(arg)
                    and arg != name and line(3) == (name, ".", "add", "(", arg, ")", ";"))
            require(not scopes[uses[0]] and len(q) > 2 and q[0] in ("'", '"') and q[-1] == q[0])
            extra = q[1:-1]
            require(re.fullmatch(r"https://[A-Za-z0-9.-]+(?:[/?#][A-Za-z0-9._~:/?&=+%#,@!$()*;-]*)?", extra)
                    and extra not in values and extra not in GIFS)
            effective.update(values + [extra])
            facts["secondary"] = "fixed HTTPS addition, pending native comparison"
        else:
            worker_read(line(3), name, facts)
    return insert(source, offsets[literals[-1]])


# Sanitized extraction only for blocked roles. Never print source, literal
# values, local names, exception text, file paths or digests.
WORDS = frozenset("""
if elif else return raise in not or and def try except True False None set frozenset
list tuple dict get strip lower urlsplit urlparse function const var let new Set has
includes URL getAttribute href url isTrusted trim toLowerCase sendMessage sendNativeMessage
true false null size add delete clear forEach from Array map origin hostname host values keys entries
""".split())
OPERATORS = frozenset("""
( ) [ ] { } ; , : . = ! ? + - * % < > | & ~ === !== == != => || && ?. ??
""".split())


def outline(role, source, focus=None):
    names, result = {}, {}
    rows = focus or WINDOWS[role]
    if role == "host":
        stream = tokenize.generate_tokens(io.StringIO(source).readline)
        tokens = ((tok.start[0], tok.string,
                   {tokenize.NAME:"name", tokenize.OP:"op"}.get(tok.type, "literal"))
                  for tok in stream if tok.type in
                  (tokenize.NAME, tokenize.OP, tokenize.STRING, tokenize.NUMBER))
    else:
        tokens = ((line, text, kind) for line, text, kind, _ in lex(source))
    for line, text, kind in tokens:
        if line not in rows:
            continue
        if kind == "name":
            tag = text if text in WORDS else names.setdefault(text, "v"+str(len(names)+1))
        elif kind == "op" and text in OPERATORS:
            tag = text
        else:
            tag = "literal"
        row = result.setdefault(line, [])
        if len(row) < 48:
            row.append(tag)
    return {n:" ".join(row) for n, row in result.items()}


def analyze(files):
    reports, changes = {}, {}
    effective = set()
    for role in SCRIPTS:
        facts = reports[role] = {"status":"unsupported"}
        source = files[role][0].decode()
        try:
            require(len(source.splitlines()) == LINES[role] and "\0" not in source)
            require(all(url not in source for url in GIFS))
            if role == "content2":
                require(not any(url in source for url in STILLS))
                facts["status"] = "unchanged"
                continue
            require(all(source.count(url) == 1 for url in STILLS))
            if role == "host":
                changed = host_gate(source, facts, effective)
                if effective:
                    require(facts.get("gate") == 58 and facts.get("caller_denial") == 118)
                    facts["worker_set_match"] = True
            else:
                changed = js_gate(role, source, facts, effective)
            verify_insertion(files[role][0], changed)
            facts["status"] = "matched"
            changes[role] = changed
        except (ValueError, IndexError, KeyError, SyntaxError, RecursionError):
            if role in EDIT:
                focus = (3,) if facts.get("secondary") == "unverified" else None
                facts["structure"] = outline(role, source, focus)
    return reports, changes if all(f["status"] != "unsupported" for f in reports.values()) else {}


def stage(files, changes, out):
    require(tuple(changes) == EDIT)
    for role in EDIT:
        verify_insertion(files[role][0], changes[role])
    # Exclusive creation. Leave an existing directory entirely alone.
    out.mkdir(mode=0o700, exist_ok=False)
    try:
        for role, changed in changes.items():
            original, mode = files[role]
            for name, data in (("original", original), ("candidate", changed)):
                path = out/(role+"."+name)
                with path.open("xb") as f:
                    os.fchmod(f.fileno(), mode)
                    f.write(data)
                require(read(path) == (data, mode))
    except BaseException:
        shutil.rmtree(out)
        raise


def main(args):
    require(os.getuid() == os.geteuid() != 0 and args == ["stage"])
    warnings.simplefilter("ignore")
    # Three private input paths via stdin, plus a receipt path for the public copy.
    paths = [Path(line) for line in sys.stdin.read(16385).splitlines()]
    require(len(paths) == (3 if PINS is not None else 4))
    pins = PINS if PINS is not None else json.loads(read(paths.pop())[0])
    scratch = Path.cwd()
    info = scratch.stat()
    require(info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o700)
    require(all(not scratch.is_relative_to(p.parent) for p in paths))
    require(not any((p/".git").is_file() or (p/".git"/"HEAD").exists() for p in (scratch, *scratch.parents)))
    files = baseline(pins, *paths)
    reports, changes = analyze(files)
    if not changes:
        print(json.dumps({"result":"no stage", "roles":reports}, indent=2))
        return 2
    stage(files, changes, scratch/"ww12b-stage")
    print(json.dumps({"result":"staged for private review only", "roles":reports}, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (Exception, KeyboardInterrupt):
        print("Stop. Check original inputs, expected fingerprints and fresh private scratch.")
        raise SystemExit(1)
