"""Read WD-00 local evidence. Only an approved targeted verification may contact Restic."""

import os
from pathlib import Path
import re
import sys
import tempfile
import time

import migrate as m

sys.path.insert(0, str(m.ROOT.parents[1] / "tools/wd00"))
from host import Host  # noqa: E402
import snapshots  # noqa: E402

PREFIX = "/home-assistant/config/"


def targets(profile, post=False):
    keys = [m.DASH, m.RES]
    art = profile.get("artwork")
    if isinstance(art, dict) and "path" in art:
        keys.append("www/" + art["path"][7:])
    if post:
        keys.extend(["www/" + m.ENTRY, "www/" + m.MAIN])
    return keys


def site_root():
    # The installed WD-00 drop-in contains the fixed guard entrypoint.
    if os.getenv("WD00_ROOT"):
        return Path(os.environ["WD00_ROOT"])
    matches = []
    for path in Path("/etc/systemd/system").glob("*.service.d/wd00.conf"):
        if path.is_symlink() or path.stat().st_uid != 0:
            continue
        hit = re.search(
            r"^ExecStart=/\S+/wd00.py --root (/\S+) --socket /\S+ guard backup$",
            path.read_text(),
            re.M,
        )
        if hit:
            matches.append(Path(hit[1]))
    m.check(len(matches) == 1, "one WD-00 installation required")
    return matches[0]


def receipt(config, host):
    # Authorized operator may have a private copy of just the latest successful
    # receipt and unit names. Ignore unrelated fields.
    if os.getenv("WD08_RECEIPT"):
        record = Path(os.environ["WD08_RECEIPT"])
        m.check(record.stat().st_mode & 0o077 == 0, "private receipt required")
        unit = os.environ["WD08_UNIT"]
        timer = os.environ["WD08_TIMER"]
    else:
        root = site_root()
        record = root / "backup-receipt.json"
        site = m.parse(m.read(root, "site.json"))
        unit, timer = site["backup_unit"], site["backup_timer"]
    proof = m.parse(m.read(record.parent, record.name))
    stat = config.stat()
    m.check(
        proof["inode"] == [stat.st_dev, stat.st_ino]
        and re.fullmatch("[a-f0-9]{64}", proof["id"])
        and 0 < proof["started"] < proof["ended"] <= time.time(),
        "receipt identity or interval",
    )
    m.check(
        re.fullmatch(r"[\w][\w@.-]*\.service", unit)
        and re.fullmatch(r"[\w][\w@.-]*\.timer", timer),
        "unit names",
    )

    def prop(u, k):
        return host.unit_property(u, k).strip()

    host.run("systemctl", "is-enabled", "--quiet", timer, timeout=10)
    m.check(
        prop(timer, "Unit") == unit
        and prop(timer, "ActiveState") == "active"
        and "03:00:00" in prop(timer, "TimersCalendar")
        and prop(timer, "NextElapseUSecRealtime") not in ("", "n/a", "0")
        and prop(unit, "Result") == "success"
        and prop(unit, "ActiveState") == "inactive"
        and prop(unit, "ExecMainStatus") == "0",
        "job or timer evidence",
    )
    return proof


def checkpoint(config, case, profile, post=False, host=None):
    host = host or Host()
    proof = receipt(config, host)
    if post:
        # Acceptance is a separate human gate. The job must follow it.
        accepted = m.parse(m.read(case, "acceptance.json"))
        m.check(
            proof["started"] > accepted["at"],
            "need one successful post-acceptance backup",
        )
    return restore_members(config, case, targets(profile, post), proof, host)


def restore_members(config, case, keys, proof, host):
    """Use a previously gated guarded-job receipt for an exact private comparison."""
    required = snapshots.HA_FILES | {PREFIX + k for k in keys}
    identifier = snapshots.discover(
        host, proof, required=required, snapshot=os.getenv("WD08_SNAPSHOT") or None
    )
    dest = Path(tempfile.mkdtemp(prefix="restore-", dir=case))
    includes = [s for key in keys for s in ("--include", "/" + key)]
    host.run(
        "restic",
        "restore",
        identifier + ":" + PREFIX.rstrip("/"),
        "--target",
        dest,
        "--verify",
        *includes,
        timeout=1800,
    )
    m.coverage(config, dest, keys)
    m.check(receipt(config, host) == proof, "backup changed during verification")
    return dest, dict(
        snapshot=identifier,
        receipt=m.sha(m.encode(proof)),
        restored=dest.name,
        digests={k: m.sha(m.read(dest, k)) for k in keys},
    )
