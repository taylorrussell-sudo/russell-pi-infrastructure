"""WD-08B.3. Read-only by default. Only stage writes, to a NEW private directory."""

import argparse
import base64
import copy
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote_to_bytes, urlsplit

ROOT = Path(__file__).resolve().parent
DASH = ".storage/lovelace.wall_integration_test"
RES = ".storage/lovelace_resources"
MAIN = "russell-wall-v7.js"
ENTRY = "production-v7.js"
V6 = "custom:russell-home-layout-v6-card"
SHELL = "custom:russell-wall-v7"
HOME = "custom:russell-home-layout-v7-card"
PINS = {
    "home": (40515, "95e54473ef0d9c60783f9ae4e571cd542b6aa6271c5e56109163d3ba4ec3d97b"),
    "fallback": (
        33020,
        "31333538c9ce8e064b75a637f8089844a55739fb40545092dda0141fc241a76b",
    ),
    "settings": (
        2908,
        "14f9c6bc4c3c984bba9e70ed03d3ea83d8d625d08aaec850b6ec10f4f73342d9",
    ),
    "bridge": (
        6893,
        "856ba22581ab78a7d8cba539c3eb232111fe31972301ef4b3afda45c41c7239c",
    ),
    "dock1": (5111, "9641ad32c2710a3b90385ace612634deb4c02c36b63b772b034b1f97b80bc41d"),
    "dock2": (5093, "25923175dc83cc0d2c785c0aeb697f076a2955fba2465cf2a5e9806ac865a3f9"),
    "dock3": (5372, "13ab7766b2ba8d9943f157099e066228ed8d61e98edab8fba4a8ce9cf57a0de4"),
    "calendar": (
        8857,
        "c9c91fd97ffa7ab7758f248556b14650ec7a4dc4eb67877de77ab8b0f21d6fcd",
    ),
    "whitewater": (
        15773,
        "54662b7d35a2e18126e2a3cafe29842f175707f3739ed3b2487170ac8da7f8d8",
    ),
}
LITERAL = re.compile(
    r"""['"`]((?:sensor|binary_sensor|climate|light|fan|switch|script|button|weather|lock|select|input_boolean|input_number|automation)\.[a-z0-9_]+)['"`]"""
)
ORDER = "light light switch light light switch switch weather climate sensor binary_sensor sensor sensor sensor sensor switch sensor script script script script".split()
TILES = "desk patio fan tree spark".split()
SCRIPTS = "christmas warm frost departure".split()
ROLES = dict(
    zip(
        TILES
        + [
            "weather",
            "climate",
            "battery",
            "range",
            "power",
            "link",
            "charger",
            "radon",
        ]
        + SCRIPTS,
        "light light switch light light weather climate sensor sensor sensor binary_sensor sensor switch script script script script".split(),
        strict=True,
    )
)


class Stop(Exception):
    pass


def check(value, label):
    if not value:
        raise Stop(label)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def unique(pairs):
    obj = dict(pairs)
    check(len(obj) == len(pairs), "duplicate field")
    return obj


def parse(data):
    return json.loads(
        data,
        object_pairs_hook=unique,
        parse_constant=lambda _: check(False, "invalid JSON"),
    )


def encode(obj):
    return json.dumps(obj, separators=(",", ":"), allow_nan=False).encode()


def read(root, relative):
    path = root / relative
    check(
        path.resolve() == path.absolute()
        and path.is_file()
        and path.stat().st_nlink == 1,
        "required regular file",
    )
    return path.read_bytes()


def candidate(revision):
    def git(*args):
        return (
            subprocess.check_output(
                ["git", "--no-optional-locks", *args],
                cwd=ROOT,
                stderr=subprocess.DEVNULL,
            )
            .decode()
            .strip()
        )

    check(
        re.fullmatch("[a-f0-9]{40}", revision)
        and git("rev-parse", "HEAD") == revision
        and not git("status", "--porcelain", "--", "."),
        "reviewed clean commit",
    )
    files = {name: read(ROOT, "frontend/" + name) for name in (MAIN, ENTRY)}
    check(
        read(ROOT, "SHA256SUMS")
        == "".join(f"{sha(files[k])}  frontend/{k}\n" for k in sorted(files)).encode(),
        "candidate hashes",
    )
    check(
        f"./{MAIN}?v={sha(files[MAIN])[:12]}".encode() in files[ENTRY],
        "versioned module pair",
    )
    return files


def decode(url):
    header, body = url.split(",", 1)
    raw = unquote_to_bytes(body)
    return base64.b64decode(raw, validate=True) if ";base64" in header.lower() else raw


def resources(config, items):
    check(len(items) == 59, "baseline resource count")
    found = {}
    for obj in items:
        url = obj["url"]
        if url.startswith("data:"):
            data = decode(url)
            inline = True
        else:
            path = urlsplit(url).path
            check(
                not path.endswith(("/" + ENTRY, "/" + MAIN)),
                "candidate already registered",
            )
            if not url.startswith("/local/") or not path.endswith(".js"):
                continue
            check(
                re.fullmatch(r"/local/[A-Za-z0-9_./-]+", path)
                and ".." not in path
                and "//" not in path,
                "local module path",
            )
            data = read(config, "www/" + path[7:])
            inline = False
        identity = (len(data), sha(data))
        check(
            not re.search(rb"russell-(?:wall-v7|home-layout-v7-card)", data),
            "duplicate candidate definition",
        )
        matches = [k for k, v in PINS.items() if identity == v]
        if not matches:
            check(
                not re.search(
                    rb"""(?:customElements\.define\(\s*['"`]russell-(?:home-layout-v6-card|wall-calendar|wall-whitewater)|__russellWallThemeSettingsV1\s*=[^=])""",
                    data,
                ),
                "unreviewed conflicting resource",
            )
            continue
        key = matches[0]
        check(
            key not in found and inline == (key not in ("calendar", "whitewater")),
            "duplicate or misplaced dependency",
        )
        found[key] = data.decode()
    check(found.keys() == PINS.keys(), "fingerprints or missing dependency")
    return found


def extract(found):
    source = found["home"]
    ids = list(dict.fromkeys(LITERAL.findall(source)))
    check([v.split(".")[0] for v in ids] == ORDER, "literal inventory")
    for name, words in {
        "home": "callService entity_id confirm hass-more-info __russellWallThemeSettingsV1",
        "settings": "__russellWallThemeSettingsV1 russell-wall-theme-settings-v1 get set subscribe reset effectiveTheme lightStart darkStart",
        "bridge": "__russellWallThemeSettingsV1 subscribe",
    }.items():
        check(all(w in found[name] for w in words.split()), "interface markers")
    return {f"E{i + 1}": v for i, v in enumerate(ids)}


def bindings(profile, aliases, source, config):
    p = copy.deepcopy(profile)
    check(
        p.pop("source_sha256", None) == sha(source.encode()), "source review identity"
    )
    check(
        set(p)
        == set(
            "roles actions members theme group link positive states details age confirm artwork reviewed".split()
        ),
        "review fields",
    )
    check(
        p.pop("reviewed")
        == [
            "roles",
            "calls",
            "group",
            "measurements",
            "theme",
            "art",
            "other-resources",
        ],
        "source review",
    )
    mapping = p.pop("roles")
    check(mapping.keys() == ROLES.keys() | {"indoor"}, "role set")
    indoor = mapping.pop("indoor")
    ids = {key: aliases[value] for key, value in mapping.items()}
    if indoor != "current_temperature":
        ids["indoor"] = aliases[indoor]
    check(
        len(set(ids.values())) == len(ids)
        and all(v.split(".")[0] == ROLES.get(k, "sensor") for k, v in ids.items()),
        "ambiguous or incompatible roles",
    )
    check(
        all(
            ids[k][7:] not in ("turn_on", "turn_off", "toggle", "reload")
            for k in SCRIPTS
        ),
        "reserved script",
    )
    check(
        not any(
            "radon" in v for v in [ids["fan"], *[aliases[k] for k in p["members"]]]
        ),
        "radon must be read-only",
    )
    p["ids"] = ids
    members = [aliases[k] for k in p["members"]]
    check(
        members
        and len(set(members)) == len(members)
        and all(
            v.startswith(("light.", "switch.")) and v not in (ids["radon"], ids["fan"])
            for v in members
        ),
        "group members",
    )
    p["members"] = members
    check(
        p["theme"] in ("clock", "minutes")
        and p["group"] in ("any", "all")
        and p["link"] in ("connected", "charging")
        and p["positive"] in ("on", "off"),
        "measurement or theme contract",
    )
    check(
        set(p["actions"]) == set(TILES + SCRIPTS + ["members"])
        and all(
            value in (("start", "direct") if key in SCRIPTS else ("explicit", "toggle"))
            for key, value in p["actions"].items()
        ),
        "service contract",
    )
    for field, allowed in [("confirm", SCRIPTS), ("details", TILES)]:
        values = p[field]
        check(
            isinstance(values, list)
            and len(values) == len(set(values))
            and set(values) <= set(allowed),
            "detail or confirmation contract",
        )
    check("departure" in p["confirm"], "departure confirmation")
    check(
        p["age"].keys() == {"charger", "vehicle"}
        and all(type(v) is int and v > 0 for v in p["age"].values()),
        "freshness contract",
    )
    check(
        p["states"]
        and all(
            re.fullmatch("[a-zA-Z0-9 _-]{1,48}", k)
            and v in ("Charging", "Idle", "Standby", "Fault", "Disconnected")
            for k, v in p["states"].items()
        ),
        "state contract",
    )
    art = p.pop("artwork")
    if art == "omit":
        print("PASS artwork omitted by review (no remote load)")
    else:
        check(
            set(art) == {"path", "sha256"}
            and re.fullmatch(r"/local/[\w/-]+\.(png|webp|jpg)", art["path"], re.I)
            and re.search(
                r"""(?:^|[\s'"`=])""" + re.escape(art["path"]) + r"""(?=[\s'"`?]|$)""",
                source,
            ),
            "artwork reference",
        )
        data = read(config, "www/" + art["path"][7:])
        check(
            sha(data) == art["sha256"]
            and (
                data.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff"))
                or (data.startswith(b"RIFF") and data[8:12] == b"WEBP")
            ),
            "local artwork bytes",
        )
        p["art"] = art["path"]
    p["version"] = 1
    return p


def transform(before, bound):
    after = copy.deepcopy(before)
    views = after["views"]
    check(len(views) == 6, "view count")
    paths = []
    expected = [
        "custom:russell-wall-calendar",
        V6,
        None,
        "iframe",
        "custom:russell-wall-whitewater",
        None,
    ]
    contents = []
    for i, v in enumerate(views):
        check(
            (v.get("type") == "panel" or ("type" not in v and v.get("panel") is True))
            and not {"visible", "subview", "back_path"} & v.keys(),
            "panel or restriction drift",
        )
        path = v.get("path", str(i))
        check(
            re.fullmatch("[a-zA-Z0-9_-]+", path)
            and (not path.isdigit() or path == str(i)),
            "route",
        )
        paths.append("/wall-integration-test/" + path)
        check(len(v["cards"]) == 1, "panel nesting")
        stack = v["cards"][0]
        check(
            set(stack) == {"type", "cards"}
            and stack["type"] == "vertical-stack"
            and len(stack["cards"]) == 2,
            "stack nesting",
        )
        card, dock = stack["cards"]
        check(
            dock["type"] == "custom:navbar-card"
            and card["type"] not in ("custom:navbar-card", SHELL, HOME)
            and (not expected[i] or card["type"] == expected[i]),
            "content or navigation drift",
        )
        if i == 1:
            check(card == {"type": V6}, "unexpected Home settings")
        if i == 4:
            check(
                card["kiosk_card"]["type"] == "iframe"
                and card["kiosk_card"].get("url"),
                "missing kiosk configuration",
            )
        contents.append(card)
    check(len(set(paths)) == 6, "ambiguous paths")
    check(
        not any(path.endswith("/hass-unused-entities") for path in paths),
        "reserved route",
    )
    for i, v in enumerate(views):
        if i:
            v["subview"] = True
        inner = {"type": HOME, "bindings": bound} if i == 1 else contents[i]
        v["cards"] = [{"type": SHELL, "routes": paths, "card": inner}]
        if i != 1:
            check(inner == before["views"][i]["cards"][0]["cards"][0], "content drift")
    return after


def report(found, aliases):
    # Never output source snippets or arbitrary identifier/value strings.
    lines = found["home"].splitlines()
    for key, value in aliases.items():
        print(
            key,
            "lines",
            ",".join(str(i + 1) for i, line in enumerate(lines) if value in line),
        )
    # Supply bounded semantic hints from declarations, never labels or URLs.
    words = "desk patio light lights bathroom fan outdoor christmas tree kids twinkly morning departure range battery charging power charger grizzl radon climate weather indoor temperature thermostat cabin frost".split()
    for alias, value in aliases.items():
        match = next(x for x in LITERAL.finditer(found["home"]) if x.group(1) == value)
        left = found["home"][: match.start()].rsplit("\n", 1)[-1][-80:]
        right = found["home"][match.end() :].split("\n", 1)[0][:80]
        hints = [word for word in words if word in (left + " " + right).lower()]
        if hints:
            print(alias, "near", *hints)
    for name in ("home", "settings"):
        for n, line in enumerate(found[name].splitlines(), 1):
            if re.search(
                r"callService|hass-more-info|\.set\(|\.reset\(|confirm\(|<img|\.(?:png|jpg|webp)\b",
                line,
            ):
                names = re.findall(
                    r"\b(?:set_temperature|toggle|turn_on|turn_off|press|callService|confirm|entity_id|target|lightStart|darkStart|reset|set|hass-more-info|mode|weather|climate|light|switch|script|https|png|webp|jpg|img)\b",
                    line,
                )
                print(name, n, " ".join(sorted(set(names))))


def coverage(config, restored, files):
    check(
        restored and restored.resolve() != config.resolve(),
        "targeted restore evidence required",
    )
    for key in files:
        a, b = config / key, restored / key
        check(
            read(config, key) == read(restored, key) and not a.samefile(b),
            "restore content",
        )

        def meta(path):
            s = path.stat()
            return (
                s.st_mode,
                s.st_uid,
                s.st_gid,
                {k: os.getxattr(path, k) for k in os.listxattr(path)},
            )

        check(meta(a) == meta(b), "restore metadata")


def verify(before, items, after, current, registered, url, rolled=False):
    check(current == (before if rolled else after), "dashboard readback")
    if rolled:
        check(items == registered, "original registrations")
    else:
        additions = [r for r in registered if r.get("url") == url]
        check(
            len(additions) == 1
            and additions[0].get("res_type", additions[0].get("type")) == "module"
            and [r for r in registered if r.get("url") != url] == items,
            "resource readback",
        )


def plan_key(before, items, review, files):
    return sha(encode([before, items, review, {k: sha(v) for k, v in files.items()}]))


def stage(dest, config, files, before, items, after, key):
    check(
        not dest.is_relative_to(config)
        and not dest.is_relative_to(ROOT.parents[1])
        and not dest.exists(),
        "new private destination outside config and checkout required",
    )
    dest.mkdir(mode=0o700)
    for name, data in {
        "before.json": encode(before),
        "resources.json": encode(items),
        "after.json": encode(after),
        "plan": key.encode(),
        **files,
    }.items():
        with (dest / name).open("xb") as out:
            out.write(data)
        check(read(dest, name) == data, "staging readback")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", type=Path, default=Path.home() / "HomeAssistant/config")
    ap.add_argument("--revision", required=True)
    ap.add_argument("--review", type=Path)
    ap.add_argument("--restored", type=Path)
    ap.add_argument("--bundle", type=Path)
    ap.add_argument("--expect")
    ap.add_argument(
        "mode",
        choices=["preflight", "stage", "check", "installed", "final", "rolled"],
        nargs="?",
        default="preflight",
    )
    args = ap.parse_args()
    config = args.config.absolute()
    files = candidate(args.revision)
    url = "/local/" + ENTRY + "?v=" + sha(files[ENTRY])[:12]
    print("PASS candidate", url)
    current = parse(read(config, DASH))["data"]["config"]
    registered = parse(read(config, RES))["data"]["items"]
    before, items = current, registered
    later = args.mode not in ("preflight", "stage")
    if later:
        check(
            args.bundle
            and args.bundle.stat().st_mode & 0o077 == 0
            and not args.bundle.is_symlink(),
            "private bundle required",
        )
        before = parse(read(args.bundle, "before.json"))
        items = parse(read(args.bundle, "resources.json"))
    found = resources(config, items)
    aliases = extract(found)
    transform(before, {})
    print("PASS verified dependencies, six panels, direct content and rollback inputs")

    if args.review is None or not args.review.exists():
        report(found, aliases)
        if args.restored:
            coverage(config, args.restored, [DASH, RES])
            print("PASS original dashboard and registrations match restore")
        raise Stop("local semantic review required")
    check(
        args.review.stat().st_mode & 0o077 == 0
        and not args.review.is_symlink()
        and not args.review.resolve().is_relative_to(config / "www"),
        "private review file",
    )
    review = parse(args.review.read_bytes())
    bound = bindings(review, aliases, found["home"], config)
    after = transform(before, bound)
    key = plan_key(before, items, review, files)
    if args.mode != "preflight":
        check(args.expect == key, "preflight drift")
    if later:
        check(
            read(args.bundle, "plan") == key.encode()
            and read(args.bundle, "after.json") == encode(after)
            and all(read(args.bundle, k) == v for k, v in files.items()),
            "bundle drift",
        )
        verify(
            before,
            items,
            after,
            current,
            registered,
            url,
            args.mode in ("check", "rolled"),
        )
    targets = [DASH, RES]
    if "art" in bound:
        targets.append("www/" + bound["art"][7:])
    for k, v in files.items():
        path = "www/" + k
        if args.mode in ("installed", "final"):
            check(read(config, path) == v, "module readback")
            targets.append(path)
        elif args.mode != "rolled":
            check(not os.path.lexists(config / path), "candidate path occupied")
    print("PASS private contract and transformation")
    if args.mode in ("preflight", "stage", "final"):
        coverage(config, args.restored, targets)
        print("PASS targeted restored files and metadata")
    if args.mode == "stage":
        check(
            args.bundle
            and not os.path.lexists(args.bundle)
            and args.bundle.absolute() == args.bundle.resolve(),
            "fresh bundle path required",
        )
        stage(args.bundle.resolve(), config, files, before, items, after, key)
    print("PASS", args.mode, key)


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except Stop as e:
        print("FAIL", e)
        sys.exit(1)
    except Exception:
        print("FAIL inaccessible, invalid or incompatible local input")
        sys.exit(1)
