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


def artwork(t, config, e):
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


def analyze(found, config):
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
