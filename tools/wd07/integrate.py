#!/usr/bin/env python3
"""Apply or reverse one privately reviewed WD-07 change under the WD-00 locks."""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "wd00"))

from artifacts import (HEX, Refuse, atomic_bytes, atomic_json, disjoint, hash_file,
                       json_file, need, private_dir, private_file)
from deployment import Deployment, shared_lock, shared_lock_info, trust_file
from host import Host
from system_recovery import verify_program
from transaction import locked


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encoded(record):
    return json.dumps(record, sort_keys=True).encode() + b"\n"


def journal_fingerprint(journal):
    # WD-00 advances this receipt after each successful guarded backup.
    return digest(encoded({key: value for key, value in journal.items() if key != "backup"}))


def records(root, review, old_hash, new_hash, additions, *, recovering):
    site_path = private_file(root / "site.json")
    current = json_file(site_path)
    old = copy.deepcopy(current)
    script = review["script"]
    inputs = old["backup_inputs"]
    recovery = old["recovery_inputs"]
    need(inputs.get(script) in (old_hash, new_hash) and script in recovery,
         "Enroll the original script as a WD-00 recovery input before WD-07.")
    published = inputs[script] == new_hash
    for path, expected in additions.items():
        need((inputs.get(path) == expected and recovery.count(path) == 1) if published
             else (path not in inputs and path not in recovery),
             "WD-07 inputs differ from the approved transition.")
        if published:
            del inputs[path]
            recovery.remove(path)
    inputs[script] = old_hash
    need(digest(encoded(old)) == review["site_sha256"], "Unexpected WD-00 site baseline.")
    new = copy.deepcopy(old)
    new["backup_inputs"].update({script: new_hash, **additions})
    # Preserve the original order so rollback can reproduce the original site bytes.
    new["recovery_inputs"].extend(additions)
    need(site_path.read_bytes() == encoded(new if published else old),
         "Unexpected WD-00 site bytes.")

    journal_path = root / "transaction.json"
    versions = {site_path: (old, new)}
    if review["journal_sha256"] is None:
        need(not os.path.lexists(journal_path), "A WD-00 journal appeared after review.")
    else:
        journal = json_file(private_file(journal_path))
        need(journal["phase"] in ("accepted", "rolled_back"), "Resolve the WD-00 transaction first.")
        recorded = journal["plan"]["deployment"]
        need(recorded == current or (recovering and recorded in (old, new)),
             "WD-00 journal and enrollment disagree.")
        journal["plan"]["deployment"] = old
        need(journal_fingerprint(journal) == review["journal_sha256"],
             "Unexpected WD-00 journal baseline.")
        updated = copy.deepcopy(journal)
        updated["plan"]["deployment"] = new
        need(journal_path.read_bytes() in (encoded(journal), encoded(updated)),
             "Unexpected WD-00 journal bytes.")
        versions[journal_path] = (journal, updated)
    return versions


class EnrolledDeployment(Deployment):
    def guard_argv(self):
        return [str(self.root / "program/wd00.py"), "--root", str(self.root),
                "--socket", self.host.socket, "guard", "backup"]


def script_metadata(path):
    info = trust_file(path, 0, path.lstat().st_gid)
    owner = (info.st_uid, info.st_gid)
    mode = stat.S_IMODE(info.st_mode)
    attrs = {key: os.getxattr(path, key) for key in os.listxattr(path)}
    fingerprint = digest(encoded([owner, mode, {key: val.hex() for key, val in attrs.items()}]))
    return owner, mode, attrs, fingerprint


def transition(root, case, host, review, operation):
    script = Path(review["script"])
    old_data = private_file(case / "before.sh").read_bytes()
    new_data = private_file(case / "after.sh").read_bytes()
    old_hash, new_hash = digest(old_data), digest(new_data)
    need(old_hash == review["before_sha256"] and new_hash == review["after_sha256"]
         and old_hash != new_hash, "Backup script candidates differ from private review.")
    need(verify_program(root / "program")["revision"] == review["wd00_revision"],
         "Installed WD-00 revision differs from private review.")
    additions = {}
    for key in ("helper", "policy"):
        path = private_file(Path(review[key]))
        trust_file(path, 0, path.lstat().st_gid)
        need(hash_file(path) == review[key + "_sha256"], "A WD-07 input differs from private review.")
        additions[str(path)] = review[key + "_sha256"]
    need(len(additions) == 2 and str(script) not in additions, "WD-07 inputs must be distinct files.")

    recovering = operation == "rollback"
    site_path = root / "site.json"
    versions = records(root, review, old_hash, new_hash, additions, recovering=recovering)
    old_site, new_site = versions[site_path]
    enrolled = json_file(private_file(root / "enrollment.json"))
    for unit, field in (("backup_unit", "unit_sha256"), ("backup_timer", "timer_sha256")):
        need(digest(host.run("systemctl", "cat", old_site[unit], timeout=15)) == review[field],
             "Backup service or timer differs from private review.")
    owner, mode, attrs, metadata = script_metadata(script)
    need(metadata == review["script_metadata_sha256"], "Installed script metadata differs from review.")
    current_hash = hash_file(script)
    need(current_hash in ((old_hash, new_hash) if recovering else (old_hash,)),
         "Installed backup script differs from the expected baseline.")
    if not recovering:
        need(site_path.read_bytes() == encoded(old_site), "The original WD-00 site must be active.")
        proof = json_file(private_file(root / "system-proof.json"))
        journal = versions.get(root / "transaction.json", ({}, {}))[0]
        need(proof["revision"] == review["wd00_revision"] and proof["site"] == review["site_sha256"]
             and proof["transaction"] == [journal.get("plan", {}).get("run"), journal.get("phase")],
             "Verify encrypted System recovery for the original baseline first.")
        host.run("/bin/bash", "-n", "--", case / "after.sh", timeout=15)

    def verify(site):
        deployment = EnrolledDeployment(root, host, {"from": {"config": enrolled["config"]},
                                                      "deployment": site})
        deployment.check_units()

    def publish(index):
        need(script_metadata(script)[3] == metadata and hash_file(script) in (old_hash, new_hash),
             "Installed backup script changed during publication.")
        atomic_bytes(script, (old_data, new_data)[index], mode=mode, owner=owner, xattrs=attrs)
        for path, pair in versions.items():
            atomic_json(path, pair[index])
        check = records(root, review, old_hash, new_hash, additions, recovering=False)
        need(all(path.read_bytes() == encoded(pair[index]) for path, pair in check.items()),
             "WD-00 record publication failed.")
        verify((old_site, new_site)[index])

    active = copy.deepcopy(old_site)
    active["backup_inputs"][str(script)] = current_hash
    verify(active)
    if recovering:
        publish(0)
    elif operation == "apply":
        try:
            publish(1)
        except (OSError, Refuse, ValueError, KeyboardInterrupt):
            try:
                publish(0)
            except (OSError, Refuse, ValueError, KeyboardInterrupt):
                raise Refuse("Automatic reversal failed. Keep the backup fenced and use reviewed rollback.") from None
            raise Refuse("Publication failed and the original backup inputs were restored.") from None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("check", "apply", "rollback"))
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--case", type=Path, required=True)
    parser.add_argument("--confirmed", action="store_true")
    args = parser.parse_args()
    try:
        need(os.geteuid() == 0 and (args.operation == "check" or args.confirmed),
             "Use the owner-approved root maintenance window and --confirmed for writes.")
        root = private_dir(args.root)
        case = private_dir(args.case)
        need(disjoint(root, case), "Keep the private rollback case outside the WD-00 control root.")
        review = json_file(private_file(case / "review.json"))
        need(all(re.fullmatch(HEX, review[key]) for key in
                 ("before_sha256", "after_sha256", "script_metadata_sha256", "site_sha256", "helper_sha256",
                  "policy_sha256", "unit_sha256", "timer_sha256"))
             and (review["journal_sha256"] is None or re.fullmatch(HEX, review["journal_sha256"])),
             "Use the exact private review fingerprints.")
        host = Host(review["docker_socket"])
        # Reuse the original lock inodes and order. Never start a service while holding them.
        private_file(root / "lock")
        with locked(root):
            site = json_file(private_file(root / "site.json"))
            shared = Path(site["shared_lock"])
            lock = shared_lock_info(shared)
            need([lock.st_dev, lock.st_ino] == review["shared_lock_identity"],
                 "The stable backup flock differs from private review.")
            with shared_lock(shared):
                current = shared_lock_info(shared)
                need((current.st_dev, current.st_ino) == (lock.st_dev, lock.st_ino),
                     "The stable backup flock changed during preflight.")
                transition(root, case, host, review, args.operation)
    except Refuse as error:
        print(f"WD-07 refused. {error}", file=sys.stderr)
        return 1
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        print("WD-07 failed. Check the reviewed private files and use the rollback runbook.", file=sys.stderr)
        return 1
    print(f"WD-07 {args.operation} verified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
