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

from artifacts import (HEX, OCI, ROLES, absolute_dir, hash_file, json_file, need, private_dir,
                       private_file, sqlite_check, tree_hash, verify_oci, Refuse)
from host import Host
from transaction import Transaction, locked, verify_bundle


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
    start = sub.add_parser("begin")
    start.add_argument("plan", type=Path)
    for name in ("verify-image", "verify-state"):
        sub.add_parser(name).add_argument("snapshot")
    for name in ("status", "archive", "freeze", "seal", "stage", "start", "accept", "rollback"):
        step = sub.add_parser(name)
        if name in ("freeze", "seal", "start", "accept", "rollback"):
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


def main(args):
    name = args.command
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
        need(info["id"] not in host.image_ids(), "Use an isolated image store without the expected image.")
        host.load(archive)
        need(host.image(info["id"], ROLES[args.role][0]) == info["layers"], "Loaded image layers mismatch.")
        return {"image": info["id"], "layers": len(info["layers"])}
    root = private_dir(args.root)
    with locked(root):
        t = Transaction(root, host)
        if name == "begin":
            t.begin(json_file(private_file(args.plan)))
        elif name == "verify-image":
            return t.verify_image(args.snapshot)
        elif name == "verify-state":
            t.verify_state(args.snapshot)
        else:
            operation = getattr(t, name)
            result = operation()
            if result is not None:
                return result
        return {"phase": t.state["phase"]}


if __name__ == "__main__":
    os.umask(0o077)
    try:
        print(json.dumps(main(parser().parse_args()), sort_keys=True))
    except Refuse as exc:
        sys.exit(f"WD-00 stopped: {exc}")
    except (AttributeError, KeyError, OSError, RuntimeError, TypeError, ValueError, sqlite3.Error):
        sys.exit("WD-00 stopped: invalid data or local resource failure. Inspect private operator evidence.")
    except KeyboardInterrupt:
        sys.exit("WD-00 interrupted. Check status and follow interrupted-operation recovery.")
