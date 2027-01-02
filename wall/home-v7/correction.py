"""WD-08C only. Owner-run after approval. Never writes Lovelace or starts a job."""

import os
from pathlib import Path
import re
import stat
import sys
import time
from urllib.parse import unquote, urlsplit

import migrate as m
import recovery as rc

# recovery imports the reviewed WD-00 modules from this release.
from artifacts import (
    absolute_dir,
    atomic_bytes,
    atomic_json,
    private_dir,
    private_file,
    disjoint,
)
from deployment import Deployment, shared_lock, unit_argv
from images import verify_local
from qualification import observe
from system_recovery import verify_program
from transaction import Transaction, locked, model_hash

BASE = {
    m.ENTRY: "db4fa6685c492cc4ca0dd823e254e58a3ff16641c0cc4e3eb793851c6c511563",
    m.MAIN: "d27d487d867d8d765448007adf5cc90d5544bfa2d57a47e9d85f35eeb893b833",
}
OLD = "/local/" + m.ENTRY + "?v=" + BASE[m.ENTRY][:12]
KEYS = [m.DASH, m.RES, "www/" + m.MAIN, "www/" + m.ENTRY]


def load(root, name):
    return m.parse(m.read(root, name))


def panel(config):
    views = load(config, m.DASH)["data"]["config"]["views"]
    paths = [str(v.get("path", i)) for i, v in enumerate(views)]
    m.check(
        len(set(paths)) == len(views) == 6
        and all(re.fullmatch("[a-zA-Z0-9_-]+", p) for p in paths),
        "route drift",
    )
    expected = [
        {"custom:russell-wall-calendar"},
        {m.HOME},
        {"custom:russell-music-v01-card", "custom:russell-music-v02-card"},
        {"iframe"},
        {"custom:russell-wall-whitewater"},
        {"custom:russell-chores-family"},
    ]
    routes = ["/wall-integration-test/" + p for p in paths]
    for i, v in enumerate(views):
        (shell,) = v["cards"]
        card = shell["card"]
        m.check(
            (v.get("type") == "panel" or v.get("panel") is True)
            and v.get("subview", False) is (i != 0)
            and shell["type"] == m.SHELL
            and shell["routes"] == routes
            and card["type"] in expected[i],
            "panel contract",
        )
        if i == 1:
            profile = card["bindings"]
            m.check(
                profile["version"] == 2
                and profile["theme"] == "minutes"
                and m.original_image(profile["art"]),
                "installed bindings",
            )
        if i == 4:
            kiosk = card["kiosk_card"]
            m.check(
                kiosk["type"] == "iframe"
                and kiosk["url"]
                and re.fullmatch(
                    r"(?:dock-clearance=\d{1,3})?", urlsplit(kiosk["url"]).fragment
                ),
                "kiosk fragment needs review",
            )


def resource(store):
    items = store["data"]["items"]
    matches = [
        item
        for item in items
        if unquote(urlsplit(item["url"]).path).split("/")[-1] in BASE
    ]
    m.check(
        len(items) == 60 and len(matches) == 1, "expected only the existing v7 entry"
    )
    item = matches[0]
    m.check(
        item.get("id")
        and sum(r.get("id") == item["id"] for r in items) == 1
        and item.get("res_type", item.get("type")) == "module",
        "registration identity",
    )
    return item


def meta(path):
    s = path.stat()
    return dict(
        mode=stat.S_IMODE(s.st_mode),
        owner=(s.st_uid, s.st_gid),
        xattrs={k: os.getxattr(path, k) for k in os.listxattr(path)},
    )


def proof_dir(case, proof):
    m.check(
        re.fullmatch("restore-[a-zA-Z0-9_-]+", proof["restored"])
        and re.fullmatch("[0-9a-f]{64}", proof["snapshot"]),
        "checkpoint identity",
    )
    # Restic can restore the config directory's own mode and owner. The
    # enclosing case is always root-only. Verify the original member metadata.
    directory = absolute_dir(case / proof["restored"])
    m.check(
        proof["digests"] == {k: m.sha(m.read(directory, k)) for k in KEYS},
        "checkpoint drift",
    )
    return directory


def baseline(config):
    panel(config)
    m.check(resource(load(config, m.RES))["url"] == OLD, "baseline resource")
    for name, digest in BASE.items():
        key = "www/" + name
        m.check(
            m.sha(m.read(config, key)) == digest
            and meta(config / key)["mode"] == 0o644,
            "baseline module or mode",
        )


def inventory(config, prior, files, url):
    # An interrupted pair may contain either reviewed digest. Nothing else.
    m.coverage(config, prior, [m.DASH])
    original = load(prior, m.RES)
    current = load(config, m.RES)
    active = resource(current)["url"]
    m.check(active in (OLD, url), "unexpected version")
    resource(original)["url"] = active
    m.check(original == current, "unrelated resource drift")
    m.check(meta(config / m.RES) == meta(prior / m.RES), "resource metadata")
    changed = set()
    for name, data in files.items():
        key = "www/" + name
        present = m.read(config, key)
        m.check(meta(config / key) == meta(prior / key), "module metadata")
        if present == data:
            changed.add(name)
        else:
            m.check(m.sha(present) == BASE[name], "module drift")
    return changed, active


def step(config, case, revision, files, host, receipt, rollback=False):
    url = "/local/" + m.ENTRY + "?v=" + m.sha(files[m.ENTRY])[:12]
    identity = dict(revision=revision, inode=receipt["inode"], container=receipt["id"])
    if not (case / "before.json").exists():
        m.check(not rollback, "no pre-change proof")
        baseline(config)
        dest, proof = rc.restore_members(config, case, KEYS, receipt, host)
        baseline(dest)
        atomic_json(case / "before.json", dict(identity=identity, proof=proof))
    before = load(case, "before.json")
    m.check(before["identity"] == identity, "release or installed Core drift")
    prior = proof_dir(case, before["proof"])
    baseline(prior)

    def readback():
        return inventory(config, prior, files, url)

    changed, active = readback()
    if rollback and not (case / "rollback.json").exists():
        atomic_json(case / "rollback.json", identity)
    m.check(
        rollback or not (case / "rollback.json").exists(), "rollback already selected"
    )
    direction = "reverted" if rollback else "installed"
    target = OLD if rollback else url
    desired = set() if rollback else set(files)
    technical = direction + ".json"
    closed = direction + "-recovery.json"
    if (case / technical).exists():
        m.check((changed, active) == (desired, target), "post-readback drift")
    else:
        m.check(
            rollback or active == OLD or changed == desired,
            "resource switched before files",
        )
        for name in (m.MAIN, m.ENTRY):
            if (name in changed) == (name in desired):
                continue
            key = "www/" + name
            data = m.read(prior, key) if rollback else files[name]
            m.check(readback() == (changed, active), "concurrent change")
            atomic_bytes(config / key, data, **meta(prior / key))
            changed.symmetric_difference_update([name])
            m.check(readback() == (changed, active), "publication readback")
        if active != target:
            return (
                "FILES VERIFIED. Await separately approved resource update to " + target
            )
        if rollback:
            m.coverage(config, prior, [k for k in KEYS if k != m.RES])
        atomic_json(case / technical, dict(identity=identity, at=time.time()))
    marker = load(case, technical)
    m.check(marker["identity"] == identity, "technical identity")
    if not (case / closed).exists():
        if receipt["started"] <= marker["at"]:
            return "PASS " + direction + " readback. Await one later guarded job."
        dest, proof = rc.restore_members(config, case, KEYS, receipt, host)
        m.check(
            readback() == (desired, target)
            and proof["snapshot"] != before["proof"]["snapshot"],
            "closeout drift",
        )
        atomic_json(case / closed, dict(marker=marker, proof=proof))
    record = load(case, closed)
    m.check(record["marker"] == marker, "closeout identity")
    m.coverage(config, proof_dir(case, record["proof"]), KEYS)
    return (
        "PASS "
        + direction
        + " readback, encrypted recovery and timer. Physical review separate."
    )


class Enrolled(Deployment):
    def guard_argv(self):
        # The effective command must point at the enrolled copy, not this checkout.
        return [str(self.root / "program/wd00.py"), *super().guard_argv()[1:]]


def guarded(root, site, host):
    journal = root / "transaction.json"
    if journal.exists():
        m.check(
            load(root, journal.name)["phase"] in ("accepted", "rolled_back"),
            "WD-00 transaction",
        )
        # The last completed selection supersedes initial enrollment. A final
        # Compose file can legitimately retain the provisional config label.
        tx = Transaction(root, host)
        selected = tx.state["selection"]
        m.check(
            tx.plan["deployment"] == site and selected["pin"]["version"] == "2026.10.2",
            "WD-00 selected release",
        )
        verify_program(root / "program")
        Enrolled(root, host, tx.plan).check_units()
        info = tx.check_selected(
            selected, need_running=True, require_policy="unless-stopped"
        )
        proof = rc.receipt(tx.from_dir, host)
        m.check(
            proof == tx.state.get("backup")
            and proof["id"] == info["Id"]
            and proof["inode"] == selected["inode"],
            "WD-00 selected job",
        )
        return tx.from_dir, proof
    verify_program(root / "program")
    enrollment = m.parse(private_file(root / "enrollment.json").read_bytes())
    info, compose, config = observe(host, site["compose_owner"])
    m.check(
        str(config) == enrollment["config"]
        and str(compose) == site["compose"]
        and enrollment["pin"]["version"] == "2026.10.2"
        and m.sha(compose.read_bytes()) == enrollment["file"],
        "enrolled runtime drift",
    )
    deployment = Enrolled(root, host, {"from": enrollment, "deployment": site})
    deployment.check_units()
    m.check(
        model_hash(deployment.model(compose)) == enrollment["model"],
        "Compose model drift",
    )
    verify_local(host, enrollment["ref"], enrollment["pin"], identity=info["Image"])
    proof = rc.receipt(config, host)
    m.check(
        proof["id"] == info["Id"] and proof["inode"] == enrollment["inode"],
        "guarded job belongs to another runtime",
    )
    return config, proof


def main():
    os.umask(0o077)
    revision, action = sys.argv[1:]
    m.check(
        os.geteuid() == 0
        and action in ("update", "rollback")
        and not os.getenv("WD08_RECEIPT"),
        "authorized WD-00 operator required",
    )
    files = m.candidate(revision)
    root = private_dir(rc.site_root())
    work = private_dir(m.ROOT.parents[2])
    m.check(
        work == Path.home() / (".wd08c-" + revision) and disjoint(work, root),
        "private release directory",
    )
    case = work / "case"
    case.mkdir(mode=0o700, exist_ok=True)
    private_dir(case)
    with locked(root):
        site = m.parse(private_file(root / "site.json").read_bytes())
        argv = unit_argv(rc.Host().unit_property(site["backup_unit"], "ExecStart"))
        m.check(len(argv) == 7 and argv[3] == "--socket", "guard command")
        host = rc.Host(argv[4])
        with shared_lock(Path(site["shared_lock"])):
            config, proof = guarded(root, site, host)
            m.check(disjoint(config, work), "private evidence location")
            message = step(
                config, case, revision, files, host, proof, action == "rollback"
            )
            m.check(rc.receipt(config, host) == proof, "job changed during operation")
    print(message)


if __name__ == "__main__":
    try:
        main()
    except m.Stop as error:
        sys.exit("BLOCKED " + str(error))
    except Exception:  # noqa: BLE001 - never expose private paths, handles or data
        sys.exit(
            "BLOCKED release, WD-00 safeguards, protected inputs or recovery check"
        )
