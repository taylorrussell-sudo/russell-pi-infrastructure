"""A single-host, explicitly stepped Core/MCP maintenance transaction."""
from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import re
import stat
import tempfile
import time

from artifacts import (HEX, OCI, ROLES, absolute_dir, atomic_json, disjoint, hash_file,
                       json_file, need, private_dir, private_file, relative, sqlite_check, tree_hash, Refuse)


@contextmanager
def locked(root):
    fd = os.open(root / "lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(fd)
        need(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == os.geteuid()
             and stat.S_IMODE(info.st_mode) == 0o600, "Invalid transaction lock.")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Refuse("Another toolkit operation holds the transaction lock.") from None
        yield
    finally:
        os.close(fd)


def image_id(value):
    return re.fullmatch("sha256:" + HEX, value)


def config_identity(path, endpoint):
    info = path.stat()
    need((info.st_uid, info.st_gid) == (endpoint["uid"], endpoint["gid"]),
         "Configuration directory owner or group differs from the plan.")
    return [info.st_dev, info.st_ino]


def verify_config(config, role, required):
    for name in ("configuration.yaml", ".storage/auth", ".storage/core.config_entries", *required):
        need((config / relative(name)).exists(), "Required checkpoint content is missing.")
    need((config / "www").is_dir(), "Frontend resource directory is missing.")
    if role == "A":
        need((config / "custom_components/hacs/manifest.json").is_file(), "A is missing HACS.")
    elif (config / "custom_components/hacs/manifest.json").exists():
        raise Refuse("Accepted B state still contains HACS.")
    mcp = json_file(config / "custom_components/ha_mcp_tools/manifest.json")
    need(mcp["domain"] == "ha_mcp_tools" and mcp["version"] == ROLES[role][1],
         "HA-MCP component version differs from the checkpoint role.")


def verify_bundle(bundle, *, role, expected):
    bundle = absolute_dir(bundle)
    need(re.fullmatch(HEX, expected)
         and hash_file(bundle / "pair.json") == expected, "Checkpoint seal does not match.")
    pair = json_file(bundle / "pair.json")
    need(pair["format"] == 1 and pair["role"] == role and tuple(pair["versions"]) == ROLES[role],
         "Checkpoint belongs to a different release pair.")
    need(tree_hash(bundle / "config", pair["uids"]) == pair["config_sha256"]
         and tree_hash(bundle / "support") == pair["support_sha256"],
         "Checkpoint content or ownership differs from the seal.")
    need(sqlite_check(bundle / "config", pair["recorder"]) == pair["schema"],
         "Checkpoint recorder schema differs from the seal.")
    verify_config(bundle / "config", role, pair["required"])
    return pair


class Transaction:
    def __init__(self, root, host):
        self.root = root
        self.host = host
        self.journal = root / "transaction.json"
        self.state = json_file(private_file(self.journal)) if self.journal.exists() else {}
        if self.state:
            self.from_dir = absolute_dir(self.state["plan"]["from"]["config"])
            self.run = private_dir(root / self.state["plan"]["run"])
            self.to_dir = absolute_dir(self.run / "candidate")

    @property
    def plan(self):
        return self.state["plan"]

    def write(self, phase=None, **updates):
        if phase:
            updates["phase"] = phase
        self.state.update(updates)
        atomic_json(self.journal, self.state)

    def phase(self, *allowed):
        need(self.state.get("phase") in allowed, "Operation is out of sequence. Check status.")

    def budget(self):
        need(self.state["boot_id"] == self.boot_id(), "Host rebooted during the transaction. Select rollback.")
        remaining = self.state["decision_monotonic"] - time.monotonic()
        need(remaining > 0, "Candidate decision deadline passed. Select rollback.")
        self.host.deadline = time.monotonic() + remaining

    @staticmethod
    def boot_id():
        return Path("/proc/sys/kernel/random/boot_id").read_text().strip()

    def bind(self, endpoint, path, *, inode=None):
        actual = config_identity(path, endpoint)
        if inode is not None:
            need(actual == inode, "Configuration directory identity changed.")
        container = self.host.container(endpoint["id"])
        need(container["Image"] == endpoint["image"], "Container image differs from the plan.")
        policy = container["HostConfig"]["RestartPolicy"]["Name"]
        need(policy in ("no", "", "unless-stopped") and not container["HostConfig"]["AutoRemove"],
             "Unexpected container restart or removal policy.")
        binds = [mount for mount in container["Mounts"] if mount["Destination"] == "/config"]
        need(len(binds) == 1 and binds[0]["Type"] == "bind" and binds[0]["RW"]
             and Path(binds[0]["Source"]) == path, "Container configuration bind mismatch.")
        for mount in container["Mounts"]:
            if mount == binds[0]:
                continue
            need(not mount["RW"] and disjoint(Path(mount["Destination"]), Path("/config"))
                 and all(disjoint(Path(mount["Source"]).resolve(), p)
                         for p in (self.from_dir, self.to_dir)),
                 "Additional mount overlaps a checkpoint tree or is writable.")
        return container

    def pair(self):
        old = self.bind(self.plan["from"], self.from_dir, inode=self.state["from_inode"])
        new = self.bind(self.plan["to"], self.to_dir, inode=self.state["to_inode"])
        old_options, new_options = (dict(c["HostConfig"]) for c in (old, new))
        for options in (old_options, new_options):
            for key in ("Binds", "Mounts", "RestartPolicy"):
                options.pop(key, None)
        need(old_options == new_options and old_options["NetworkMode"] in ("host", "none"),
             "Container host launch settings or network mode differ from baseline.")
        old_bind, new_bind = (next(dict(m) for m in c["Mounts"] if m["Destination"] == "/config")
                              for c in (old, new))
        for mount in (old_bind, new_bind):
            mount.pop("Source")
        need(old_bind == new_bind, "Configuration bind options differ from baseline.")
        old_mounts, new_mounts = ([m for m in c["Mounts"] if m["Destination"] != "/config"]
                                  for c in (old, new))
        need(old_mounts == new_mounts, "Read-only mount configuration changed.")
        return old, new

    def begin(self, plan):
        need(self.state.get("phase") in (None, "accepted", "rolled_back"),
             "Resolve the existing transaction first.")
        prior = self.state
        run_id = plan["run"]
        need(re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", run_id)
             and run_id != prior.get("plan", {}).get("run"), "Invalid or reused transaction name.")
        self.run = private_dir(self.root / run_id)
        need(not any((self.run / name).exists() for name in ("result.json", "checkpoint", "image")),
             "Transaction workspace already has preserved output.")
        self.from_dir = absolute_dir(plan["from"]["config"])
        self.to_dir = absolute_dir(self.run / "candidate")
        need(disjoint(self.from_dir, self.root) or self.from_dir.parent.parent == self.root,
             "Source must be external or a prior transaction candidate.")
        need(disjoint(self.from_dir, self.run) and not any(self.to_dir.iterdir()),
             "Candidate tree must be new, empty and separate from the baseline.")
        old, new = plan["from"], plan["to"]
        if prior:
            endpoint = prior["plan"]["to" if prior["phase"] == "accepted" else "from"]
            need(all(endpoint[key] == old[key] for key in ("role", "id", "image")),
                 "New transaction does not start from the last selected release pair.")
        need((old["role"], new["role"]) in (("A", "B"), ("B", "C")) and old["id"] != new["id"],
             "Only the independently reversible A to B and B to C transitions are supported.")
        for endpoint in (old, new):
            need(re.fullmatch(HEX, endpoint["id"]) and image_id(endpoint["image"]),
                 "Use full container and image identities.")
            need(type(endpoint["uid"]) is int and type(endpoint["gid"]) is int, "Specify numeric ownership.")
            version = ROLES[endpoint["role"]][0]
            name = "image" if endpoint["image"] == "sha256:" + OCI[version][2] else "qualified_image"
            need(endpoint["image"] == endpoint.get(name), "Non-official image needs an approved effective image ID.")
            self.host.image(endpoint["image"], version)
        need(image_id(plan["recovery_image"]), "Invalid recovery image ID.")
        layer = plan["writable_layer"]
        need(layer in ("clean", "reviewed-ephemeral", "captured")
             and (layer == "captured") == (plan["recovery_image"] != old["image"]),
             "Writable-layer disposition must match the selected recovery image.")
        self.host.image(plan["recovery_image"], ROLES[old["role"]][0])
        need(set(plan["uids"]) >= {old["uid"], new["uid"]} and old["uid"] == new["uid"]
             and old["gid"] == new["gid"], "Expected configuration ownership must carry forward.")
        need(all(type(uid) is int and uid >= 0 for uid in plan["uids"]), "Invalid allowed UID.")
        need(plan["required"] and all(relative(name) for name in plan["required"]),
             "Specify required TaskMate and dashboard paths.")
        relative(plan["recorder"])
        need(re.fullmatch(HEX, plan["reviewed_diff"]),
             "Record an exact reviewed stopped-container diff hash.")
        need(type(plan["window_seconds"]) is int and type(plan["reserve_seconds"]) is int
             and type(plan["stop_grace"]) is int and 10 <= plan["stop_grace"] <= 120
             and plan["reserve_seconds"] >= plan["stop_grace"] + 30
             and plan["window_seconds"] > plan["reserve_seconds"] + 30, "Invalid maintenance budget.")
        support = private_dir(self.run / "support")
        need((support / "launch").is_file() and (support / "proxy").is_file(),
             "Private launch and prior proxy evidence are required.")
        if new["role"] == "C":
            component = absolute_dir(self.run / "mcp95")
            need(tree_hash(component) == plan["mcp_sha256"] and
                 json_file(component / "manifest.json")["version"] == "9.5.0",
                 "C requires a verified HA-MCP 9.5.0 component tree.")
        self.state = {"plan": plan, "from_inode": config_identity(self.from_dir, old),
                      "to_inode": config_identity(self.to_dir, new)}
        before, after = self.pair()
        need(before["State"]["Running"] and before["HostConfig"]["RestartPolicy"]["Name"] == "unless-stopped"
             and after["State"]["Status"] == "created"
             and after["HostConfig"]["RestartPolicy"]["Name"] in ("", "no"),
             "Require active baseline and a never-started candidate with restart disabled.")
        if prior:
            atomic_json(self.root / prior["plan"]["run"] / "result.json", prior)
        self.write("prepared")

    def archive(self):
        self.phase("prepared")
        image = self.plan["recovery_image"]
        version = ROLES[self.plan["from"]["role"]][0]
        layers = self.host.image(image, version)
        target = self.run / "image"
        need(not target.exists(), "Image archive already exists.")
        with tempfile.TemporaryDirectory(dir=self.run, prefix=".image-") as directory:
            scratch = Path(directory)
            archive = scratch / "image.tar"
            self.host.save(image, archive)
            atomic_json(scratch / "image.json", {"id": image, "layers": layers,
                        "sha256": hash_file(archive), "bytes": archive.stat().st_size})
            os.rename(scratch, target)
            self.host.run("sync", "-f", self.run, timeout=120)

    def restore(self, snapshot, source, destination):
        need(re.fullmatch(HEX, snapshot), "Use the full Restic snapshot ID.")
        restored = self.host.restore(snapshot, source, destination)
        return absolute_dir(restored)

    def verify_image(self, snapshot):
        self.phase("prepared")
        source = private_dir(self.run / "image")
        info = json_file(source / "image.json")
        version = ROLES[self.plan["from"]["role"]][0]
        need(info["id"] == self.plan["recovery_image"], "Archive image differs from the plan.")
        with tempfile.TemporaryDirectory(dir=self.run, prefix=".restore-") as directory:
            restored = self.restore(snapshot, source, Path(directory))
            archive = restored / "image.tar"
            need(json_file(restored / "image.json") == info and hash_file(archive) == info["sha256"]
                 and archive.stat().st_size == info["bytes"], "Restored image archive identity mismatch.")
            self.host.load(archive)
            need(self.host.image(info["id"], version) == info["layers"], "Loaded image layer identity mismatch.")
        self.write(image_snapshot=snapshot, image_archive_sha256=info["sha256"])
        return {"archive_bytes": info["bytes"]}

    def freeze(self):
        self.phase("prepared", "freezing")
        need("image_snapshot" in self.state, "Verify the encrypted image archive before freezing.")
        old, new = self.pair()
        need(new["State"]["Status"] == "created", "Candidate has already been started.")
        if self.state["phase"] == "prepared":
            now = time.time()
            span = self.plan["window_seconds"] - self.plan["reserve_seconds"]
            self.write("freezing", frozen_at=now, decision_by=now + span,
                       decision_monotonic=time.monotonic() + span, boot_id=self.boot_id())
        self.budget()
        self.host.policy(old["Id"], "no")
        if old["State"]["Running"]:
            self.host.stop(old["Id"], self.plan["stop_grace"])
        stopped, _ = self.stopped()
        need(not stopped["State"]["OOMKilled"] and stopped["State"]["ExitCode"] != 137,
             "Baseline did not stop cleanly. Review before attempting another capture.")
        self.write("frozen")

    def stopped(self):
        old, new = self.pair()
        for container in (old, new):
            need(not container["State"]["Running"]
                 and container["HostConfig"]["RestartPolicy"]["Name"] in ("no", ""),
                 "Both containers must be stopped with restart disabled.")
        self.host.no_writers((self.from_dir, self.to_dir), (old["Id"], new["Id"]))
        return old, new

    def seal(self):
        self.phase("frozen")
        self.budget()
        old, _ = self.stopped()
        changes, fingerprint = self.host.diff(old["Id"])
        need(fingerprint == self.plan["reviewed_diff"]
             and (self.plan["writable_layer"] != "clean" or changes == 0),
             "Stopped writable-layer diff differs from the reviewed baseline.")
        role = self.plan["from"]["role"]
        target = self.run / "checkpoint"
        support = private_dir(self.run / "support")
        # Validate input before rsync, then compare exact content on the copy.
        original = tree_hash(self.from_dir, self.plan["uids"])
        auxiliary = tree_hash(support)
        verify_config(self.from_dir, role, self.plan["required"])
        if not target.exists():
            with tempfile.TemporaryDirectory(dir=self.run, prefix=".checkpoint-") as directory:
                scratch = Path(directory)
                for source, name in ((self.from_dir, "config"), (support, "support")):
                    (scratch / name).mkdir(mode=0o700)
                    self.host.copy(source, scratch / name)
                atomic_json(scratch / "pair.json", {
                    "format": 1, "role": role, "versions": ROLES[role],
                    "image": self.plan["from"]["image"], "recovery_image": self.plan["recovery_image"],
                    "config_sha256": original, "support_sha256": auxiliary, "uids": self.plan["uids"],
                    "recorder": self.plan["recorder"], "required": self.plan["required"],
                    "schema": sqlite_check(scratch / "config", self.plan["recorder"]),
                    "freeze_started_utc_epoch": self.state["frozen_at"],
                    "image_snapshot": self.state["image_snapshot"],
                    "image_archive_sha256": self.state["image_archive_sha256"],
                })
                os.rename(scratch, target)
                self.host.run("sync", "-f", self.run, timeout=120)
        expected = hash_file(target / "pair.json")
        saved = verify_bundle(target, role=role, expected=expected)
        need(saved["config_sha256"] == original and saved["support_sha256"] == auxiliary
             and saved["image"] == old["Image"] and saved["recovery_image"] == self.plan["recovery_image"]
             and saved["freeze_started_utc_epoch"] == self.state["frozen_at"]
             and tree_hash(self.from_dir, self.plan["uids"]) == original,
             "Stopped state changed or the existing checkpoint belongs to another capture.")
        self.stopped()
        self.write("sealed", seal=expected, original=original)
        return {"seal": expected, "schema": saved["schema"]}

    def verify_state(self, snapshot):
        self.phase("sealed")
        self.budget()
        self.stopped()
        with tempfile.TemporaryDirectory(dir=self.run, prefix=".restore-") as directory:
            source = self.restore(snapshot, self.run / "checkpoint", Path(directory))
            verify_bundle(source, role=self.plan["from"]["role"], expected=self.state["seal"])
        self.write("verified", state_snapshot=snapshot)

    def stage(self):
        self.phase("verified", "staging")
        self.budget()
        self.stopped()
        bundle = self.run / "checkpoint"
        need(hash_file(bundle / "pair.json") == self.state["seal"], "Local checkpoint seal changed.")
        expected = self.state["original"]
        owners = self.plan["uids"]
        if self.state["phase"] == "verified":
            need(not any(self.to_dir.iterdir()), "Candidate staging tree is already populated.")
            self.write("staging")
        else:
            # Retry only from a complete copy. Never write through partial content.
            need(not any(self.to_dir.iterdir()) or tree_hash(self.to_dir, owners) == expected,
                 "Partial staging detected. Roll back and create a fresh candidate.")
        if not any(self.to_dir.iterdir()):
            self.host.copy(bundle / "config", self.to_dir)
        need(tree_hash(self.to_dir, owners) == expected,
             "Staged config differs from the verified checkpoint.")
        if self.plan["to"]["role"] == "C":
            source = absolute_dir(self.run / "mcp95")
            need(tree_hash(source) == self.plan["mcp_sha256"], "HA-MCP staged source changed.")
            target = self.to_dir / "custom_components/ha_mcp_tools"
            need(target.resolve() == target and target.is_dir(), "Invalid HA-MCP candidate component path.")
            with tempfile.TemporaryDirectory(dir=self.run, prefix=".mcp-") as directory:
                os.rename(target, Path(directory) / "previous")
                target.mkdir(mode=0o700)
                self.host.copy(source, target)
            need(tree_hash(target) == self.plan["mcp_sha256"], "HA-MCP staged copy changed.")
            verify_config(self.to_dir, "C", self.plan["required"])
            expected = tree_hash(self.to_dir, owners)
        self.write("staged", staged_digest=expected)

    def start(self):
        self.phase("staged")
        self.budget()
        old, new = self.stopped()
        need(new["State"]["Status"] == "created" and self.host.diff(new["Id"])[0] == 0
             and tree_hash(self.to_dir, self.plan["uids"]) == self.state["staged_digest"]
             and tree_hash(self.from_dir, self.plan["uids"]) == self.state["original"],
             "Candidate or retained baseline changed after staging.")
        self.write("starting")
        self.host.start(new["Id"])
        self.healthy(new["Id"])
        self.write("candidate")

    def healthy(self, container_id):
        state = self.host.container(container_id)["State"]
        need(state["Running"] and not state["Restarting"] and not state["OOMKilled"] and not state.get("Paused", False),
             "Container startup failed or became unstable. Select rollback.")

    def accept(self):
        self.phase("candidate", "committing")
        self.budget()
        old, new = self.pair()
        need(not old["State"]["Running"] and old["HostConfig"]["RestartPolicy"]["Name"] in ("no", ""),
             "Baseline is not safely stopped.")
        self.healthy(new["Id"])
        verify_config(self.to_dir, self.plan["to"]["role"], self.plan["required"])
        self.write("committing")
        self.host.policy(new["Id"], "unless-stopped")
        self.write("accepted")

    def rollback(self):
        self.phase("prepared", "freezing", "frozen", "sealed", "verified", "staging", "staged",
                   "starting", "candidate", "committing", "accepted", "rolling_back", "previous_starting")
        old, new = self.pair()
        if self.state["phase"] != "previous_starting":
            # Persist candidate stop intent before either container policy is touched.
            self.write("rolling_back")
        self.host.policy(new["Id"], "no")
        if new["State"]["Status"] != "created" or "seal" in self.state:
            self.host.stop(new["Id"], self.plan["stop_grace"])
        new = self.host.container(new["Id"])
        need(not new["State"]["Running"] and new["HostConfig"]["RestartPolicy"]["Name"] in ("no", ""),
             "Candidate is not safely stopped.")
        if self.state["phase"] != "previous_starting" or not old["State"]["Running"]:
            if "original" in self.state:
                self.host.no_writers((self.from_dir,), (new["Id"],))
                need(not old["State"]["Running"] and
                     tree_hash(self.from_dir, self.plan["uids"]) == self.state["original"],
                     "Retained baseline does not match the seal. Use isolated encrypted recovery.")
            else:
                need(new["State"]["Status"] == "created", "No sealed baseline for an already-started candidate.")
            self.write("previous_starting")
        if not old["State"]["Running"]:
            self.host.no_writers((self.from_dir,), (old["Id"], new["Id"]))
            self.host.start(old["Id"])
        self.healthy(old["Id"])
        self.host.policy(old["Id"], "unless-stopped")
        self.write("rolled_back")
