"""Bounded System-category payload and verified restore."""
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile
import time

from artifacts import atomic_bytes, atomic_json, hash_file, json_file, need, private_dir, private_file, tree_hash
from deployment import exchange
from snapshots import SYSTEM, discover, system_path

MAX_CONTROL_BYTES = 2 * 1024 * 1024


def install_program(host, source, revision, target):
    need(re.fullmatch(r"[0-9a-f]{40}", revision), "Use the full reviewed Git revision.")
    need(not target.exists(), "Use a fresh installation directory or verify the existing revision.")
    names = host.run("git", "-C", source, "ls-tree", "--name-only", f"{revision}:tools/wd00").decode().splitlines()
    names = sorted(name for name in names if re.fullmatch(r"[a-z][a-z0-9_]*\.py", name))
    need("wd00.py" in names, "Reviewed revision does not contain the WD-00 utility.")
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".install-") as temporary:
        directory = Path(temporary)
        hashes = {}
        for name in names:
            raw = host.run("git", "-C", source, "show", f"{revision}:tools/wd00/{name}")
            atomic_bytes(directory / name, raw, mode=0o700 if name == "wd00.py" else 0o600)
            hashes[name] = hash_file(directory / name)
        atomic_json(directory / "revision.json", {"revision": revision, "files": hashes})
        os.rename(directory, target)
    return verify_program(target)


def verify_program(program):
    program = private_dir(program)
    receipt = json_file(private_file(program / "revision.json"))
    need(re.fullmatch(r"[0-9a-f]{40}", receipt["revision"])
         and {entry.name for entry in program.iterdir()} == set(receipt["files"]) | {"revision.json"}
         and "wd00.py" in receipt["files"] and all(
             re.fullmatch(r"[a-z][a-z0-9_]*\.py", name)
             and hash_file(private_file(program / name)) == digest
             for name, digest in receipt["files"].items()), "Installed WD-00 source differs from its exact revision.")
    return receipt


def export_system(root, host, site):
    """Prepare only small control files before invoking the existing job."""
    from deployment import TOOL

    program = root / "program"
    need(TOOL == program / "wd00.py", "Run the enrolled copy of the WD-00 program.")
    receipt = verify_program(program)
    dropin = Path(site["dropin"])
    saved = private_file(root / "backup.conf")
    need(dropin.is_file() and hash_file(dropin) == hash_file(saved), "Installed backup drop-in differs.")
    sources = {
        **{f"program/{name}": program / name for name in (*receipt["files"], "revision.json")},
        "site.json": root / "site.json", "backup.conf": saved,
        "enrollment.json": root / "enrollment.json",
    }
    for name in ("backup-unit.txt", "backup-timer.txt", "removable.json"):
        if (root / name).exists():
            sources[name] = root / name
    if (root / "transaction.json").exists():
        sources["transaction.json"] = root / "transaction.json"
    for role in ("A", "B", "C"):
        path = root / f"receipt-{role}.json"
        if path.exists():
            sources[path.name] = path
    if "transaction.json" in sources:
        run = json_file(sources["transaction.json"])["plan"]["run"]
        need(re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", run), "Invalid control payload transaction.")
        for name in ("original", "rollback", "final", "candidate"):
            path = root / run / "support" / f"{name}.compose.yaml"
            sources[f"deployment/{path.name}"] = path
    recovery = {}
    for index, item in enumerate(site.get("recovery_inputs", ())):
        path = Path(item)
        info = path.lstat()
        need(path.resolve() == path and stat.S_ISREG(info.st_mode)
             and hash_file(path) == site["backup_inputs"][item],
             "An explicit backup recovery input differs from its reviewed file.")
        recovery[f"backup-inputs/{index}"] = {"path": item, "uid": info.st_uid, "gid": info.st_gid,
                                              "mode": stat.S_IMODE(info.st_mode), "size": info.st_size}
    need(sum(private_file(source).stat().st_size for source in sources.values())
         + sum(item["size"] for item in recovery.values()) <= MAX_CONTROL_BYTES,
         "WD-00 control payload exceeds its small allowlisted scope.")
    with tempfile.TemporaryDirectory(dir=root, prefix=".system-") as temporary:
        directory = Path(temporary)
        candidate = directory / "payload"
        candidate.mkdir(mode=0o700)
        for name, source in sources.items():
            target = candidate / name
            target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            shutil.copy2(source, target)
        for name, item in recovery.items():
            target = candidate / name
            target.parent.mkdir(exist_ok=True, mode=0o700)
            atomic_bytes(target, Path(item["path"]).read_bytes())
            need(hash_file(target) == site["backup_inputs"][item["path"]],
                 "A backup input changed during System export.")
        atomic_json(candidate / "manifest.json",
                    {"revision": receipt["revision"], "recovery_inputs": recovery, "files": {
                        name: hash_file(candidate / name) for name in (*sources, *recovery)}})
        target = root / "system-export"
        digest = tree_hash(candidate)
        if target.exists():
            exchange(target, candidate)
        else:
            os.rename(candidate, target)
        host.run("sync", "-f", root, timeout=30)
    return digest


def verify_system(root, host, site, receipt, *, snapshot=None, restore_timeout=1800, **options):
    archive = system_path(site["system_archive"])
    source = discover(host, receipt, category=SYSTEM, snapshot=snapshot,
                      required={str(archive / "manifest.json"), str(archive / "program/wd00.py")}, **options)
    progress = options.get("progress")
    began = time.monotonic()
    if progress:
        progress("Restore and verify the bounded encrypted System subtree")
    with tempfile.TemporaryDirectory(dir=root, prefix=".system-restore-") as temporary:
        restored = host.restore(source, archive, Path(temporary), timeout=restore_timeout)
        need(tree_hash(restored) == receipt["system"],
             "System archive does not restore the exact bounded WD-00 control payload.")
        data = verify_program(restored / "program")
        need(data == verify_program(root / "program"), "Restored utility differs from the enrolled revision.")
        state = json_file(restored / "transaction.json") if (restored / "transaction.json").is_file() else {}
        site_hash = hash_file(restored / "site.json")
        removable = json_file(private_file(restored / "removable.json")) if state.get("image_media", {}).get("offline") else None
    proof = {"snapshot": source, "system": receipt["system"], "revision": data["revision"], "site": site_hash,
             "transaction": [state.get("plan", {}).get("run"), state.get("phase")]}
    if state.get("image_media", {}).get("offline"):
        from runtime_capture import comparable

        stored = state["image_media"]
        need(all(removable[key] == stored[key] for key in ("uuid", "serial", "repository")),
             "The System export does not pair the verified removable device with its receipt.")
        proof["removable"] = comparable(stored)
    atomic_json(root / "system-proof.json", proof)
    if progress:
        progress(f"System restore and content verification completed in {time.monotonic() - began:.1f}s")
    return {"snapshot": source, "revision": data["revision"]}


def switch_program(host, root, expected, revision, *, source=None):
    """Stage and atomically exchange program directories, retaining the old executable."""
    active, inactive = root / "program", root / "program-inactive"
    current = verify_program(active)
    need(re.fullmatch(r"[0-9a-f]{40}", expected) and re.fullmatch(r"[0-9a-f]{40}", revision)
         and expected != revision, "Pass the two exact distinct reviewed revisions.")
    parked = verify_program(inactive)["revision"] if inactive.exists() else None
    if current["revision"] == revision:
        need(parked == expected, "Previous installation is unavailable.")
        return {"active": revision, "retained": expected}
    need(current["revision"] == expected, "Installed source does not match the expected revision.")
    if source is not None:
        proof = json_file(private_file(root / "system-proof.json"))
        need(proof["revision"] == expected and proof["site"] == hash_file(root / "site.json"),
             "Verify System recovery for the currently installed utility first.")
    if parked != revision:
        history = root / "program-history"
        history.mkdir(mode=0o700, exist_ok=True)
        private_dir(history)
        if parked:
            target = history / parked
            need(not target.exists(), "The inactive program conflicts with a historical revision.")
            os.rename(inactive, target)
            host.run("sync", "-f", root, timeout=30)
        retained = history / revision
        if retained.exists():
            need(verify_program(retained)["revision"] == revision, "Historical program hash verification failed.")
            os.rename(retained, inactive)
        else:
            need(source is not None, "The requested historical installation is unavailable.")
            install_program(host, source, revision, inactive)
        host.run("sync", "-f", root, timeout=30)
    need(verify_program(inactive)["revision"] == revision, "The retained installation differs from the selected revision.")
    host.run("python3", inactive / "wd00.py", "--help", timeout=20)
    exchange(active, inactive)
    host.run("sync", "-f", root, timeout=30)
    need(verify_program(active)["revision"] == revision and verify_program(inactive)["revision"] == expected,
         "Installed or retained program failed post-switch verification.")
    return {"active": revision, "retained": expected}
