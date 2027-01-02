"""Owner-local WD-08B.5a. Default never writes to HA or invokes backup tools."""

import os
from pathlib import Path
import re
import sys
import time

import inspect_v6 as iv
import migrate as m
import recovery as rc

AREAS = (
    "Entity bindings",
    "Service contracts",
    "Christmas management",
    "Thermostat",
    "Vehicle",
    "Artwork",
    "Theme writer",
)


def private(path):
    m.check(
        path.is_absolute()
        and path.resolve() == path
        and path.is_dir()
        and path.stat().st_uid == os.getuid()
        and path.stat().st_mode & 0o077 == 0,
        "owner-private directory required",
    )


def protect(case, config):
    private(case.parent)
    m.check(
        case.parent.parent == Path.home().resolve()
        and re.fullmatch(r"\.wd08b\.[a-zA-Z0-9]{8}", case.parent.name)
        and case.name == "case"
        and not case.is_relative_to(config.resolve())
        and not any(
            (p / ".git").is_file()
            or (p / ".git" / "HEAD").exists()
            or p.name in ("www", "public_html")
            for p in case.parents
        ),
        "dedicated private workspace outside configuration and Git required",
    )


def save(case, name, obj):
    data = m.encode(obj)
    with os.fdopen(
        os.open(case / name, os.O_WRONLY | os.O_EXCL | os.O_CREAT, 0o600), "wb"
    ) as out:
        out.write(data)
    m.check(m.read(case, name) == data, "private write readback")


def runtime(config, restored, aliases, profile):
    """Optional authorized, offline HA recorder copy only. No current HA DB."""
    import sqlite3
    from contextlib import closing

    db = restored / "home-assistant_v2.db"
    m.check(
        db.is_absolute()
        and db.resolve() == db
        and db.is_file()
        and db.stat().st_nlink == 1
        and not db.is_relative_to(config.resolve())
        and not any(
            os.path.lexists(str(db) + suffix) for suffix in ("-wal", "-journal", "-shm")
        ),
        "require standalone offline recorder",
    )
    roles = profile.get("roles", {})
    result = []
    with closing(
        sqlite3.connect(db.as_uri() + "?immutable=1&mode=ro", uri=True)
    ) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA query_only=ON")
        for role in (
            "climate",
            "indoor",
            "range",
            "battery",
            "power",
            "link",
            "charger",
        ):
            alias = roles.get(role)
            if alias not in aliases:
                continue
            row = conn.execute(
                """SELECT a.shared_attrs, s.state FROM states AS s
            JOIN states_meta AS sm ON sm.metadata_id=s.metadata_id
            JOIN state_attributes AS a ON a.attributes_id=s.attributes_id
            WHERE sm.entity_id=? ORDER BY s.last_updated_ts DESC LIMIT 1""",
                (aliases[alias],),
            ).fetchone()
            if not row:
                continue
            attr = m.parse(row[0])
            unit = attr.get("unit_of_measurement", attr.get("temperature_unit"))
            facts = [unit] if unit in ("°C", "°F", "W", "kW", "km", "mi", "%") else []
            if role == "climate":
                facts.extend(
                    k
                    for k in (
                        "min_temp",
                        "max_temp",
                        "target_temp_step",
                        "hvac_modes",
                        "temperature",
                        "current_temperature",
                    )
                    if k in attr
                )
            if role == "charger":
                facts.append("direct state")
            if role == "link":
                facts.append("binary" if row[1] in ("on", "off") else "unknown")
            result.append(alias + "=" + "/".join(facts or ["unknown"]))
    return " ".join(result)


def qualify(config, case, revision, restored=None):
    status = {}
    issues = []

    def mark(area, reason="", level="FAIL"):
        status[area] = level if reason else "PASS"
        if reason:
            issues.append(area + " — " + reason)

    files = {}
    try:
        files = m.candidate(revision)
        mark("Candidate integrity")
    except Exception:
        mark("Candidate integrity", "revision, clean checkout or module pair mismatch")
    found = {}
    items = []
    try:
        items = m.parse(m.read(config, m.RES))["data"]["items"]
        found, errors = m.scan(config, items)
    except Exception:
        errors = ["resource store missing or invalid"]
    for area, keys in [
        ("Home v6 identity", ("home", "fallback")),
        ("Theme identity", ("settings", "bridge")),
        ("Loaders", ("calendar", "whitewater")),
        ("Retained dock resources", ("dock1", "dock2", "dock3")),
    ]:
        absent = [k for k in keys if k not in found]
        mark(
            area, "missing, changed or duplicate " + ",".join(absent) if absent else ""
        )
    if any(os.path.lexists(config / "www" / k) for k in (m.ENTRY, m.MAIN)):
        errors.append("v7 destination occupied")
    mark("Resource collisions", ", ".join(errors))
    before = None
    try:
        before = m.parse(m.read(config, m.DASH))["data"]["config"]
        m.transform(before, {})
        mark("Dashboard compatibility")
        mark("Navigation")
    except Exception:
        mark(
            "Dashboard compatibility",
            "six panels, original direct stacks, paths or restrictions changed",
        )
        mark(
            "Navigation",
            "cannot validate direct wrappers and default Calendar",
            "BLOCKED",
        )
    ev = iv.analyze(found, config)
    profile = ev.profile
    for area in AREAS:
        reasons = ev.issues.get(area, [])
        unsupported = any(
            any(
                term in reason
                for term in (
                    "unsupported",
                    "unverified",
                    "unknown callService",
                    "remote img",
                    "mixed actions",
                    "ambiguous",
                    "unmatched confirmation",
                    "explicit departure",
                )
            )
            for reason in reasons
        )
        mark(
            area,
            " / ".join(reasons),
            "BLOCKED" if unsupported or "home" not in found else "REVIEW",
        )
    mark(
        "Control source",
        ""
        if not (set(ev.issues) - {"Artwork"})
        else "resolve indicated pinned source checks",
        "BLOCKED",
    )
    aliases = {}
    if "home" in found:
        try:
            aliases = m.extract_home(found["home"])
        except Exception:
            pass
    ids = {k: aliases[v] for k, v in profile.get("roles", {}).items() if v in aliases}
    key = None
    if not issues:
        try:
            bound = m.bindings(profile, m.extract(found), found["home"], config)
            after = m.transform(before, bound)
            m.partial(before, items, after, before, items, None)
            key = m.plan_key(before, items, profile, files)
        except Exception:
            mark("Private plan", "incompatible contract, interface or transform")
    if "Private plan" not in status:
        mark(
            "Private plan",
            "" if key else "no installable configuration until source checks pass",
            "BLOCKED",
        )
    mark(
        "Rollback inputs",
        ""
        if before
        and len(items) == 59
        and found.keys() == m.PINS.keys()
        and status["Navigation"] == "PASS"
        and not errors
        else "original stores or dependencies incomplete",
        "BLOCKED",
    )
    if isinstance(profile.get("artwork"), dict) and "remote" in profile["artwork"]:
        mark(
            "Artwork approval",
            "confirm original host trust, provider rights and direct anonymous image policy before staging",
            "REVIEW",
        )
    # The following evidence may be absent without suppressing source checks.
    try:
        rc.receipt(config, rc.Host())
        mark("Backup job and timer")
    except Exception:
        mark(
            "Backup job and timer",
            "WD-00 receipt or successful unit and timer evidence inaccessible or invalid",
            "REVIEW",
        )
    try:
        m.coverage(config, restored, rc.targets(profile))
        mark("Recovery evidence")
    except Exception:
        mark(
            "Recovery evidence",
            "no matching restored stores with metadata",
            "REVIEW",
        )
    mark(
        "Backup coverage",
        "WD-00 HA selector applies, verify archive membership at checkpoints including both new modules",
        "REVIEW",
    )
    history = ""
    if restored and status["Recovery evidence"] == "PASS":
        try:
            history = runtime(config, restored, aliases, profile)
        except Exception:
            pass
    if history:
        ev.lines.append("Historical attributes only  " + history)
    mark(
        "Runtime",
        "verify session grants, services, °C bounds/step, outside temperature, power units, connection and direct E17 state"
        + ("" if history else " (no eligible offline recorder)"),
        "REVIEW",
    )
    try:
        protect(case, config)
        case.mkdir(mode=0o700)
        save(
            case,
            "candidate.json",
            dict(revision=revision, profile=profile, ids=ids, key=key),
        )
        mark("Private candidate")
        mark("Candidate completeness", "" if key else "partial results only", "BLOCKED")
    except Exception:
        mark("Private candidate", "new private workspace required")
        key = None
    print("WD-08B.5a QUALIFICATION")
    if status["Candidate integrity"] == "PASS" and re.fullmatch(
        "[a-f0-9]{40}", revision
    ):
        print("Reviewed candidate       ", revision)
    for label, value in status.items():
        print(f"{label:26} {value}")
    print("Installation readiness    " + ("REVIEW" if key else "BLOCKED"))
    print("Bounded structural evidence")
    for line in ev.lines:
        print(line[:1200])
    print("Outstanding items")
    for issue in issues:
        print("- " + issue)
    return bool(key)


def follow(mode, config, case, revision):
    protect(case, config)
    private(case)
    files = m.candidate(revision)
    candidate = m.parse(m.read(case, "candidate.json"))
    m.check(
        candidate["revision"] == revision and candidate["key"],
        "complete qualified candidate required",
    )
    profile, key = candidate["profile"], candidate["key"]

    def run(action, restore=None):
        return m.process(
            action, config, files, profile, case / "bundle", key, restore, iv.analyze
        )

    if mode in ("stage", "stage-approved-image"):
        remote = (
            isinstance(profile.get("artwork"), dict) and "remote" in profile["artwork"]
        )
        m.check(
            not remote or mode == "stage-approved-image",
            "owner approval of original image required",
        )
        m.check(not os.path.lexists(case / "bundle"), "private stage already exists")
        run("baseline")
        dest, proof = rc.checkpoint(config, case, profile)
        run("stage", dest)
        save(case / "bundle", "checkpoint.json", proof)
        print("PASS targeted pre-change checkpoint and private rollback bundle")
    elif mode == "check":
        proof = m.parse(m.read(case / "bundle", "checkpoint.json"))
        m.check(
            re.fullmatch(r"restore-[a-zA-Z0-9_-]+", proof["restored"]),
            "checkpoint path",
        )
        run("check")
        m.check(
            proof["digests"]
            == {k: m.sha(m.read(config, k)) for k in rc.targets(profile)}
            and re.fullmatch("[a-f0-9]{64}", proof["snapshot"]),
            "checkpoint drift",
        )
        m.coverage(config, case / proof["restored"], rc.targets(profile))
        rc.receipt(config, rc.Host())
        print("PASS original configuration, rollback files and empty module paths")
    elif mode == "rollback":
        changed, added, present = run(mode)
        print("PASS scoped rollback inventory")
        print(
            "Restore original dashboard",
            changed,
            " Remove added registration",
            added,
            " Verified modules",
            ",".join(present) or "none",
        )
    elif mode in ("installed", "rolled"):
        run(mode)
        print("PASS", mode, "readback")
    elif mode == "accepted":
        run("installed")
        save(case, "acceptance.json", dict(at=time.time(), key=key))
        print("Recorded explicit owner acceptance")
    elif mode == "final":
        run("installed")
        m.check(
            m.parse(m.read(case, "acceptance.json"))["key"] == key,
            "acceptance identity",
        )
        dest, proof = rc.checkpoint(config, case, profile, True)
        run("final", dest)
        save(case, "closeout.json", proof)
        print(
            "PASS post-acceptance guarded job, targeted restore, live readback and timer"
        )
    else:
        raise m.Stop("invalid phase")


def main():
    os.umask(0o077)
    revision, *args = sys.argv[1:]
    config = Path.home() / "HomeAssistant/config"
    case = m.ROOT.parents[2] / "case"
    m.check(len(args) <= 1, "phase")
    if args:
        follow(args[0], config, case, revision)
    else:
        pre = os.getenv("WD08_RESTORED_CONFIG")
        return 0 if qualify(config, case, revision, Path(pre) if pre else None) else 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except m.Stop as exc:
        print("BLOCKED", exc)
        sys.exit(1)
    except Exception:
        print(
            "BLOCKED missing or incompatible private evidence, revision or recovery command"
        )
        sys.exit(1)
