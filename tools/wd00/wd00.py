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

from artifacts import (HEX, OCI, ROLES, absolute_dir, atomic_json, disjoint, hash_file, json_file, need, private_dir,
                       private_file, sqlite_check, tree_hash, verify_oci, Refuse)
from host import Host
from deployment import Deployment, shared_lock
from qualification import enroll, generate, guard_baseline, owner, qualify
from system_recovery import switch_program, verify_program, verify_system
from snapshots import DEFAULT_BUDGET, DEFAULT_TIMEOUT, discover
from images import import_archive
from transaction import Transaction, locked, verify_bundle
from removable import disconnect, enroll_medium, free_bytes, inspect_medium, read_enrollment, repository, restore_image
from offline_image import qualify_image
from runtime_capture import capture, qualifying_pin, runtime_audit
from lab import check_lab, lab_worker, launch_lab
from preparation import job_status, run_worker, submit


def restore_seconds(value):
    seconds = int(value)
    if not 1 <= seconds <= 1800:
        raise argparse.ArgumentTypeError("use 1 to 1800 seconds")
    return seconds


def media_seconds(value):
    seconds = int(value)
    if not 60 <= seconds <= 6900:
        raise argparse.ArgumentTypeError("use 60 to 6900 seconds")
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
            start.add_argument("--media-key", type=Path)
            start.add_argument("--media-timeout", default=3600, type=media_seconds)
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
    plan.add_argument("--image-store", choices=("cloud", "removable"), default="cloud")
    plan.add_argument("--runtime-capture", type=Path)
    plan.add_argument("--uid", type=int, action="append", default=[])
    plan.add_argument("--layer", choices=("clean", "reviewed-ephemeral", "captured"), default="clean")
    plan.add_argument("--diff")
    plan.add_argument("--window", type=int, required=True)
    plan.add_argument("--reserve", type=int, required=True)
    plan.add_argument("--confirmed", action="store_true")
    sub.add_parser("media-probe").add_argument("mount", type=Path)
    enroll_usb = sub.add_parser("media-enroll")
    enroll_usb.add_argument("mount", type=Path)
    enroll_usb.add_argument("--uuid", required=True)
    enroll_usb.add_argument("--serial", required=True)
    enroll_usb.add_argument("--existing-repository", help="Exact encrypted repository ID for interrupted enrollment")
    for name in ("media-enroll", "media-check", "media-verify", "media-restore", "media-disconnect"):
        action = enroll_usb if name == "media-enroll" else sub.add_parser(name)
        action.add_argument("--media-key", type=Path, required=True)
        if name != "media-check":
            action.add_argument("--confirmed", action="store_true")
        if name == "media-verify":
            action.add_argument("--offline-lab", required=True, type=Path)
            action.add_argument("--boot-timeout", default=180, type=restore_seconds)
        if name == "media-restore":
            action.add_argument("receipt", type=Path)
            action.add_argument("destination", type=Path)
        if name in ("media-verify", "media-restore"):
            action.add_argument("--media-timeout", default=1800, type=media_seconds)
    runtime = sub.add_parser("runtime-audit")
    runtime.add_argument("container", nargs="?", help="Full Core ID. Defaults to the enrolled active container.")
    runtime.add_argument("--output", type=Path, required=True)
    capture = sub.add_parser("capture-runtime")
    capture.add_argument("container", nargs="?", help="Full Core ID. Defaults to the enrolled active container.")
    capture.add_argument("version", choices=OCI)
    for flag in ("--metadata", "--review", "--baseline-packages", "--live-packages", "--destination"):
        capture.add_argument(flag, type=Path, required=True)
    capture.add_argument("--audit-sha256", required=True, help="SHA-256 of the reviewed private audit")
    capture.add_argument("--approvals", type=Path, help="Owner-only resolutions of fingerprinted exceptions")
    capture.add_argument("--confirmed", action="store_true")
    runtime_pin = sub.add_parser("runtime-pin")
    runtime_pin.add_argument("reference")
    runtime_pin.add_argument("--archive", type=Path, required=True)
    runtime_pin.add_argument("--runtime-capture", type=Path, required=True)
    runtime_pin.add_argument("--output", type=Path, required=True)
    runtime_pin.add_argument("--confirmed", action="store_true")
    for name in ("install-update", "rollback-update"):
        update = sub.add_parser(name)
        update.add_argument("--expected-current", required=True)
        update.add_argument("--revision", required=True)
        update.add_argument("--confirmed", action="store_true")
        if name == "install-update":
            update.add_argument("--source", required=True, type=Path)
    for name in ("lab-start", "lab-worker", "lab-check"):
        lab = sub.add_parser(name)
        lab.add_argument("directory", type=Path)
        if name != "lab-check":
            lab.add_argument("--confirmed", action="store_true")
    for name in ("prep-job", "prep-worker", "prep-status"):
        job = sub.add_parser(name)
        job.add_argument("name")
        if name != "prep-status":
            if name == "prep-job":
                job.add_argument("--confirmed", action="store_true")
                job.add_argument("--limit", required=True, type=int)
            else:
                job.add_argument("limit", type=int)
            job.add_argument("operation", nargs=argparse.REMAINDER)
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


def prepare(transaction, plan, media_key=None, *, media_timeout=3600):
    state = transaction.state
    if state.get("plan", {}).get("run") != plan["run"]:
        progress("Validate the canonical service, guarded backup, and approved release pins")
        transaction.begin(plan)
    else:
        transaction.phase("prepared")
        need(state["plan"] == plan, "Prepared plan differs from the journal.")
    if plan.get("image_store") == "removable":
        receipt = transaction.state.get("image_media")
        if receipt is not None:
            return {"phase": "prepared", "removable_snapshot": receipt["snapshot"],
                    "offline": bool(receipt.get("offline"))}
        progress("Check the enrolled USB and available capacity before saving image bytes")
        record = read_enrollment(transaction.root)
        from removable import require_room

        with repository(transaction.root, transaction.host, record, media_key) as (repo, _):
            _, image = transaction.host.image_details(plan["recovery_image"])
            require_room(free_bytes(f"/proc/self/fd/{repo.mount_fd}"), image["Size"])
        if not (transaction.run / "image").exists():
            progress("Save and inspect the exact qualified ARM64 image")
            transaction.archive()
        if plan.get("runtime_capture") and "runtime_verify_seconds" not in transaction.state:
            progress("Measure exact live software replay before any interruption")
            transaction.measure_runtime()
        if plan.get("runtime_capture"):
            elapsed = transaction.state["runtime_verify_seconds"]
            limit = transaction.runtime_budget()
            progress(f"Exact live software replay took {elapsed:.1f}s. Stopped replay limit is {limit:.1f}s")
        progress("Write the software image to the dedicated encrypted USB repository")
        started = time.monotonic()
        result = transaction.removable_archive(media_key, timeout=media_timeout)
        progress(f"Encrypted USB image write took {time.monotonic() - started:.1f}s")
        return result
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
        transaction.seal(progress=progress)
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
            if "image_media" in state:
                result.update(removable_snapshot=state["image_media"]["snapshot"],
                              removable_offline_verified=bool(state["image_media"].get("offline")))
            result.update({k: state[k] for k in ("frozen_at", "decision_by", "seal",
                                                 "image_snapshot", "state_snapshot",
                                                 "image_archive_sha256", "runtime_verify_seconds",
                                                 "runtime_stopped_seconds") if k in state})
            return result
    if hasattr(args, "confirmed"):
        need(args.confirmed, "Complete and acknowledge the operator gate with --confirmed.")
    if name == "lab-worker":
        return lab_worker(args.directory)
    restic_only = {"media-probe", "media-enroll", "media-check", "media-disconnect", "media-restore", "prep-status"}
    host = Host() if name in restic_only else Host(args.socket)
    if name == "media-probe":
        record, _ = inspect_medium(host, args.mount)
        return {**record, "free_bytes": free_bytes(args.mount)}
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
    if name in ("prep-job", "prep-worker", "prep-status", "lab-start", "lab-check"):
        program_path = root / "program/wd00.py"
        need(Path(__file__).resolve() == program_path, "Use the enrolled WD-00 program.")
        revision = verify_program(program_path.parent)["revision"]
        if name == "prep-status":
            return job_status(host, root, args.name)
        if name == "lab-start":
            enrollment = json_file(private_file(root / "enrollment.json"))
            return launch_lab(host, args.directory, program_path, root, absolute_dir(enrollment["config"]))
        if name == "lab-check":
            directory = private_dir(args.directory)
            check_lab(host, directory / "docker.sock", empty=False)
            return {"isolated": True}
        operation = args.operation[1:] if args.operation[:1] == ["--"] else args.operation
        if name == "prep-job":
            inner = parser().parse_args(operation)
            if inner.command == "prepare":
                pending = json_file(private_file(inner.plan))
                need(pending.get("image_store") == "removable", "Use this job for removable image preparation.")
            if hasattr(inner, "confirmed") and not inner.confirmed:
                operation.append("--confirmed")
            return submit(host, root, program_path, revision, args.name, args.limit, operation)
        return run_worker(root, program_path, revision, host.socket, args.name, args.limit, operation)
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
        if name == "media-enroll":
            return enroll_medium(root, host, args.mount, args.uuid, args.serial, args.media_key,
                                 args.existing_repository)
        if name == "media-check":
            with repository(root, host, read_enrollment(root), args.media_key) as (repo, identifier):
                return {"repository": identifier, "free_bytes": free_bytes(f"/proc/self/fd/{repo.mount_fd}")}
        if name == "media-restore":
            record = json_file(private_file(args.receipt))
            archive = restore_image(root, host, record["image_media"], args.media_key, args.destination,
                                    timeout=args.media_timeout)
            return {"image_archive": str(archive), "image": record["image_media"]["image"]["id"]}
        if name == "media-disconnect":
            disconnect(root, host, args.media_key)
            return {"unmounted": True}
        if name == "enroll":
            return enroll(root, host, args)
        site = json_file(private_file(root / "site.json"))
        program = verify_program(root / "program")
        if name in ("install-update", "rollback-update"):
            t = Transaction(root, host)
            need(not t.state or t.state["phase"] in ("accepted", "rolled_back"),
                 "Resolve the current Core transaction before switching the utility.")
            with shared_lock(Path(site["shared_lock"])):
                return switch_program(host, root, args.expected_current, args.revision,
                                      source=getattr(args, "source", None))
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
            if name == "runtime-pin":
                from artifacts import atomic_json

                private_dir(args.output.parent)
                need(not args.output.exists(), "Use a new private image receipt filename.")
                record = qualifying_pin(host, args.reference, private_file(args.archive),
                                        json_file(private_file(args.runtime_capture)))
                atomic_json(args.output, record)
                return record
            if name in ("runtime-audit", "capture-runtime"):
                enrolled = json_file(private_file(root / "enrollment.json"))
                current = host.named_container(site["service"])
                identifier = args.container or current["Id"]
                need(re.fullmatch(HEX, identifier) and current["Id"] == identifier and current["State"]["Running"],
                     "Use the enrolled active Core container.")
                if name == "runtime-audit":
                    output = args.output
                    need(disjoint(private_dir(output.parent), Path(enrolled["config"])),
                         "Store the private audit outside the canonical data tree.")
                    need(not output.exists(), "Use a new private runtime review file.")
                    audit = runtime_audit(host, identifier)
                    atomic_json(output, audit)
                    result = {name: len(audit[name]) for name in ("changes", "owners", "exceptions", "excluded")}
                    progress(f"Runtime audit found {result['exceptions']} private review exceptions")
                    return result
                need(disjoint(absolute_dir(args.destination), Path(enrolled["config"])),
                     "Use a capture workspace outside the canonical data tree.")
                counts = capture(host, identifier, args.metadata, args.version, args.review,
                                 args.baseline_packages, args.live_packages, args.destination,
                                 args.audit_sha256, args.approvals)
                progress(f"Captured {counts['base']} → {counts['live']} distributions. "
                         f"Added {counts['added']}, replaced {counts['modified']}, removed {counts['removed']}.")
                return counts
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
                    need(pending.get("image_store") != "removable" or args.media_key,
                         "Pass the private removable key file for this preparation.")
                    return prepare(t, pending, args.media_key, media_timeout=args.media_timeout)
                t.begin(pending)
            else:
                need(t.deployment.site == site, "The journal does not match the enrolled backup job.")
                if name == "media-verify":
                    progress("Restore from the USB and verify a clean native offline import and boot")
                    lab = private_dir(args.offline_lab)
                    return qualify_image(t, lab / "docker.sock", args.media_key,
                                         args.boot_timeout, media_timeout=args.media_timeout, progress=progress)
                if name == "promote":
                    return promote(t)
                if name == "accept":
                    t.accept(args.snapshot, private_file(args.token_file), private_file(args.migration_file),
                             restore_timeout=args.restore_timeout, **discovery_options(args))
                elif name in ("verify-image", "verify-state"):
                    getattr(t, name.replace("-", "_"))(args.snapshot)
                elif name == "seal":
                    t.seal(progress=progress)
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
