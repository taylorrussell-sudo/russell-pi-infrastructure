#!/usr/bin/env python3
"""Explicit WD-00 maintenance commands. Runbook: docs/wd-00/operator.md."""
import argparse
import json
import os
from pathlib import Path
import platform
import re
import sqlite3
import sys
import tarfile
import time

sys.dont_write_bytecode = True

from artifacts import (HEX, OCI, ROLES, absolute_dir, hash_file, json_file, need, private_dir,
                       private_file, sqlite_check, tree_hash, verify_oci, Refuse)
from host import Host
from deployment import Deployment, shared_lock
from qualification import enroll, generate, guard_baseline, owner, qualify
from system_recovery import verify_program, verify_system
from snapshots import DEFAULT_BUDGET, DEFAULT_TIMEOUT, discover
from images import import_archive
from transaction import Transaction, locked, verify_bundle


def restore_seconds(value):
    seconds = int(value)
    if not 1 <= seconds <= 1800:
        raise argparse.ArgumentTypeError("use 1 to 1800 seconds")
    return seconds


def discovery_flags(command):
    command.add_argument("--snapshot-op-timeout", type=int, default=DEFAULT_TIMEOUT,
                         metavar="SECONDS", help="Restic metadata or path lookup timeout")
    command.add_argument("--snapshot-budget", type=int, default=DEFAULT_BUDGET,
                         metavar="SECONDS", help="Total metadata and archive-path discovery budget")


def discovery_options(args):
    return {"timeout": args.snapshot_op_timeout, "budget": args.snapshot_budget, "progress": progress}


def parser():
    command = argparse.ArgumentParser(description=__doc__)
    command.add_argument("--root", type=Path, help="Private shared transaction root, mode 0700")
    command.add_argument("--socket", default="/var/run/docker.sock", help="Local Docker socket")
    sub = command.add_subparsers(dest="command", required=True)
    oci = sub.add_parser("verify-oci")
    oci.add_argument("version", choices=OCI)
    oci.add_argument("metadata", type=Path)
    inventory = sub.add_parser("inventory")
    inventory.add_argument("id", help="Full Docker container ID")
    inventory.add_argument("--storage", type=Path, required=True)
    bundle = sub.add_parser("verify-bundle")
    bundle.add_argument("directory", type=Path)
    bundle.add_argument("role", choices=ROLES)
    bundle.add_argument("seal")
    recorder = sub.add_parser("verify-recorder")
    recorder.add_argument("directory", type=Path)
    recorder.add_argument("relative_database")
    recorder.add_argument("--full", action="store_true")
    fingerprint = sub.add_parser("tree-hash")
    fingerprint.add_argument("directory", type=Path)
    image = sub.add_parser("import-image")
    image.add_argument("directory", type=Path)
    image.add_argument("role", choices=ROLES)
    image.add_argument("image_id")
    image.add_argument("sha256")
    image.add_argument("--confirmed", action="store_true")
    for name in ("begin", "prepare"):
        start = sub.add_parser(name)
        start.add_argument("plan", type=Path)
        if name == "prepare":
            start.add_argument("--confirmed", action="store_true")
    guard = sub.add_parser("guard")
    guard.add_argument("kind", choices=("backup",))
    selector = sub.add_parser("qualify-snapshot", help="Run only the encrypted HA archive selector check")
    selector.add_argument("--snapshot", help="Exact full HA Restic snapshot ID")
    discovery_flags(selector)
    for name in ("qualify", "enroll"):
        site = sub.add_parser(name)
        site.add_argument("--owner", type=owner, default=[1000, 1000])
        site.add_argument("--backup-unit")
        site.add_argument("--timer")
        site.add_argument("--shared-lock", type=Path)
        site.add_argument("--backup-input", type=Path, action="append", default=[])
        site.add_argument("--metadata", type=Path)
        site.add_argument("--system-archive", default="/raspberry-pi-system/wd00")
        if name == "enroll":
            site.add_argument("--source", type=Path, required=True)
            site.add_argument("--revision", required=True)
            site.add_argument("--confirmed", action="store_true")
        else:
            site.add_argument("--snapshots", action="store_true")
            discovery_flags(site)
            site.add_argument("--token-file", type=Path)
    plan = sub.add_parser("plan")
    plan.add_argument("run")
    plan.add_argument("--to", choices=("B", "C"), required=True)
    plan.add_argument("--candidate-ref", required=True)
    plan.add_argument("--rollback-ref", required=True)
    plan.add_argument("--proxy", type=Path, required=True)
    plan.add_argument("--mcp-tree", type=Path)
    plan.add_argument("--image-receipts", type=Path)
    plan.add_argument("--uid", type=int, action="append", default=[])
    plan.add_argument("--layer", choices=("clean", "reviewed-ephemeral", "captured"), default="clean")
    plan.add_argument("--diff")
    plan.add_argument("--window", type=int, required=True)
    plan.add_argument("--reserve", type=int, required=True)
    plan.add_argument("--confirmed", action="store_true")
    sub.add_parser("run-backup").add_argument("--confirmed", action="store_true")
    system = sub.add_parser("verify-system")
    system.add_argument("--confirmed", action="store_true")
    system.add_argument("--snapshot", help="Exact full System Restic snapshot ID")
    discovery_flags(system)
    system.add_argument("--restore-timeout", type=restore_seconds, default=1800, metavar="SECONDS")
    accept = sub.add_parser("accept")
    accept.add_argument("snapshot", nargs="?")
    discovery_flags(accept)
    accept.add_argument("--restore-timeout", type=restore_seconds, default=1800, metavar="SECONDS")
    accept.add_argument("--token-file", type=Path, required=True)
    accept.add_argument("--migration-file", type=Path, required=True)
    accept.add_argument("--confirmed", action="store_true")
    for name in ("verify-image", "verify-state"):
        sub.add_parser(name).add_argument("snapshot")
    for name in ("status", "archive", "freeze", "seal", "stage", "start", "promote", "rollback"):
        step = sub.add_parser(name)
        if name in ("freeze", "seal", "start", "promote", "rollback"):
            step.add_argument("--confirmed", action="store_true", help="Operator completed the runbook gate")
    return command


def inventory(host, args):
    need(re.fullmatch(HEX, args.id), "Use a full local container ID.")
    info = host.container(args.id)
    count, fingerprint = host.diff(args.id)
    fs = os.statvfs(absolute_dir(args.storage))
    memory = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        field, value = line.split(":", 1)
        if field in {"MemAvailable", "SwapFree", "SwapTotal"}:
            memory[field + "_KiB"] = int(value.split()[0])
    return {"image": info["Image"], "running": info["State"]["Running"],
            "restart": info["HostConfig"]["RestartPolicy"]["Name"],
            "mount_count": len(info["Mounts"]), "writable_layer_entries": count,
            "reviewed_diff": fingerprint, "machine": platform.machine(), "page_bytes": os.sysconf("SC_PAGE_SIZE"),
            "free_bytes": fs.f_bavail * fs.f_frsize, "free_inodes": fs.f_favail, **memory}


def progress(action):
    print(f"WD-00: {action}", file=sys.stderr, flush=True)


def prepare(transaction, plan):
    state = transaction.state
    if state.get("plan", {}).get("run") != plan["run"]:
        progress("Validate the canonical service, guarded backup, and approved release pins")
        transaction.begin(plan)
    else:
        transaction.phase("prepared")
        need(state["plan"] == plan, "Prepared plan differs from the journal.")
    if "image_snapshot" not in transaction.state:
        if not (transaction.run / "image").exists():
            progress("Save and inspect the exact ARM64 recovery image")
            transaction.archive()
        progress("Back up and verify the recovery archive with the existing encrypted repository")
        snapshot = transaction.host.restic_backup(transaction.run / "image", f"wd00-{plan['run']}-image")
        result = transaction.verify_image(snapshot)
        progress(f"Verified image archive, {result['archive_bytes']} bytes")
    return {"phase": "prepared", "image_snapshot": transaction.state["image_snapshot"]}


def promote(transaction):
    transaction.phase("prepared", "freezing", "frozen", "sealed", "verified", "staging",
                      "staged", "reconciling")
    if transaction.state["phase"] in ("prepared", "freezing"):
        progress("Fence the service and scheduled backup, then stop the previous Core")
        transaction.freeze()
    if transaction.state["phase"] == "frozen":
        progress("Seal the coherent configuration and preserve the previous recorder history watermark")
        transaction.seal()
    if transaction.state["phase"] == "sealed":
        transaction.budget()
        progress("Verify the sealed recovery point through encrypted backup and restore")
        snapshot = transaction.host.restic_backup(transaction.run / "checkpoint",
                                                  f"wd00-{transaction.plan['run']}-state")
        transaction.verify_state(snapshot)
    if transaction.state["phase"] in ("verified", "staging"):
        progress("Stage candidate state away from the canonical path")
        transaction.stage()
    progress("Exchange the canonical config, publish the Compose definition, and start Core with restart disabled")
    transaction.start()
    return {"phase": "candidate", "decision_by": transaction.state["decision_by"],
            "container": transaction.state["active_id"]}


def main(args):
    name = args.command
    if name == "qualify-snapshot":
        started = time.monotonic()
        try:
            discover(Host(), snapshot=args.snapshot, **discovery_options(args))
        except Refuse as exc:
            print(f"FAIL    encrypted HA archive selector ({time.monotonic() - started:.1f}s). {exc}", file=sys.stderr)
            raise SystemExit(1) from None
        print(f"PASS    encrypted HA archive selector ({time.monotonic() - started:.1f}s)")
        return None
    if name == "verify-oci":
        return verify_oci(args.metadata, args.version)
    if name == "tree-hash":
        return {"sha256": tree_hash(args.directory)}
    if name == "verify-recorder":
        root = absolute_dir(args.directory)
        return {"schema": sqlite_check(root, args.relative_database, full=args.full)}
    if name == "verify-bundle":
        pair = verify_bundle(args.directory, role=args.role, expected=args.seal)
        return {key: pair[key] for key in ("role", "versions", "image", "recovery_image", "schema")}
    if name == "status":
        root = private_dir(args.root)
        with locked(root):
            journal = root / "transaction.json"
            if not journal.exists():
                return {"phase": "idle"}
            state = json_file(private_file(journal))
            result = {"phase": state["phase"], "from": state["plan"]["from"]["role"],
                      "to": state["plan"]["to"]["role"]}
            if "acceptance" in state:
                result["acceptance_snapshot"] = state["acceptance"]["snapshot"]
            result.update({k: state[k] for k in ("frozen_at", "decision_by", "seal",
                                                 "image_snapshot", "state_snapshot",
                                                 "image_archive_sha256") if k in state})
            return result
    if hasattr(args, "confirmed"):
        need(args.confirmed, "Complete and acknowledge the operator gate with --confirmed.")
    host = Host(args.socket)
    if name == "inventory":
        return inventory(host, args)
    if name == "import-image":
        directory = private_dir(args.directory)
        info = json_file(directory / "image.json")
        archive = private_file(directory / "image.tar")
        need(re.fullmatch("sha256:" + HEX, args.image_id) and re.fullmatch(HEX, args.sha256)
             and info["id"] == args.image_id and info["sha256"] == args.sha256
             and hash_file(archive) == args.sha256 and archive.stat().st_size == info["bytes"],
             "Image archive differs from the expected private receipt.")
        version = ROLES[args.role][0]
        expected = info["pin"]
        official = ["sha256:" + value for value in OCI[version]]
        need(expected["version"] == version and info["id"] in expected["ids"],
             "Archive receipt differs from the recovery role.")
        if info["id"] in official:
            need(set(expected["ids"]) == set(official) and expected["config"] == official[2]
                 and expected["manifest"] == official[1], "Official archive receipt differs from the OCI pins.")
        return {"images": import_archive(host, archive, expected, clean=True)}
    if name == "qualify":
        root = args.root
        site_file = root / "site.json"
        site = json_file(private_file(site_file)) if site_file.exists() else None
        rows = qualify(host, root, args, site, discovery=discovery_options(args))
        for check, outcome in rows.items():
            print(f"{outcome:7} {check}")
        if "FAIL" in rows.values():
            raise SystemExit(1)
        if "BLOCKED" in rows.values():
            raise SystemExit(2)
        return None
    root = private_dir(args.root)
    if name == "run-backup":
        # Do not take either lock while systemd starts the guarded existing job.
        site = json_file(private_file(root / "site.json"))
        enrollment = json_file(private_file(root / "enrollment.json"))
        deployment = Deployment(root, host, {"from": {"config": enrollment["config"]}, "deployment": site})
        deployment.check_units()
        progress("Run the existing consolidated backup job")
        started = time.monotonic()
        host.run("systemctl", "start", site["backup_unit"], timeout=1900)
        return {"backup": "completed", "elapsed_seconds": round(time.monotonic() - started, 1)}
    with locked(root):
        if name == "enroll":
            return enroll(root, host, args)
        site = json_file(private_file(root / "site.json"))
        program = verify_program(root / "program")
        need(Path(__file__).resolve() == root / "program/wd00.py", "Use the enrolled WD-00 program.")
        if name == "verify-system":
            return verify_system(root, host, site, json_file(private_file(root / "backup-receipt.json")),
                                 snapshot=args.snapshot, restore_timeout=args.restore_timeout, **discovery_options(args))
        t = Transaction(root, host)
        if name == "guard":
            if t.state:
                need(t.deployment.site == site, "The journal does not match the enrolled backup job.")
                t.guard()
            else:
                guard_baseline(root, host, site)
            return {"backup": "completed"}
        # Lock order is WD-00, then the existing job's stable flock.
        with shared_lock(Path(site["shared_lock"])):
            if name == "plan":
                return generate(root, host, site, args)
            if name in ("begin", "prepare"):
                pending = json_file(private_file(args.plan))
                proof = json_file(private_file(root / "system-proof.json"))
                need(pending["deployment"] == site and proof["revision"] == program["revision"]
                     and proof["site"] == hash_file(root / "site.json")
                     and (t.state.get("plan", {}).get("run") == pending["run"]
                          or proof["transaction"] == [t.state.get("plan", {}).get("run"), t.state.get("phase")]),
                     "Verify System recovery coverage for the enrolled utility before preparing.")
                if name == "prepare":
                    return prepare(t, pending)
                t.begin(pending)
            else:
                need(t.deployment.site == site, "The journal does not match the enrolled backup job.")
                if name == "promote":
                    return promote(t)
                if name == "accept":
                    t.accept(args.snapshot, private_file(args.token_file), private_file(args.migration_file),
                             restore_timeout=args.restore_timeout, **discovery_options(args))
                elif name in ("verify-image", "verify-state"):
                    getattr(t, name.replace("-", "_"))(args.snapshot)
                else:
                    value = getattr(t, name)()
                    if value is not None:
                        return value
            return {"phase": t.state["phase"]}


if __name__ == "__main__":
    args = parser().parse_args()
    if args.command != "guard":
        os.umask(0o077)
    try:
        output = main(args)
        if output is not None:
            print(json.dumps(output, sort_keys=True))
    except Refuse as exc:
        sys.exit(f"WD-00 stopped: {exc}")
    except (AttributeError, IndexError, KeyError, OSError, RuntimeError, TypeError, ValueError, sqlite3.Error, tarfile.TarError):
        sys.exit("WD-00 stopped: invalid data or local resource failure. Inspect private operator evidence.")
    except KeyboardInterrupt:
        sys.exit("WD-00 interrupted. Check status and follow interrupted-operation recovery.")
