"""Narrow literal and call recognizers for WD-08B.2 pinned text. No JS runtime.

Values are private. Only Evidence.lines (closed vocabularies and generated
aliases) can go to the terminal. Failure to match is not evidence of absence.
"""

import re
from collections import defaultdict
from dataclasses import dataclass, field

import migrate as m

# Canonicalize binding keys and exact UI labels, never entity slug substrings.
NAMES = {
    "desk": "desk desklight desklights",
    "patio": "patio patiolight patiolights",
    "fan": "fan bathroomfan bathfan bathroom",
    "tree": "christmastree tree",
    "spark": "spark kidstwinkly twinklykids twinkly",
    "weather": "weather outsideweather",
    "climate": "climate thermostat hvac",
    "battery": "battery vehiclebattery ioniqbattery evbattery soc batterylevel",
    "range": "range drivingrange evrange vehiclerange ioniqrange",
    "power": "power chargerpower grizzlepower chargepower",
    "link": "link chargerconnected chargercharging pluggedin chargerlink chargingbinary",
    "charger": "charger chargerstate chargerstatus grizzlestatus chargermode",
    "indoor": "indoor indoors indoortemperature indoortemp insidetemp",
    "radon": "radon radonfan",
    "christmas": "christmas christmaslights christmasscript",
    "warm": "warm warmcabin cabin precondition",
    "frost": "frost frosttrial",
    "departure": "departure morningdeparture",
}
LABELS = {name: k for k, names in NAMES.items() for name in names.split()}
ENUMS = ("Charging", "Idle", "Standby", "Fault", "Disconnected")
GROUPS = {
    "christmaslights",
    "christmasmembers",
    "christmasgroup",
    "xmasmembers",
    "christmas",
}
IDENT = r"[A-Za-z_$][\w$]*"
REF = rf"(?:this\.)?{IDENT}(?:\.{IDENT})?"
ATOM = r"@\d+"
VALUE = rf"(?:{ATOM}|{REF})"
# Hide strings before matching JS statements. Templates are opaque including
# expressions. Only inspect a literal src or a single static reference in them.
TOKEN = re.compile(
    r"""//[^\n]*|/\*[\s\S]*?\*/|'(?:\\[\s\S]|[^'\\])*'|"(?:\\[\s\S]|[^"\\])*"|`(?:\\[\s\S]|[^`\\])*`"""
)


def key(name):
    return re.sub(
        r"(?:entityid|entity|script|sensor|id)$",
        "",
        re.sub("[^a-z0-9]", "", name.lower()),
    )


class Text:
    def __init__(self, raw):
        self.literal_source = raw
        self.literals = {}

        def hide(match):
            s = match[0]
            if s.startswith("/"):
                return "\n" * s.count("\n") + " "
            marker = f"@{len(self.literals)}"
            self.literals[marker] = s[1:-1]
            return marker + "\n" * s.count("\n")

        self.code = TOKEN.sub(hide, raw)
        self.refs = defaultdict(set)
        for name, atom in re.findall(
            rf"\bconst\s+({IDENT})\s*=\s*({ATOM})(?=\s*[,;\n])", self.code
        ):
            self.refs[name].add(atom)
        for name, body in re.findall(
            rf"\bconst\s+({IDENT})\s*=\s*\{{([^{{}}]+)\}}", self.code
        ):
            for prop, atom in re.findall(
                rf"({IDENT})\s*:\s*({ATOM})(?=\s*(?:,|$))", body
            ):
                self.refs[name + "." + prop].add(atom)

    def value(self, ref):
        ref = ref.strip()
        if ref in self.literals:
            return self.literals[ref]
        options = self.refs.get(ref, set())
        if len(options) == 1:
            return self.literals[next(iter(options))]
        return None


@dataclass
class Evidence:
    profile: dict = field(default_factory=dict)
    lines: list = field(default_factory=list)
    issues: dict = field(default_factory=dict)

    def add(self, area, reason):
        reasons = self.issues.setdefault(area, [])
        if reason not in reasons:
            reasons.append(reason)


def roles(t, aliases, e):
    by_id = {v: k for k, v in aliases.items()}
    candidates = defaultdict(set)

    def pair(name, ref):
        role = LABELS.get(key(name))
        alias = by_id.get(t.value(ref))
        if (
            role
            and alias
            and aliases[alias].split(".")[0] == m.ROLES.get(role, "sensor")
        ):
            candidates[role].add(alias)

    for name, ref in t.refs.items():
        if len(ref) > 1 and key(name.split(".")[-1]) in LABELS:
            e.add(
                "Entity bindings",
                "repeated declaration for " + LABELS[key(name.split(".")[-1])],
            )
        if len(ref) == 1:
            pair(name.split(".")[-1], next(iter(ref)))
    for name, ref in re.findall(
        rf"(?:^|[{{,;\n])\s*({IDENT}|{ATOM})\s*:\s*({VALUE})(?=\s*[,}}])", t.code
    ):
        pair(t.value(name) if name.startswith("@") else name, ref)
    for obj in re.findall(r"\{([^{}]{1,900})\}", t.code):
        entity = re.findall(
            rf"\b(?:id|entity|entity_id|entityId)\s*:\s*({VALUE})(?=\s*(?:,|$))", obj
        )
        labels = re.findall(rf"\b(?:name|label|title|key)\s*:\s*({ATOM})", obj)
        for label in labels:
            for ref in entity:
                pair(t.value(label), ref)
    # Role hints from identifiers are deliberately diagnostic only.
    hints = []
    for alias, entity in aliases.items():
        terms = [
            x
            for x in "desk patio bathroom fan tree christmas outdoor kids twinkly thermostat charger grizzl battery range radon frost cabin departure".split()
            if x in entity.split(".")[1]
        ]
        if terms:
            hints.append(alias + "=" + "/".join(terms))
    e.lines.append("Literal hints only  " + " ".join(hints))
    result = {}
    if re.search(
        r"\bindoor(?:Temp(?:erature)?)?\s*[:=]\s*[\w.]+\.attributes\.current_temperature\b",
        t.code,
        re.I,
    ):
        candidates["indoor"].add("current_temperature")
    for k in [*m.ROLES, "indoor"]:
        choices = candidates[k]
        if len(choices) == 1:
            result[k] = next(iter(choices))
        elif choices:
            e.add("Entity bindings", "ambiguous " + k + " " + "/".join(sorted(choices)))
    missing = [k for k in [*m.ROLES, "indoor"] if not candidates[k]]
    if missing:
        e.add("Entity bindings", "no unique key or label for " + ",".join(missing))
    if len(set(result.values())) != len(result):
        e.add("Entity bindings", "same alias bound to multiple roles")
    e.lines.append("Bindings  " + " ".join(f"{k}={a}" for k, a in result.items()))
    e.profile["roles"] = result
    return by_id


def artwork(t, config, e, original=False):
    values = set()
    for s in t.literals.values():
        for tag in re.findall(r"<img\b[^>]*>", s, re.I):
            match = re.search(r"""\ssrc\s*=\s*(["'])(.*?)\1""", tag, re.I)
            if not match:
                values.add(None)
                continue
            src = match[2]
            ref = re.fullmatch(rf"\$\{{\s*({REF})\s*\}}", src)
            values.add(t.value(ref[1]) if ref else src)
    for ref in re.findall(
        rf"\b(?:img|carImage|vehicleImage)\.src\s*=\s*({VALUE})\s*;", t.code
    ):
        values.add(t.value(ref))
    if len(values) != 1:
        e.add(
            "Artwork", "multiple image sources" if values else "no resolved img source"
        )
        return
    src = next(iter(values))
    if not src or any(x in src for x in ("$", "\\", "<")):
        e.add("Artwork", "dynamic img expression")
        return
    if original:
        if m.original_image(src) and src in t.literal_source:
            e.profile["artwork"] = {"remote": src}
            e.lines.append(
                "Artwork  original HTTPS image · trust and usage approval required"
            )
        else:
            e.add("Artwork", "original image outside restricted HTTPS policy")
        return
    if src.startswith(("https://", "http://", "//")):
        e.add("Artwork", "remote img, original approved local copy required")
        return
    if not re.fullmatch(r"/local/[a-zA-Z0-9_/-]+\.(?:png|jpg|webp)", src, re.I):
        e.add("Artwork", "unsupported img path or format")
        return
    try:
        data = m.read(config, "www/" + src[7:])
        if not m.image_bytes(data, src):
            raise ValueError
        e.profile["artwork"] = {"path": src, "sha256": m.sha(data)}
        e.lines.append(
            "Artwork  local "
            + src.split(".")[-1].lower()
            + " signature and digest verified"
        )
    except Exception:
        e.add("Artwork", "referenced local image missing or incompatible")


def theme(settings, home, e):
    t = Text(settings)
    formats = set()
    pairs = re.findall(
        rf"\b(lightStart|darkStart)\s*:\s*({ATOM}|\d+)(?=\s*[,}}])", t.code
    )
    for name, v in pairs:
        if t.value(v) == ("07:00" if name == "lightStart" else "19:00"):
            formats.add((name, "clock"))
        if v == ("420" if name == "lightStart" else "1140"):
            formats.add((name, "minutes"))
    kinds = [
        f
        for f in ("clock", "minutes")
        if all((k, f) in formats for k in ("lightStart", "darkStart"))
    ]
    if len(kinds) == 1 and len(formats) == 2:
        e.profile["theme"] = kinds[0]
    else:
        e.add("Theme writer", "boundary encoding unresolved")
    api = re.search(
        r"__russellWallThemeSettingsV1\s*=\s*(?:Object\.freeze\(\s*)?\{", t.code
    )
    methods = [
        name
        for name in ("get", "set", "reset", "subscribe")
        if re.search(rf"\b{name}\b", t.code)
    ]
    shapes = []
    writers = {"window.__russellWallThemeSettingsV1", "__russellWallThemeSettingsV1"}
    writers.update(
        re.findall(
            rf"\bconst\s+({IDENT})\s*=\s*(?:window\.)?__russellWallThemeSettingsV1\s*;",
            home.code,
        )
    )
    receivers = "(?:" + "|".join(map(re.escape, sorted(writers))) + ")"
    methods_used = set(
        re.findall(rf"(?<![\w.]){receivers}\.(get|reset)\s*\(\s*\)", home.code)
    )
    for start, end, args in calls(home.code, "set"):
        if not re.search(rf"(?<![\w.]){receivers}\.$", home.code[:start]):
            continue
        if (
            args
            and len(args) == 1
            and args[0].startswith("{")
            and re.search(r"\b(?:mode|lightStart|darkStart)\b", args[0])
        ):
            shapes.append("object")
        else:
            shapes.append("variable-or-positional/" + str(len(args or [])))
    e.lines.append(
        "Theme  "
        + "/".join(methods)
        + "  set="
        + "/".join(sorted(set(shapes)))
        + " defaults="
        + "/".join(kinds)
    )
    if not (
        api
        and len(methods) == 4
        and set(shapes) == {"object"}
        and methods_used == {"get", "reset"}
        and all(
            k in settings
            for k in (
                "effectiveTheme",
                "russell-wall-theme-settings-v1",
                "localStorage",
            )
        )
    ):
        e.add(
            "Theme writer",
            "verify authority get/set(object)/reset/subscribe and persisted defaults",
        )


def group(t, by_id, e):
    groups = set()
    for name, body in re.findall(
        rf"\b({IDENT})\s*[:=]\s*\[([^\[\]]{{1,600}})\]", t.code
    ):
        if key(name) not in GROUPS:
            continue
        members = tuple(
            by_id.get(t.value(x)) for x in body.strip().rstrip(",").split(",")
        )
        if members and all(members):
            groups.add((name, members))
        else:
            e.add("Christmas management", "dynamic group or member object")
    if len(groups) != 1:
        e.add("Christmas management", "need exact member array and any/all rule")
        return
    name, members = next(iter(groups))
    e.profile["members"] = list(members)
    rules = set(
        re.findall(
            rf"\b{re.escape(name)}\.(some|every)\(\s*\(?\s*(\w+)\s*\)?\s*=>\s*([^;\n]{{1,160}})",
            t.code,
        )
    )
    modes = set()
    for method, param, expr in rules:
        match = re.match(
            rf"(?:\w+\.)?states\[\s*{re.escape(param)}\s*\]\??\.state\s*===?\s*({ATOM})\s*\)",
            expr,
        )
        if match and t.value(match[1]) == "on":
            modes.add({"some": "any", "every": "all"}[method])
    if len(modes) == 1 and len(rules) == 1:
        e.profile["group"] = next(iter(modes))
    else:
        e.add("Christmas management", "predicate not proven as on/any or on/all")
    e.lines.append(
        "Christmas  members="
        + ",".join(members)
        + " state="
        + e.profile.get("group", "unknown")
    )
    routes = re.findall(
        rf"\bif\s*\(\s*{REF}\s*===\s*({ATOM})\s*\)\s*\{{?\s*return\s+(?:this\.)?(?:open|show|manage)Christmas(?:Lights|Group|Modal)?\(\s*\)\s*;",
        t.code,
        re.I,
    )
    if not any(key(t.value(v)) in GROUPS for v in routes):
        e.add("Christmas management", "management entry handler unresolved")


def telemetry(t, e):
    # An enum label map is usable only when indexed by the charger's state.
    maps = []
    for name, body in re.findall(r"\bconst\s+(\w+)\s*=\s*\{([^{}]{1,600})\}", t.code):
        if name not in ("chargerStates", "chargerLabels", "grizzleStates"):
            continue
        labels = {}
        for item in body.strip().rstrip(",").split(","):
            pair = re.fullmatch(rf"\s*({ATOM}|\w+)\s*:\s*({ATOM})\s*", item)
            if not pair or t.value(pair[2]) not in ENUMS:
                break
            raw = t.value(pair[1]) if pair[1].startswith("@") else pair[1]
            if raw in labels or not re.fullmatch("[a-zA-Z0-9 _-]{1,48}", raw):
                break
            labels[raw] = t.value(pair[2])
        else:
            if re.search(rf"\b{name}\[\s*charger\.state\s*\]", t.code):
                maps.append(labels)
    if len(maps) == 1:
        e.profile["states"] = maps[0]
    else:
        e.add("Vehicle", "charger enum mapping requires source or runtime evidence")
    link = set()
    for meaning, v in re.findall(
        rf"\b(charging|connected)\s*=\s*link\.state\s*===\s*({ATOM})(?=\s*[;,])", t.code
    ):
        if t.value(v) in ("on", "off"):
            link.add((meaning, t.value(v)))
    if len(link) == 1:
        e.profile["link"], e.profile["positive"] = next(iter(link))
    else:
        e.add("Vehicle", "binary link meaning and polarity unresolved")
    # Only explicit report-time cutoffs, never last_changed/last_updated.
    age = {}
    for role, seconds in re.findall(
        r"Date\.now\(\)\s*-\s*Date\.parse\((battery|charger)\.last_reported\)\s*>\s*(\d{1,8})\s*\*\s*1000(?=\s*[);,])",
        t.code,
    ):
        k = "vehicle" if role == "battery" else "charger"
        if k in age or int(seconds) <= 0:
            e.add("Vehicle", "conflicting report threshold")
        age[k] = int(seconds)
    if age:
        e.profile["age"] = age
    if len(age) != 2:
        e.add("Vehicle", "freshness basis missing, verify report timestamp and policy")
    fields = [
        x
        for x in (
            "last_changed",
            "last_updated",
            "last_reported",
            "unit_of_measurement",
            "current_temperature",
            "target_temp_step",
            "min_temp",
            "max_temp",
            "hvac_modes",
            "brightness",
        )
        if re.search(r"\b" + x + r"\b", t.code)
    ]
    e.lines.append(
        "Reads  "
        + ",".join(fields)
        + " enum="
        + "/".join(sorted(set(e.profile.get("states", {}).values())))
        + " link="
        + e.profile.get("link", "?")
        + "/"
        + e.profile.get("positive", "?")
    )


def arguments(body):
    """Split a small parenthesized argument list after strings were masked."""
    stack = []
    parts = []
    start = 0
    for i, c in enumerate(body):
        if c in "([{":
            stack.append(c)
        elif c in ")]}":
            if not stack or stack.pop() != "([{"[")]}".index(c)]:
                return None
        elif c == "," and not stack:
            parts.append(body[start:i].strip())
            start = i + 1
    if stack:
        return None
    if body[start:].strip():
        parts.append(body[start:].strip())
    return parts


def calls(code, name):
    for match in re.finditer(rf"(?<![\w$]){re.escape(name)}\s*\(", code):
        depth = 1
        for pos in range(match.end(), min(len(code), match.end() + 700)):
            if code[pos] == "(":
                depth += 1
            if code[pos] == ")":
                depth -= 1
                if not depth:
                    args = arguments(code[match.end() : pos])
                    yield match.start(), pos + 1, args
                    break
        else:
            yield match.start(), match.end(), None


def guarded(code, start, end):
    """Accept only a direct positive guard or adjacent early-return check."""
    prefix = code[max(0, start - 260) : start]
    guard = r"(?:window\.)?confirm\(\s*@\d+\s*\)"
    prefix = re.sub(r"(?:(?:this|hass|window)\.)+$", "", prefix.rstrip())
    if re.search(rf"if\s*\(\s*{guard}\s*\)\s*\{{?\s*(?:await\s+|return\s+)?$", prefix):
        return True
    if re.search(
        rf"if\s*\(\s*!{guard}\s*\)\s*return\s*;\s*(?:await\s+|return\s+)?$", prefix
    ):
        return True
    return False


def operations(t, by_id, e):
    code = t.code
    roles = e.profile["roles"]
    members = e.profile.get("members", [])
    calls_by_alias = defaultdict(set)
    prompts = defaultdict(set)
    trace = []
    details = set()
    climate = False

    def alias(ref):
        return by_id.get(t.value(ref))

    def record(domain, service, ref, start, end, shape):
        nonlocal climate
        a = alias(ref)
        control = guarded(code, start, end)
        op = (
            service
            if service in {"toggle", "turn_on", "turn_off", "set_temperature", "press"}
            else "other"
        )
        d = (
            domain
            if domain
            in ("script", "switch", "light", "climate", "homeassistant", "button")
            else "dynamic"
        )
        if d == "script" and shape == "empty" and service:
            a = by_id.get("script." + service)
            if a:
                op = "direct"
        trace.append(
            f"L{code.count(chr(10), 0, start) + 1} {a or '?'} {d}.{op}({shape})"
            + (" guarded" if control else "")
        )
        if not a or not any(
            x == a and entity.split(".")[0] == d for entity, x in by_id.items()
        ):
            e.add("Service contracts", "unresolved or mismatched call target")
            return
        if d == "script" and (op, shape) in (
            ("direct", "empty"),
            ("turn_on", "entity_id"),
        ):
            calls_by_alias[a].add("direct" if op == "direct" else "start")
            prompts[a].add(control)
        elif (
            d in ("light", "switch")
            and op in ("toggle", "turn_on", "turn_off")
            and shape == "entity_id"
        ):
            calls_by_alias[a].add(op)
        elif (
            d == "climate"
            and op == "set_temperature"
            and a == roles.get("climate")
            and shape == "entity_id+temperature"
        ):
            climate = True
        else:
            e.add("Service contracts", "unsupported operation, payload or target")

    # Resolve a single helper layer only when the complete body has exactly
    # one forwarding call and the three arguments have a bijective substitution.
    for start, end, args in calls(code, "callService"):
        if not args or len(args) not in (2, 3):
            e.add("Service contracts", "unknown callService arity or separate target")
            continue
        payload = re.sub(r"\s+", "", args[2]) if len(args) == 3 else "{}"
        shape = "other"
        ref = ""
        if payload == "{}":
            shape = "empty"
        elif obj := re.fullmatch(rf"\{{entity_id:({VALUE}),?\}}", payload):
            shape = "entity_id"
            ref = obj[1]
        elif obj := re.fullmatch(
            rf"\{{entity_id:({VALUE}),temperature:{IDENT},?\}}", payload
        ):
            shape = "entity_id+temperature"
            ref = obj[1]
        elif payload.startswith("{entity_id:") and "brightness" in payload:
            shape = "entity_id+brightness"
        domain, service = args[:2]
        helper = re.search(
            rf"({IDENT})\s*\(([^(){{}}]{{1,120}})\)\s*(?:=>\s*)?\{{\s*(?:return\s+)?(?:await\s+)?(?:this\.)?_?hass\.$",
            code[:start],
        )
        if helper and re.match(r"\s*;?\s*\}", code[end:]) and shape == "entity_id":
            params = [s.strip() for s in helper[2].split(",")]
            split_param = re.fullmatch(
                rf"({IDENT})\.split\(\s*({ATOM})\s*\)\[0\]", domain
            )
            derived = (
                split_param and split_param[1] == ref and t.value(split_param[2]) == "."
            )
            required = {service, ref} if derived else {domain, service, ref}
            if (
                len(params) == len(required) == (2 if derived else 3)
                and set(params) == required
                and all(re.fullmatch(IDENT, v) for v in params)
            ):
                hits = 0
                for a, b, actual in calls(code, helper[1]):
                    if a == helper.start():
                        continue
                    if not actual or len(actual) != len(params):
                        e.add("Service contracts", "helper arity mismatch")
                        continue
                    values = dict(zip(params, actual))
                    d = (
                        t.value(values[domain])
                        if not derived
                        else (t.value(values[ref]) or "").split(".")[0]
                    )
                    record(
                        d,
                        t.value(values[service]),
                        values[ref],
                        a,
                        b,
                        shape,
                    )
                    hits += 1
                if not hits:
                    e.add("Service contracts", "no static helper calls")
                continue
        # A split is a domain derivation only when it uses the same entity
        # and literal dot. No arbitrary property or expression evaluation.
        split = re.fullmatch(rf"({VALUE})\.split\(\s*({ATOM})\s*\)\[([01])\]", domain)
        if (
            split
            and split[1] == ref
            and t.value(split[2]) == "."
            and split[3] == "0"
            and alias(ref)
        ):
            record(t.value(ref).split(".")[0], t.value(service), ref, start, end, shape)
            continue
        direct = re.fullmatch(rf"({VALUE})\.split\(\s*({ATOM})\s*\)\[1\]", service)
        if (
            direct
            and t.value(domain) == "script"
            and t.value(direct[2]) == "."
            and alias(direct[1])
            and t.value(direct[1]).startswith("script.")
        ):
            record("script", t.value(direct[1]).split(".")[1], ref, start, end, shape)
            continue
        record(t.value(domain), t.value(service), ref, start, end, shape)
    if len(re.findall(r"\bcallService\b", code)) != len(
        list(calls(code, "callService"))
    ):
        e.add("Service contracts", "indirect service reference")
    if re.search(r"\bbrightness(?:_pct)?\s*:", code):
        e.add(
            "Service contracts",
            "explicit brightness payload requires matching adjustment behavior",
        )
    if not trace:
        e.add("Service contracts", "no supported calls found")
    e.lines.append("Dispatch  " + " | ".join(dict.fromkeys(trace[:18])))

    actions = {}
    confirm = []

    def kind(a):
        ops = calls_by_alias[a]
        if ops == {"turn_on", "turn_off"}:
            return "explicit"
        if len(ops) == 1 and ops <= {"start", "direct", "toggle"}:
            return next(iter(ops))

    for role in m.TILES + m.SCRIPTS:
        a = roles.get(role)
        if a and kind(a):
            actions[role] = kind(a)
        if role in m.SCRIPTS and a:
            if prompts[a] == {True}:
                confirm.append(role)
            elif len(prompts[a]) > 1:
                e.add("Service contracts", "mixed confirmation for " + role)
    missing = [k for k in m.TILES + m.SCRIPTS if k not in actions]
    if missing:
        e.add("Service contracts", "missing or mixed actions " + ",".join(missing))
    if "departure" not in confirm:
        e.add("Service contracts", "explicit departure guard not established")
    member_ops = {kind(a) for a in members}
    if member_ops in ({"toggle"}, {"explicit"}):
        actions["members"] = next(iter(member_ops))
    else:
        e.add("Christmas management", "individual member services unresolved")
    if set(calls_by_alias) - set(members) - {roles.get(k) for k in m.TILES + m.SCRIPTS}:
        e.add("Service contracts", "unassigned or read-only target")
    if not climate:
        e.add("Thermostat", "absolute set_temperature payload unverified")
    for marker in re.finditer(
        rf"new\s+CustomEvent\(\s*({ATOM})\s*,\s*\{{([^;]{{1,300}}?)\}}\s*\)", code
    ):
        if t.value(marker[1]) != "hass-more-info":
            continue
        target = re.search(rf"\bentityId\s*:\s*({VALUE})\s*[,}}]", marker[2])
        a = alias(target[1]) if target else None
        role = next((k for k, v in roles.items() if v == a), None)
        if role:
            details.add(role)
        else:
            e.add("Service contracts", "dynamic more-info target")
    if "climate" not in details:
        e.add("Thermostat", "thermostat detail path unresolved")
    if not details.intersection(m.TILES):
        e.add("Service contracts", "individual adjustments unresolved")
    e.profile.update(
        actions=actions, confirm=confirm, details=sorted(details.intersection(m.TILES))
    )
    e.lines.append(
        "Controls  detail="
        + ",".join(sorted(details))
        + " confirmed="
        + ",".join(confirm)
    )
    # Never infer lack of a prompt from an unresolved conditional.
    guards = len(re.findall(r"\bconfirm\s*\(", code))
    if guards != sum(" guarded" in x for x in trace):
        e.add("Service contracts", "unmatched confirmation control flow")


def flow_summary(t, by_id, e):
    """Summarize even unsupported dynamic handlers using only fixed vocabulary."""
    facts = []
    for start, end, args in calls(t.code, "callService"):
        if not args:
            continue
        labels = []
        for arg in args[:5]:
            if arg.startswith("{"):
                names = [
                    k
                    for k in (
                        "entity_id",
                        "target",
                        "brightness",
                        "temperature",
                        "variables",
                        "data",
                    )
                    if re.search(r"\b" + k + r"\b", arg)
                ]
                labels.append("object[" + ",".join(names) + "]")
            elif ".split(" in arg:
                labels.append("split")
            elif arg.startswith("@"):
                labels.append("literal")
            else:
                labels.append("expression")
        facts.append("callService/" + str(len(args)) + " " + " ".join(labels))
    e.lines.append("Helpers  " + " | ".join(dict.fromkeys(facts[:5])))
    # Never include arbitrary identifiers, state strings or argument text.
    for token in (
        "click",
        "pointerup",
        "hass-more-info",
        "brightness",
        "Christmas",
        "departure",
        "frost",
        "cabin",
    ):
        positions = [
            i
            for i, v in t.literals.items()
            if token.lower() in v.lower() and len(v) < 65
        ]
        if not positions:
            continue
        hits = []
        for pos in re.finditer(r"@\d+", t.code):
            if pos[0] not in positions:
                continue
            chunk = t.code[max(0, pos.start() - 80) : pos.end() + 160]
            refs = sorted(
                {
                    by_id[t.value(x)]
                    for x in re.findall(VALUE, chunk)
                    if t.value(x) in by_id
                }
            )
            terms = [
                k
                for k in (
                    "toggle",
                    "turn_on",
                    "turn_off",
                    "set_temperature",
                    "confirm",
                    "press",
                    "script",
                    "start",
                    "brightness",
                    "reset",
                )
                if k in chunk or any(t.value(x) == k for x in re.findall(ATOM, chunk))
            ]
            if terms or refs:
                hits.append("/".join(refs + terms))
        if hits:
            e.lines.append(
                "Context only  " + token + " " + ",".join(dict.fromkeys(hits[:3]))
            )


def structure(t, by_id, e):
    """Evidence for unsupported handlers. Every symbol is generated or allowlisted."""
    operations = {
        "turn_on",
        "turn_off",
        "toggle",
        "press",
        "set_temperature",
        "script",
        "climate",
        "light",
        "switch",
        "hass-more-info",
        "reset",
        "set",
        "get",
        "subscribe",
        "confirm",
        "callService",
    }
    fields = {
        "entity_id",
        "entityId",
        "brightness",
        "brightness_pct",
        "temperature",
        "mode",
        "lightStart",
        "darkStart",
        "target",
        "variables",
        "data",
        "current_temperature",
    }

    def describe(word):
        value = t.value(word)
        if value in by_id:
            return by_id[value]
        v = value if value is not None else word.split(".")[-1]
        if v in operations | fields:
            return v
        if key(v) in LABELS:
            return "role-" + LABELS[key(v)]
        if v in ("on", "off", "heat", "idle"):
            return v
        if v in ("°C", "°F", "km", "W", "kW", "%"):
            return "unit-" + v
        return None

    def terms(chunk):
        return list(
            dict.fromkeys(v for x in re.findall(VALUE, chunk) if (v := describe(x)))
        )

    # Declaration shape and exact same-object context even for unfamiliar keys.
    hints = []
    for marker in re.finditer(ATOM, t.code):
        a = by_id.get(t.value(marker[0]))
        if not a:
            continue
        block = t.code[: marker.start()]
        line = block.count("\n") + 1
        left = block[
            max(block.rfind("{"), block.rfind(";"), block.rfind("\n"), len(block) - 120)
            + 1 :
        ]
        right = re.split(r"[};\n]", t.code[marker.end() : marker.end() + 120])[0]
        shape = (
            "property"
            if left.rstrip().endswith(":")
            else "assigned"
            if left.rstrip().endswith("=")
            else "argument"
            if "(" in left
            else "literal"
        )
        tags = [x for x in terms(left + " " + right) if x != a]
        hint = f"{a}@{line} {shape}" + ("/" + "/".join(tags[:6]) if tags else "")
        if len(hints) < 30:
            hints.append(hint)
    for i in range(0, len(hints), 10):
        e.lines.append("Context only  " + " | ".join(hints[i : i + 10]))
    # Helper, call arity, arguments and control-flow relationships, including
    # dynamic targets. No identifiers, free text, URLs or literal arguments.
    methods = {}
    for hit in re.finditer(rf"\b({IDENT})\s*\(([^(){{}}]{{0,150}})\)\s*\{{", t.code):
        if hit[1] in {"if", "for", "catch", "switch", "while"}:
            continue
        end = hit.end()
        depth = 1
        while depth and end < len(t.code) and end - hit.end() < 5000:
            depth += (t.code[end] == "{") - (t.code[end] == "}")
            end += 1
        block = t.code[hit.end() : end]
        markers = terms(block)
        relevant = [x for x in markers if x in operations or x in fields]
        if not relevant:
            continue
        name = "H" + str(len(methods) + 1)
        methods[hit[1]] = (name, hit.start())
        flags = [
            x
            for x in ("if", "return", "split", "await", "switch", "dispatchEvent")
            if re.search(rf"\b{x}\b", block)
        ]
        e.lines.append(
            f"{name} L{t.code.count(chr(10), 0, hit.start()) + 1} args={len(arguments(hit[2]) or [])} "
            + "/".join(flags)
            + " uses="
            + "/".join(markers[:18])
        )
        if len(methods) == 10:
            break
    edges = []
    for fn, (name, decl) in methods.items():
        for start, end, args in calls(t.code, fn):
            if start == decl or args is None:
                continue
            form = []
            for arg in args[:5]:
                op = describe(arg) if re.fullmatch(VALUE, arg) else None
                if not op:
                    op = (
                        "object"
                        if arg.startswith("{")
                        else "choice"
                        if "?" in arg
                        else "expression"
                    )
                    tags = terms(arg)
                    if tags:
                        op += "[" + "/".join(tags[:5]) + "]"
                form.append(op)
            edges.append(
                f"L{t.code.count(chr(10), 0, start) + 1} {name}("
                + ",".join(form)
                + ")"
                + (" guarded" if guarded(t.code, start, end) else "")
            )
    if edges:
        e.lines.append("Helper uses  " + " | ".join(edges[:18]))


def analyze_legacy_sample(found, config):
    """Historical synthetic examples only. Never selected by qualification."""
    e = Evidence()
    t = Text(found.get("home", ""))
    e.profile["source_sha256"] = m.sha(found.get("home", "").encode())
    try:
        aliases = m.extract_home(found["home"])
        by_id = roles(t, aliases, e)
    except Exception:
        e.add("Entity bindings", "pinned literal inventory unavailable or changed")
        by_id = {}
    for category, fn, args in [
        ("Christmas management", group, (t, by_id)),
        ("Service contracts", operations, (t, by_id)),
        ("Service contracts", flow_summary, (t, by_id)),
        ("Vehicle", telemetry, (t,)),
        ("Artwork", artwork, (t, config)),
        ("Theme writer", theme, (found.get("settings", ""), t)),
    ]:
        try:
            fn(*args, e)
        except Exception:
            e.add(category, "unsupported source structure")
    if e.issues and by_id:
        structure(t, by_id, e)
    if not found.get("home"):
        e.add("Thermostat", "missing home source")
    return e


# WD-08B.4A identifies these exact line windows in the pinned resources.
# Do not use the generic recognizers above as a production fallback.
Q = r"""['"\x60]"""
WORD = r"""['"\x60]([a-zA-Z][\w-]*)['"\x60]"""


class Installed:
    """Read a fixed, already fingerprinted implementation as data only."""

    def __init__(self, source):
        self.source = source
        self.lines = [""] + source.splitlines()
        self.aliases = m.extract_home(source)
        self.reverse = {v: k for k, v in self.aliases.items()}
        self.names = defaultdict(set)
        # Bind scalar names and literal collections also when declared
        # before the render method. Never use labels inferred from slugs.
        for name, value in re.findall(rf"({REF})\s*[:=]\s*({Q}[\w.]+{Q})", source):
            if value[1:-1] in self.reverse and name not in (
                "entity",
                "entity_id",
                "id",
                "entityId",
            ):
                self.names[name].add(self.reverse[value[1:-1]])
        # A tuple list can contain nested brackets. Stop at its own
        # closing bracket, never at the first nested comma.
        for decl in re.finditer(
            rf"({REF})\s*[:=]\s*(?:Object\.freeze\(\s*)?\[", source
        ):
            depth = 1
            for i, ch in enumerate(source[decl.end() : decl.end() + 1800]):
                depth += (ch == "[") - (ch == "]")
                if not depth:
                    self.names[decl[1]].update(
                        self.refs(source[decl.end() : decl.end() + i])
                    )
                    break

    def line(self, a, b=None):
        return "\n".join(self.lines[a : (b or a) + 1])

    def refs(self, text):
        result = {self.reverse[x] for x in m.LITERAL.findall(text)}
        for name in re.findall(REF, m.LITERAL.sub("", text)):
            result.update(self.names.get(name, ()))
            if "." in name:
                first, last = name.rsplit(".", 1)
                result.update(self.names.get(first, ()))
                result.update(self.names.get(last, ()))
        return result

    def require(self, text, *patterns):
        return all(re.search(x, text, re.I) for x in patterns)

    def handlers(self, e):
        helper = self.line(498, 502)
        signature = re.search(
            rf"\basync\s+({IDENT})\s*\(\s*({IDENT})\s*,\s*({IDENT})\s*,\s*({IDENT})\s*\)",
            helper,
        )
        if not signature:
            e.add("Service contracts", "L498 shared helper signature")
            return
        fn, domain, service, entity = map(re.escape, signature.groups())
        if (
            len({domain, service, entity}) != 3
            or len(re.findall(r"\.callService\s*\(", self.source)) != 1
            or not self.require(
                helper,
                r"if\s*\(\s*!\s*this\.\w+\s*\)\s*\{?\s*return",
                r"\btry\s*\{",
                r"\bcatch\b",
                rf"\.callService\s*\(\s*{domain}\s*,\s*{service}\s*,\s*\{{\s*entity_id\s*:\s*{entity}\s*,?\s*\}}\s*\)",
            )
        ):
            e.add("Service contracts", "L498–502 guarded entity_id forwarding")
        acts = {}
        for line in (520, 521, 522, 523, 524, 525, 526, 533, 534, 536):
            part = self.line(line, 532 if line == 526 else line)
            comparisons = re.findall(rf"(?:===?\s*|\bcase\s+){WORD}", part)
            if comparisons:
                acts[line] = comparisons[0]
        # The action names are private. Compare them in memory with the
        # matching HTML controls, without printing or dispatching them.
        controls = defaultdict(list)
        for tag in re.findall(r"<[a-zA-Z][^<>]*\bdata-action\s*=[^<>]*>", self.source):
            match = re.search(rf"\bdata-action\s*=\s*{WORD}", tag)
            if match:
                controls[match[1]].append(tag)

        def matches(line):
            return controls.get(acts.get(line), [])

        def tied(line, lo, hi, allowed):
            for tag in matches(line):
                target = re.search(r"""data-entity(?:-id)?\s*=\s*(["'])(.+?)\1""", tag)
                if not target:
                    return False
                ref = target[2]
                literal = self.reverse.get(ref)
                refs = {literal} if literal else self.refs(ref)
                if refs and not refs <= allowed:
                    return False
                simple = re.fullmatch(rf"\$\{{\s*({IDENT})\s*\}}", ref)
                if (
                    simple
                    and not refs
                    and not re.search(
                        rf"\b{re.escape(simple[1])}\b",
                        self.line(lo, hi).replace(ref, ""),
                    )
                ):
                    return False
                if not refs and not re.search(r"\$\{[^}]+\}", ref):
                    return False
            return any(
                tag in self.line(lo, hi)
                or self.reverse.get(
                    re.search(r"""data-entity(?:-id)?\s*=\s*["'](.*?)["']""", tag)[1]
                )
                in allowed
                for tag in matches(line)
            )

        common = self.line(509, 537)
        if not self.require(
            common, r"\bdataset\b", r"\baction\b", r"\bentity(?:Id)?\b"
        ):
            e.add("Service contracts", "L509–537 action dataset")
        if not tied(520, 402, 412, {"E1", "E2", "E3"}):
            e.add("Service contracts", "L402–412 quick toggle data-entity association")
        if not tied(523, 423, 430, {"E4", "E5"}) or not tied(
            524, 423, 430, {"E1", "E2", "E4", "E5"}
        ):
            e.add("Service contracts", "L423–430 explicit light or adjustment target")
        if not tied(534, 413, 422, {"E6", "E7"}):
            e.add("Christmas management", "L413–422 individual switch association")
        if not all(matches(k) for k in (521, 522, 525, 533, 536)):
            e.add("Service contracts", "management or confirmation control missing")
        if not all(
            matches(k) for k in (520, 521, 522, 523, 524, 525, 533, 534, 536)
        ) or len(set(acts.values())) != len(acts):
            e.add("Service contracts", "missing or overlapping action associations")

        def call(line, *args):
            return re.search(
                rf"\b{fn}\s*\(\s*" + r"\s*,\s*".join(args) + r"\s*\)", self.line(line)
            )

        toggle = self.line(520)
        src = re.search(rf"({REF})\.split\(\s*{Q}\.{Q}\s*\)\[0\]", toggle)
        if not src or not call(
            520, rf"(?:{REF}|{re.escape(src[0])})", rf"{Q}toggle{Q}", re.escape(src[1])
        ):
            e.add("Service contracts", "L520 domain split or toggle target")
        if any(self.refs(self.line(n)) for n in (520, 523, 524, 534)):
            e.add("Service contracts", "unexpected literal target in dataset operation")
        explicit = self.line(523)
        if not self.require(explicit, rf"{Q}on{Q}", rf"{Q}off{Q}") or not call(
            523,
            rf"{Q}light{Q}",
            rf".*?===?\s*{Q}on{Q}\s*\?\s*{Q}turn_off{Q}\s*:\s*{Q}turn_on{Q}",
            REF,
        ):
            e.add("Service contracts", "L523 explicit light state guard")
        if not self.require(
            self.line(524), "hass-more-info", "dispatchEvent", "entityId"
        ):
            e.add("Service contracts", "L524 HA detail dispatch")
        panel = self.line(521)
        if (
            fn + "(" in panel
            or not re.search(r"\b(?!if\b)\w+\s*\(|\.(?:hidden|display)\s*=", panel)
            or not call(534, rf"{Q}switch{Q}", rf"{Q}toggle{Q}", REF)
        ):
            e.add("Christmas management", "L521 panel first or L534 switch toggle")
        for n, alias in ((522, "E18"), (536, "E21")):
            if not call(
                n, rf"{Q}script{Q}", rf"{Q}turn_on{Q}", rf"(?:{Q}[\w.]+{Q}|{REF})"
            ) or self.refs(self.line(n)) != {alias}:
                e.add("Service contracts", f"L{n} {alias} script.turn_on target")
        depart = self.line(536)
        if (
            not self.require(
                depart,
                r"\bif\s*\(",
                r"hidden|visible|display|classList|\.open\b|offsetParent|visibility|aria-hidden",
            )
            or not re.search(
                r"\b(?!if\b)\w+\s*\(|\.(?:hidden|display)\s*=", self.line(525)
            )
            or fn + "(" in self.line(525)
        ):
            e.add("Service contracts", "L525/536 departure panel and visibility guard")
        select = self.line(526, 532)
        pending = self.line(533)
        # Track selection through its saved field, local read and one-shot
        # clear. An unrelated identifier cannot replace the pending target.
        choose = re.search(
            rf"({REF})\s*=(?!=)\s*[^;?]{{1,180}}\?\s*({Q}[\w.]+{Q}|{REF})\s*:\s*({Q}[\w.]+{Q}|{REF})",
            select,
        )
        selected = choose[1] if choose else ""

        def resolves(v):
            return (
                self.refs(v)
                if v.startswith(("'", '"', chr(96)))
                else self.names.get(v, set())
            )

        # Some versions assign the ternary result to a local before saving it.
        saved = (
            re.search(rf"(this\.{IDENT})\s*=\s*{re.escape(selected)}\s*;", select)
            if selected
            else None
        )
        field = re.escape(saved[1] if saved else selected)
        read = re.search(rf"({IDENT})\s*=\s*{field}\s*[,;]", pending) if field else None
        clear = re.search(rf"{field}\s*=\s*(?:null|undefined|''|\"\")", pending)
        submit = (
            call(533, rf"{Q}script{Q}", rf"{Q}turn_on{Q}", re.escape(read[1]))
            if read
            else None
        )
        if (
            not choose
            or not re.search("frost", choose[0].split("?")[0], re.I)
            or resolves(choose[2]) != {"E19"}
            or resolves(choose[3]) != {"E20"}
            or fn + "(" in select
            or self.refs(pending)
            or not submit
            or not clear
            or not read.start() < clear.start() < submit.start()
            or not re.search(
                r"\b(?!if\b)\w+\s*\(|\.(?:hidden|display)\s*=", select[choose.end() :]
            )
            or not re.search(
                r"\b(?!if\b)\w+\s*\(|\.(?:hidden|display)\s*=",
                pending[clear.end() : submit.start()],
            )
        ):
            e.add(
                "Service contracts",
                "L526–533 pending vehicle selection, clear and dispatch",
            )
        vehicle = {v for v in re.findall(WORD, select) if v in controls}
        separate = len(vehicle) == 2
        if len(vehicle) == 1:
            tags = controls[next(iter(vehicle))]
            separate = (
                len(tags) == 2 and sum("frost" in tag.lower() for tag in tags) == 1
            )
        if not separate:
            e.add("Service contracts", "Warm cabin and Frost action associations")
        e.profile.update(
            actions=m.V6_ACTIONS.copy(),
            confirm=["warm", "frost", "departure"],
            details=["tree", "spark"],
        )
        if any(tag in self.line(402, 412) for tag in matches(524)):
            e.profile["details"] += ["desk", "patio"]
        if "Service contracts" not in e.issues:
            e.lines.append(
                "Actions  E1–3 toggle · E4–5 explicit + details · E6–7 switch toggle · E18–21 script.turn_on · E19–21 confirmed"
            )

    def groups(self, e):
        for start, end, ids in (
            (402, 412, {"E1", "E2", "E3"}),
            (413, 422, {"E6", "E7"}),
            (423, 430, {"E4", "E5"}),
        ):
            area = "Christmas management" if start == 413 else "Entity bindings"
            if self.refs(self.line(start, end)) != ids:
                e.add(area, f"L{start}–{end} collection membership")
        if not self.require(self.line(423, 430), "brightness"):
            e.add("Entity bindings", "L423–430 brightness collection")
        group = self.line(413, 422)
        if not self.require(
            group,
            rf"{Q}on{Q}",
            r"\.length\b|\+\+|\+=|\breduce\b",
            r"(?:===?|>=)\s*(?:2\b|[\w.]+\.length\b)",
            r"\bpartial\w*|>\s*0|===?\s*[01]\b|some\s+on|mixed",
        ):
            e.add(
                "Christmas management", "L413–422 verify partial and both-on comparison"
            )
        else:
            e.profile.update(members=["E6", "E7"], group="all")
            e.lines.append("Christmas  E6 + E7 · two on complete · one on partial")
        # The literal inventory is already pinned. Reject contradicting
        # associations, including swapped explicit device labels.
        for pair in re.findall(r"[\[{]([^\[\]{}]{1,220})[\]}]", self.source):
            ids = self.refs(pair)
            if len(ids) != 1:
                continue
            for label in re.findall(
                rf"\b(?:name|label|title)\s*:\s*{Q}([\w -]+){Q}", pair
            ):
                role = LABELS.get(key(label))
                if role in m.TILES and m.V6_ROLES[role] not in ids:
                    e.add("Entity bindings", "contradictory favourite labels")
        if "E16" not in self.refs(self.line(396, 458)) or "E16" in self.refs(
            self.line(509, 537)
        ):
            e.add("Entity bindings", "radon read-only measurement location")
        e.profile["roles"] = m.V6_ROLES.copy()
        # Only bind E15 to outdoor temperature if the assignment or the
        # rendered field explicitly establishes this relationship.
        outside = False
        for n in range(439, 447):
            row = self.line(n)
            if self.refs(row) == {"E15"}:
                name = re.search(rf"\b(?:const|let|var)\s+({IDENT})\s*=", row)
                use = row
                if name:
                    use += " ".join(
                        x
                        for x in self.lines
                        if re.search(rf"\b{re.escape(name[1])}\b", x)
                        and ("$" + "{" in x or "textContent" in x)
                    )
                outside = bool(
                    re.search(r"outdoor|outside|exterior|outTemp", use, re.I)
                )
        if outside:
            e.profile["roles"]["outside"] = "E15"
        e.lines.append(
            "Outside  "
            + (
                "E15 explicitly associated"
                if outside
                else "E15 unassigned · check E8 weather temperature at runtime"
            )
        )

    def climate(self, e):
        native = self.line(374, 395)
        if (
            not self.require(native, "createCardElement", "thermostat", "weather")
            or not {"E8", "E9"} <= self.refs(native)
            or self.refs(self.line(439)) != {"E14"}
            or "E9" not in self.refs(self.line(442, 444))
        ):
            e.add(
                "Thermostat",
                "L374–395 native cards or L439/442–444 independent indoor and mode sources",
            )
        else:
            e.lines.append(
                "Thermostat  native E9 · independent indoor E14 · capability-gated adjustment"
            )

    def telemetry(self, e):
        for first, last, alias in [
            (432, 432, "E10"),
            (433, 433, "E11"),
            (436, 436, "E12"),
            (437, 438, "E13"),
            (446, 446, "E17"),
        ]:
            if self.refs(self.line(first, last)) != {alias}:
                e.add("Vehicle", f"L{first} {alias} source mismatch")
        formula = self.line(434)
        cmp = re.findall(r"(>=?)\s*(\d+(?:\.\d+)?|\.\d+)\b(?=\s*[?):;&|,])", formula)
        binary = re.search(rf"\b(?:const|let|var)\s+({IDENT})\s*=", self.line(433))
        if (
            not self.require(self.line(433), rf"===?\s*{Q}on{Q}")
            or len(cmp) != 1
            or not re.search("charg", formula, re.I)
            or "?" not in formula
            or not self.require(self.line(435), "kw|watt|1000|toFixed|round")
        ):
            e.add(
                "Vehicle",
                "L433–435 binary on, numeric threshold, labels or display conversion",
            )
            return
        operator, raw = cmp[0]
        value = float(raw)
        if operator == ">=" and value == 0:
            e.add("Vehicle", "ambiguous zero-power charging state")
            return
        connected = binary and re.search(
            rf"(?<![!\w]){re.escape(binary[1])}\s*\?\s*{Q}(?:connected|plugged(?: in)?|vehicle connected|plugged-in){Q}",
            formula,
            re.I,
        )
        e.profile.update(
            threshold={"operator": operator, "value": value},
            link="connected" if connected else "indicator",
            positive="on",
        )
        e.lines.append(
            "Vehicle  E10 raw power "
            + operator
            + " "
            + str(value)
            + " · E11 "
            + e.profile["link"]
            + " · E12 % · E13 range · E17 direct"
        )

    def theme(self, settings, e):
        lines = [""] + settings.splitlines()

        def span(a, b):
            return "\n".join(lines[a : b + 1])

        defaults = span(5, 5)
        if not self.require(
            defaults,
            rf"mode\s*:\s*{Q}auto{Q}",
            r"lightStart\s*:\s*(?:420|7\s*\*\s*60)\b",
            r"darkStart\s*:\s*(?:1140|19\s*\*\s*60)\b",
            r"freeze",
        ):
            e.add("Theme writer", "L5 verify frozen auto 420/1140 minute defaults")
        if not (
            self.require(span(6, 7), "isInteger", r"\b15\b", "lightStart", "darkStart")
            and self.require(span(16, 16), "effectiveTheme")
            and self.require(
                span(24, 30),
                r"\.\.\.[\w$]+\s*,\s*\.\.\.[\w$]+",
                "lightStart",
                "darkStart",
                "false",
                "true",
            )
            and self.require(span(32, 33), "subscribe", "reset", r"\bset\s*\(")
            and self.require(self.line(480, 487), r"\.set\s*\(")
            and self.require(self.line(517, 518), r"\bmode\b", r"\breset\b")
        ):
            e.add(
                "Theme writer",
                "guarded patch writer, schedule, subscription or reset shape",
            )
        if "Theme writer" not in e.issues:
            e.profile["theme"] = "minutes"
            e.lines.append(
                "Display  get · set(patch) · reset · subscribe · 07:00–19:00 minutes"
            )


def analyze(found, config):
    """Only production path. A failed pin can never fall back to generic parsing."""
    e = Evidence()

    def verified(k):
        data = found.get(k, "").encode()
        return (len(data), m.sha(data)) == m.PINS[k]

    if not verified("home"):
        for area in (
            "Entity bindings",
            "Service contracts",
            "Christmas management",
            "Thermostat",
            "Vehicle",
            "Artwork",
            "Theme writer",
        ):
            e.add(area, "pinned Home unavailable")
        return e
    source = found["home"]
    try:
        view = Installed(source)
    except Exception:
        for area in (
            "Entity bindings",
            "Christmas management",
            "Service contracts",
            "Thermostat",
            "Vehicle",
            "Artwork",
            "Theme writer",
        ):
            e.add(area, "pinned inventory or domain mismatch")
        return e
    e.profile.update(source_sha256=m.sha(source.encode()), contract="wd08b.4a")
    for area, fn in (
        ("Entity bindings", view.groups),
        ("Service contracts", view.handlers),
        ("Thermostat", view.climate),
        ("Vehicle", view.telemetry),
    ):
        try:
            fn(e)
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            e.add(area, "unsupported pinned structure")
    if verified("settings") and verified("bridge"):
        view.theme(found["settings"], e)
    else:
        e.add("Theme writer", "settings or bridge fingerprint mismatch")
    artwork(Text(source), config, e, original=True)
    return e
