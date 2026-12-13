"""A single-host, explicitly stepped Core/MCP maintenance transaction."""
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import time

from artifacts import (HEX, ROLES, absolute_dir, atomic_bytes, atomic_json, disjoint, hash_file,
                       json_file, mount_paths, need, private_dir, private_file, relative, sqlite_check,
                       tree_hash, Refuse)
from deployment import Deployment, exchange
from snapshots import discover
from images import import_archive, is_digest, pin, verify_archive, verify_local
from removable import free_bytes, read_enrollment, repository, require_room
from runtime_capture import SMOKE_IMPORTS, comparable, verify_image_delta, verify_source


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


def model_hash(model):
    return hashlib.sha256(json.dumps(model, sort_keys=True).encode()).hexdigest()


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
    else:
        need(not (config / "custom_components/hacs/manifest.json").exists(),
             "Candidate still contains HACS.")
        entries = json_file(config / ".storage/core.config_entries")["data"]["entries"]
        need(any(entry["domain"] == "marketplace" for entry in entries),
             "The migrated Marketplace entry is missing.")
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
            self.deployment = Deployment(root, host, self.plan)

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

    def bind(self, identifier, expected, *, identity=None):
        container = self.host.container(identifier)
        images = expected["ids"]
        descriptor = (container.get("ImageManifestDescriptor") or {}).get("digest")
        need(container["Name"] == "/" + self.deployment.service and container["Image"] in images
             and (identity is None or container["Image"] == identity)
             and (descriptor is None or expected["manifest"] is None or descriptor == expected["manifest"]),
             "Running container image or ARM64 manifest differs from the selected release.")
        options = container["HostConfig"]
        need(options["RestartPolicy"]["Name"] in ("no", "", "unless-stopped") and not options["AutoRemove"]
             and options["NetworkMode"] in ("host", "none"), "Unexpected container launch settings.")
        binds = [mount for mount in container["Mounts"] if mount["Destination"] == "/config"]
        need(len(binds) == 1 and binds[0]["Type"] == "bind" and binds[0]["RW"]
             and Path(binds[0]["Source"]) == self.from_dir, "Container configuration bind mismatch.")
        for mount in container["Mounts"]:
            if mount == binds[0]:
                continue
            need(not mount["RW"] and disjoint(Path(mount["Destination"]), Path("/config"))
                 and all(disjoint(Path(mount["Source"]).resolve(), p)
                         for p in (self.from_dir, self.to_dir)),
                 "Additional mount overlaps a checkpoint tree or is writable.")
        return container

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
        need(disjoint(self.from_dir, self.root) and not any(self.to_dir.iterdir())
             and self.from_dir.stat().st_dev == self.to_dir.stat().st_dev
             and all(p not in (self.from_dir, self.to_dir) for p in mount_paths()),
             "Use an external canonical directory and empty private staging on the same filesystem.")
        old, new = plan["from"], plan["to"]
        if prior:
            side = "to" if prior["phase"] == "accepted" else "from"
            need(prior["plan"][side]["role"] == old["role"]
                 and prior["plan"]["from"]["config"] == old["config"]
                 and prior["plan"]["deployment"] == plan["deployment"],
                 "New transaction does not start from the last selected release and guarded deployment.")
            self.check_selected(prior["selection"], need_running=True)
        need((old["role"], new["role"]) in (("A", "B"), ("B", "C")),
             "Only the independently reversible A to B and B to C transitions are supported.")
        need(re.fullmatch(HEX, old["id"]) and all(is_digest(item["image"]) for item in (old, new)),
             "Use full container and image identities.")
        need(all(type(old[key]) is int and old[key] >= 0 for key in ("uid", "gid"))
             and old["uid"] in plan["uids"] and all(type(uid) is int and uid >= 0 for uid in plan["uids"]),
             "Record the canonical configuration owner and allowed numeric UIDs.")
        layer = plan["writable_layer"]
        store = plan.get("image_store", "cloud")
        need(store in ("cloud", "removable"), "Unknown image recovery store.")
        if store == "removable":
            need(layer in ("clean", "captured") and (layer == "clean" or plan.get("runtime_capture")),
                 "Removable capture requires clean official software or verified runtime evidence.")
        need(layer in ("clean", "reviewed-ephemeral", "captured")
             and (layer == "captured") == (plan["recovery_image"] != old["image"]),
             "Writable-layer disposition must match the selected recovery image.")
        need(plan["required"] and all(relative(name) for name in plan["required"]),
             "Specify required TaskMate and dashboard paths.")
        relative(plan["recorder"])
        need(re.fullmatch(HEX, plan["reviewed_diff"]), "Record the reviewed stopped-container diff hash.")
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
        self.deployment = Deployment(self.root, self.host, plan)
        self.deployment.check_units()
        recovery = {"role": old["role"], "image": plan["recovery_image"], "ref": plan["rollback_ref"]}
        if layer == "captured" or old.get("qualified"):
            recovery["qualified"] = plan.get("recovery_qualified", old.get("qualified"))
        pins = {key: pin(support, endpoint) for key, endpoint in
                (("original", old), ("candidate", new), ("rollback", recovery))}
        verify_local(self.host, old["image"], pins["original"], identity=old["image"])
        verify_local(self.host, new["ref"], pins["candidate"], identity=new["image"])
        verify_local(self.host, recovery["ref"], pins["rollback"], identity=recovery["image"])
        if layer != "captured":
            need(pins["rollback"]["config"] == pins["original"]["config"],
                 "Rollback does not recover the running software configuration.")
        baseline = self.deployment.model(self.deployment.path)
        source = self.run / "support" / "original.compose.yaml"
        atomic_bytes(source, self.deployment.path.read_bytes())
        files = {"original": source, "candidate": private_file(support / "candidate.compose.yaml"),
                 "rollback": private_file(support / "rollback.compose.yaml"),
                 "final": private_file(support / "final.compose.yaml")}
        models = {"original": baseline,
                  "candidate": self.deployment.versioned(files["candidate"], new, restart="no"),
                  "rollback": self.deployment.versioned(files["rollback"], recovery),
                  "final": self.deployment.versioned(files["final"], new)}
        selections = {
            side: {"file": hash_file(path), "model": model_hash(models[side]),
                   "pin": pins["candidate" if side == "final" else side], "ref": models[side]["services"][self.deployment.service]["image"],
                   "role": endpoint["role"], "identity": endpoint["image"]}
            for side, path, endpoint in (("original", files["original"], old),
                                          ("candidate", files["candidate"], new),
                                          ("rollback", files["rollback"], recovery), ("final", files["final"], new))
        }
        baseline_model = self.deployment.normalized(baseline)
        need(all(self.deployment.normalized(models[side]) == baseline_model for side in ("candidate", "rollback", "final")),
             "The Compose variants change more than Core image selection.")
        original = selections["original"]
        original["inode"] = config_identity(self.from_dir, old)
        selections["rollback"]["inode"] = original["inode"]
        need(self.deployment.current_id() == old["id"], "Baseline differs from the canonical Compose service.")
        before = self.check_selected(original, need_running=True)
        need(before["HostConfig"]["RestartPolicy"]["Name"] == "unless-stopped",
             "Baseline is missing its expected restart policy.")
        self.host.no_writers((self.from_dir, self.to_dir), allowed=(old["id"],))
        if prior:
            atomic_json(self.root / prior["plan"]["run"] / "result.json", prior)
        self.state = {"plan": plan, "selections": selections, "selection": original,
                      "stage_inode": config_identity(self.to_dir, old)}
        self.write("prepared")

    def check_selected(self, selection, *, need_running=False, require_policy=None):
        need(hash_file(self.deployment.path) == selection["file"]
             and model_hash(self.deployment.model(self.deployment.path)) == selection["model"]
             and self.inode(self.from_dir) == selection["inode"], "Canonical Compose definition or mounted configuration identity changed.")
        verify_local(self.host, selection["ref"], selection["pin"], identity=selection["identity"])
        identifier = self.deployment.current_id()
        if identifier is None:
            need(not need_running, "The canonical Core container is not present.")
            return None
        container = self.bind(identifier, selection["pin"], identity=selection["identity"])
        labels = container["Config"]["Labels"]
        need(labels.get("com.docker.compose.project") == self.deployment.site["project"]
             and labels.get("com.docker.compose.service") == self.deployment.service
             and labels.get("com.docker.compose.config-hash") in
             (self.deployment.current_hash(), selection.get("provisional_hash", "")),
             "The actual container does not match the canonical Compose service definition.")
        if need_running:
            self.healthy(container)
        if container["State"]["Running"]:
            need(self.host.mounted_inode(container) == selection["inode"],
                 "Running Core does not hold the canonical directory inode.")
        if require_policy is not None:
            need(container["HostConfig"]["RestartPolicy"]["Name"] == require_policy,
                 "Selected restart policy differs from the transaction decision.")
        return container

    def runtime_receipt(self):
        digest = self.plan.get("runtime_capture")
        if digest is None:
            return None
        path = private_file(self.run / "support" / "runtime.json")
        need(hash_file(path) == digest, "Runtime capture receipt differs from the plan.")
        receipt = json_file(path)
        original = self.state["selections"]["original"]
        need(re.fullmatch(HEX, receipt.get("audit", "")) and receipt["source"] == self.plan["from"]["id"]
             and receipt["base"] == original["pin"]["config"]
             and receipt["base_layers"] == original["pin"]["layers"],
             "Runtime capture is not tied to the exact approved baseline.")
        return receipt

    def measure_runtime(self):
        self.phase("prepared")
        began = time.monotonic()
        verify_source(self.host, self.plan["from"]["id"], self.runtime_receipt())
        elapsed = round(time.monotonic() - began, 1)
        self.write(runtime_verify_seconds=elapsed)
        return elapsed

    def runtime_budget(self):
        measured = self.state.get("runtime_verify_seconds")
        need(type(measured) in (int, float) and 0 <= measured,
             "Measure exact software replay before stopping Core. An unbounded replay cannot be authorized.")
        limit = max(30, 2 * measured + 15)
        span = self.plan["window_seconds"] - self.plan["reserve_seconds"]
        need(limit <= 900 and limit + self.plan["stop_grace"] + 60 < span,
             "No room for stop and exact software verification before the rollback reserve.")
        return limit

    def removable_archive(self, key, *, timeout=3600):
        self.phase("prepared")
        need(self.plan.get("image_store") == "removable", "This transaction uses the existing cloud image workflow.")
        record = read_enrollment(self.root)
        source = private_dir(self.run / "image")
        info = json_file(private_file(source / "image.json"))
        archive = private_file(source / "image.tar")
        expected = self.state["selections"]["rollback"]
        need(info["id"] == expected["identity"] and info["pin"] == expected["pin"]
             and info["sha256"] == hash_file(archive) and info["bytes"] == archive.stat().st_size,
             "Local removable archive differs from the qualified image.")
        verify_archive(archive, info["pin"])
        capture = self.runtime_receipt()
        if capture:
            verify_image_delta(archive, capture)
        with repository(self.root, self.host, record, key) as (repo, identifier):
            snapshot = repo.backup(source, f"wd00-{self.plan['run']}-image", info["bytes"] + 65536, timeout=timeout)
            receipt = {"repository": identifier, "uuid": record["uuid"], "serial": record["serial"],
                       "snapshot": snapshot, "source": str(source), "image": info}
        self.write(image_media=receipt)
        return {"phase": "prepared", "removable_snapshot": snapshot, "archive_bytes": info["bytes"]}

    def software_evidence(self):
        if self.plan.get("image_store") != "removable":
            need("image_snapshot" in self.state, "Verify the encrypted image archive before freezing.")
            return {"image_snapshot": self.state["image_snapshot"],
                    "image_archive_sha256": self.state["image_archive_sha256"]}
        receipt = self.state.get("image_media") or {}
        proof = receipt.get("offline") or {}
        expected = self.state["selections"]["rollback"]
        need(receipt.get("image", {}).get("pin") == expected["pin"]
             and receipt["image"]["id"] == expected["identity"]
             and proof.get("repository") == receipt["repository"] and proof.get("snapshot") == receipt["snapshot"]
             and proof.get("archive") == receipt["image"]["sha256"]
             and proof.get("image") in expected["pin"]["ids"]
             and proof.get("native_pages") == 16384 and proof.get("frontend") is True
             and (not self.plan.get("runtime_capture") or proof.get("dependency_smoke") == list(SMOKE_IMPORTS)),
             "Verify exact removable restore and native offline boot before freezing.")
        return {"image_media": receipt}

    def archive(self):
        self.phase("prepared")
        selection = self.state["selections"]["rollback"]
        image = selection["identity"]
        expected = selection["pin"]
        verify_local(self.host, image, expected, identity=image)
        capture = self.runtime_receipt()
        if capture:
            self.measure_runtime()
        if self.plan.get("image_store") == "removable":
            _, details = self.host.image_details(image)
            size = details["Size"]
            need(type(size) is int and size > 0, "Docker did not report the expected image size.")
            require_room(free_bytes(self.run), 2 * size)
        target = self.run / "image"
        need(not target.exists(), "Image archive already exists.")
        with tempfile.TemporaryDirectory(dir=self.run, prefix=".image-") as directory:
            scratch = Path(directory)
            archive = scratch / "image.tar"
            self.host.save(image, archive)
            verify_archive(archive, expected)
            if capture:
                verify_image_delta(archive, capture)
            atomic_json(scratch / "image.json", {"id": image, "pin": expected,
                        "sha256": hash_file(archive), "bytes": archive.stat().st_size})
            os.rename(scratch, target)
            self.host.run("sync", "-f", self.run, timeout=120)

    def restore(self, snapshot, source, destination, *, timeout=1800):
        need(re.fullmatch(HEX, snapshot), "Use the full Restic snapshot ID.")
        restored = self.host.restore(snapshot, source, destination, timeout=timeout)
        return absolute_dir(restored)

    def verify_image(self, snapshot):
        self.phase("prepared")
        need(self.plan.get("image_store") != "removable", "Use removable offline qualification for this plan.")
        source = private_dir(self.run / "image")
        info = json_file(source / "image.json")
        selection = self.state["selections"]["rollback"]
        need(info["id"] == selection["identity"] and info["pin"] == selection["pin"],
             "Archive image differs from the sealed platform pin.")
        with tempfile.TemporaryDirectory(dir=self.run, prefix=".restore-") as directory:
            restored = self.restore(snapshot, source, Path(directory))
            archive = restored / "image.tar"
            need(json_file(restored / "image.json") == info and hash_file(archive) == info["sha256"]
                 and archive.stat().st_size == info["bytes"], "Restored image archive identity mismatch.")
            import_archive(self.host, archive, info["pin"])
        self.write(image_snapshot=snapshot, image_archive_sha256=info["sha256"])
        return {"archive_bytes": info["bytes"]}

    @staticmethod
    def inode(path):
        info = path.stat()
        return [info.st_dev, info.st_ino]

    def freeze(self):
        self.phase("prepared", "freezing")
        self.software_evidence()
        if self.plan.get("image_store") == "removable":
            if self.plan.get("runtime_capture"):
                self.runtime_budget()
            proof_path = self.root / "system-proof.json"
            need(proof_path.is_file(), "Verify the removable receipt from encrypted System recovery before freezing.")
            proof = json_file(private_file(proof_path))
            need(proof.get("transaction") == [self.plan["run"], "prepared"]
                 and proof.get("removable") == comparable(self.state["image_media"]),
                 "Verify the removable receipt from encrypted System recovery before freezing.")
            recovery = self.state["selections"]["rollback"]
            verify_local(self.host, recovery["ref"], recovery["pin"], identity=recovery["identity"])
        self.deployment.check_units()
        old = self.check_selected(self.state["selections"]["original"],
                                  need_running=self.state["phase"] == "prepared")
        need(old is not None and old["Id"] == self.plan["from"]["id"], "Baseline container changed.")
        if self.state["phase"] == "prepared":
            now = time.time()
            span = self.plan["window_seconds"] - self.plan["reserve_seconds"]
            self.write("freezing", frozen_at=now, decision_by=now + span,
                       decision_monotonic=time.monotonic() + span, boot_id=self.boot_id())
        self.budget()
        self.host.policy(old["Id"], "no")
        if old["State"]["Running"]:
            self.host.stop(old["Id"], self.plan["stop_grace"])
        stopped = self.stopped()
        need(not stopped["State"]["OOMKilled"] and stopped["State"]["ExitCode"] != 137,
             "Baseline did not stop cleanly. Review before attempting another capture.")
        self.write("frozen")

    def stopped(self):
        old = self.check_selected(self.state["selections"]["original"], require_policy="no")
        need(old and old["Id"] == self.plan["from"]["id"] and not old["State"]["Running"],
             "Baseline is not stopped with restart disabled.")
        self.host.no_writers((self.from_dir, self.to_dir))
        return old

    def seal(self, progress=None):
        self.phase("frozen")
        self.budget()
        old = self.stopped()
        changes, fingerprint = self.host.diff(old["Id"])
        need(fingerprint == self.plan["reviewed_diff"]
             and (self.plan["writable_layer"] != "clean" or changes == 0),
             "Stopped writable-layer diff differs from the reviewed baseline.")
        if self.plan.get("image_store") == "removable" and self.plan["writable_layer"] == "captured":
            began = time.monotonic()
            limit = self.runtime_budget()
            before = self.host.deadline
            self.host.deadline = min(before, began + limit)
            try:
                verify_source(self.host, old["Id"], self.runtime_receipt())
                need(time.monotonic() <= self.host.deadline, "Exact stopped software check exceeded its deadline.")
            except Refuse:
                raise Refuse("Stopped software bytes or metadata could not be proved within the limit. Select rollback.") from None
            finally:
                self.host.deadline = before
                if progress:
                    progress(f"Stopped software verification took {time.monotonic() - began:.1f}s (limit {limit:.1f}s)")
            self.write(runtime_stopped_seconds=round(time.monotonic() - began, 1))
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
                schema, watermark = sqlite_check(scratch / "config", self.plan["recorder"], watermark=[])
                atomic_json(scratch / "pair.json", {
                    "format": 1, "role": role, "versions": ROLES[role],
                    "image": self.plan["from"]["image"], "recovery_image": self.plan["recovery_image"],
                    "config_sha256": original, "support_sha256": auxiliary, "uids": self.plan["uids"],
                    "recorder": self.plan["recorder"], "required": self.plan["required"],
                    "schema": schema, "watermark": watermark,
                    "freeze_started_utc_epoch": self.state["frozen_at"],
                    **self.software_evidence(),
                })
                os.rename(scratch, target)
                self.host.run("sync", "-f", self.run, timeout=120)
        expected = hash_file(target / "pair.json")
        saved = verify_bundle(target, role=role, expected=expected)
        need(saved["config_sha256"] == original and saved["support_sha256"] == auxiliary
             and saved["image"] == old["Image"] and saved["recovery_image"] == self.plan["recovery_image"]
             and all(saved.get(key) == value for key, value in self.software_evidence().items())
             and saved["freeze_started_utc_epoch"] == self.state["frozen_at"]
             and tree_hash(self.from_dir, self.plan["uids"]) == original,
             "Stopped state changed or the existing checkpoint belongs to another capture.")
        self.stopped()
        self.write("sealed", seal=expected, original=original, watermark=saved["watermark"])
        return {"seal": expected, "schema": saved["schema"]}

    def verify_state(self, snapshot):
        self.phase("sealed")
        self.budget()
        self.stopped()
        with tempfile.TemporaryDirectory(dir=self.run, prefix=".restore-") as directory:
            source = self.restore(snapshot, self.run / "checkpoint", Path(directory))
            verify_bundle(source, role=self.plan["from"]["role"], expected=self.state["seal"])
        self.write("verified", state_snapshot=snapshot)
        previous = self.plan["from"]["role"]
        atomic_json(self.root / f"receipt-{previous}.json", {
            **{key: self.state[key] for key in ("plan", "selections", "seal", "state_snapshot")},
            **self.software_evidence()})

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

    def exchange_to(self, selection, *, digest):
        previous = self.state["selections"]["original"]["inode"]
        staged = self.state["stage_inode"]
        canonical, alternate = self.inode(self.from_dir), self.inode(self.to_dir)
        need((canonical, alternate) in ((previous, staged), (staged, previous)),
             "Configuration directory identity changed.")
        wanted = selection["inode"]
        target = self.from_dir if canonical == wanted else self.to_dir
        need(tree_hash(target, self.plan["uids"]) == digest,
             "Selected configuration differs from the recorded state.")
        if canonical != wanted:
            exchange(self.from_dir, self.to_dir)

    def publish(self, side):
        selection = self.state["selections"][side]
        source = self.run / "support" / f"{side}.compose.yaml"
        self.deployment.publish(source, {s["file"] for s in self.state["selections"].values()},
                                selection["file"])
        need(model_hash(self.deployment.model(self.deployment.path)) == selection["model"],
             "Published Compose definition no longer resolves to the reviewed model.")
        verify_local(self.host, selection["ref"], selection["pin"], identity=selection["identity"])

    def quiesce(self):
        need(hash_file(self.deployment.path) in {s["file"] for s in self.state["selections"].values()},
             "The canonical Compose definition changed outside the transaction.")
        identifier = self.deployment.current_id()
        if identifier is not None:
            existing = self.host.container(identifier)
            known = [s["pin"] for s in self.state["selections"].values()
                     if existing["Image"] == s["identity"]]
            need(known, "Canonical service has an unrecognized image.")
            container = self.bind(identifier, known[0], identity=existing["Image"])
            self.host.policy(identifier, "no")
            if container["State"]["Running"]:
                self.host.stop(identifier, self.plan["stop_grace"])
            need(not self.host.container(identifier)["State"]["Running"],
                 "Canonical Core did not stop.")
        self.host.no_writers((self.from_dir, self.to_dir))

    def start(self):
        self.phase("staged", "reconciling")
        self.budget()
        self.deployment.check_units()
        target = self.state["selections"]["candidate"]
        if self.state["phase"] == "staged":
            self.stopped()
            need(tree_hash(self.from_dir, self.plan["uids"]) == self.state["original"],
                 "Retained baseline changed after capture.")
            target["inode"] = self.state["stage_inode"]
            self.state["selections"]["final"]["inode"] = target["inode"]
            self.write("reconciling")
        # Only never-started or previously stopped containers can exist in this phase.
        identifier = self.deployment.current_id()
        need(identifier is None or not self.host.container(identifier)["State"]["Running"],
             "A Core is unexpectedly running during reconciliation.")
        self.quiesce()
        self.exchange_to(target, digest=self.state["staged_digest"])
        self.publish("candidate")
        identifier = self.deployment.select(recreate=True)
        candidate = self.check_selected(target, require_policy="no")
        need(candidate["Id"] == identifier and candidate["State"]["Status"] == "created",
             "Candidate must be a never-started canonical Compose container with restart disabled.")
        self.write("starting", active_id=identifier, selection=target)
        self.host.start(identifier)
        self.check_selected(target, need_running=True, require_policy="no")
        self.write("candidate", started_at=time.time())

    def healthy(self, container):
        state = container["State"]
        need(state["Running"] and not state["Restarting"] and not state["OOMKilled"]
             and not state.get("Paused", False), "Selected Core is not running normally.")

    def guard(self):
        self.phase("prepared", "accepted", "rolled_back", "candidate")
        self.deployment.check_units()
        selection = self.state["selection"]
        pending = self.state["phase"] == "candidate"
        if pending:
            self.budget()
        container = self.check_selected(selection, need_running=True,
                                        require_policy="no" if pending else "unless-stopped")
        if pending:
            need(container["Id"] == self.state["active_id"], "Candidate instance changed.")
        from system_recovery import export_system

        receipt = export_system(self.root, self.host, self.deployment.site)
        started = time.time()
        # The existing job owns its shared flock. This process holds only the WD-00 journal lock.
        self.host.backup(self.deployment.site["backup_argv"])
        completed = self.check_selected(selection, need_running=True)
        need(completed["Id"] == container["Id"]
             and completed["State"].get("StartedAt") == container["State"].get("StartedAt"),
             "Core changed during the scheduled backup.")
        backup = {"id": container["Id"], "inode": selection["inode"],
                  "started": started, "ended": time.time(), "system": receipt}
        atomic_json(self.root / "backup-receipt.json", backup)
        self.write(backup=backup)

    def check_backup(self, snapshot, container, selection, *, restore_timeout=1800, **options):
        receipt = self.state.get("backup")
        need(receipt and receipt["id"] == container["Id"] and receipt["inode"] == selection["inode"]
             and receipt["started"] >= self.state["started_at"],
             "Run the existing guarded backup job against the active candidate first.")
        snapshot = discover(self.host, receipt, snapshot=snapshot, **options)
        progress = options.get("progress")
        began = time.monotonic()
        if progress:
            progress("Restore the exact encrypted HA subtree and verify Compose and recorder data")
        with tempfile.TemporaryDirectory(dir=self.run, prefix=".coverage-") as directory:
            restored = self.restore(snapshot, Path("/home-assistant"), Path(directory), timeout=restore_timeout)
            need(hash_file(restored / "docker/compose.yaml") == selection["file"],
                 "The encrypted backup lacks the exact canonical Compose bytes.")
            config = restored / "config"
            verify_config(config, selection["role"], self.plan["required"])
            schema, _ = sqlite_check(config, self.plan["recorder"], full=True,
                                     watermark=self.state["watermark"])
        if progress:
            progress(f"HA restore and content verification completed in {time.monotonic() - began:.1f}s")
        return snapshot, schema

    def accept(self, snapshot, token_file, migration_file, **options):
        self.phase("candidate", "committing")
        self.deployment.check_units()
        pending = self.state["selections"]["candidate"]
        target = self.state["selections"]["final"]
        if self.state["phase"] == "candidate":
            self.budget()
            container = self.check_selected(pending, need_running=True, require_policy="no")
            need(container["Id"] == self.state["active_id"], "Candidate instance changed.")
            verify_config(self.from_dir, target["role"], self.plan["required"])
            self.host.readiness(self.deployment.site["readiness"], token_file, target["pin"]["version"])
            evidence = json_file(migration_file)
            checks = ("marketplace", "recorder", "dashboard", "mcp", "launch")
            need(evidence.get("run") == self.plan["run"] and evidence.get("role") == target["role"]
                 and evidence.get("container") == container["Id"]
                 and all(isinstance(evidence.get(key), str) and evidence[key].strip() for key in checks),
                 "Record explicit migration, recorder, dashboard, MCP and deployment checks for this candidate.")
            snapshot, schema = self.check_backup(snapshot, container, pending, **options)
            current = self.check_selected(pending, need_running=True, require_policy="no")
            need(current["Id"] == container["Id"]
                 and current["State"].get("StartedAt") == container["State"].get("StartedAt"),
                 "Candidate changed during acceptance. Select rollback.")
            target["provisional_hash"] = self.deployment.current_hash()
            self.write("committing", acceptance={"snapshot": snapshot, "schema": schema,
                       "migration_sha256": hash_file(migration_file), "id": container["Id"]})
        decision = self.state["acceptance"]
        need(snapshot in (None, decision["snapshot"]) and hash_file(migration_file) == decision["migration_sha256"]
             and self.deployment.current_id() == decision["id"],
             "Resume using the exact candidate and evidence from the recorded decision.")
        self.publish("final")
        container = self.check_selected(target)
        if not container["State"]["Running"]:
            self.host.no_writers((self.from_dir, self.to_dir))
            self.host.start(container["Id"])
        self.check_selected(target, need_running=True)
        self.host.readiness(self.deployment.site["readiness"], token_file, target["pin"]["version"])
        self.host.policy(container["Id"], "unless-stopped")
        self.check_selected(target, need_running=True, require_policy="unless-stopped")
        self.write("accepted", selection=target)

    def rollback(self):
        allowed = ("prepared", "freezing", "frozen", "sealed", "verified", "staging", "staged",
                   "reconciling", "starting", "candidate", "committing", "accepted",
                   "rolling_back", "previous_starting")
        self.phase(*allowed)
        self.deployment.check_units()
        previous = self.state["selections"]["original"]
        if self.state["phase"] != "previous_starting":
            changed = self.state.get("reconcile_rollback", self.state["phase"] in
                                    ("reconciling", "starting", "candidate", "committing", "accepted"))
            self.write("rolling_back", reconcile_rollback=changed)
            if changed:
                self.quiesce()
                previous = self.state["selections"]["rollback"]
                self.exchange_to(previous, digest=self.state["original"])
                self.publish("rollback")
                identifier = self.deployment.select(recreate=True)
                restored = self.check_selected(previous)
                need(restored is not None and restored["Id"] == identifier
                     and restored["State"]["Status"] == "created",
                     "Rollback selection did not produce a new stopped Core.")
                self.host.policy(identifier, "no")
            else:
                container = self.check_selected(previous)
                need(container is not None and container["Id"] == self.plan["from"]["id"],
                     "Retained baseline container changed.")
                identifier = container["Id"]
            self.write("previous_starting", active_id=identifier, selection=previous)
        previous = self.state["selection"]
        container = self.check_selected(previous)
        need(container is not None and container["Id"] == self.state["active_id"],
             "Rollback container changed. Use independent recovery.")
        if not container["State"]["Running"]:
            if "original" in self.state:
                need(tree_hash(self.from_dir, self.plan["uids"]) == self.state["original"],
                     "Retained baseline differs from the rollback seal.")
            self.host.no_writers((self.from_dir, self.to_dir))
            self.host.start(container["Id"])
        self.check_selected(previous, need_running=True)
        verify_config(self.from_dir, previous["role"], self.plan["required"])
        self.host.policy(container["Id"], "unless-stopped")
        self.check_selected(previous, need_running=True, require_policy="unless-stopped")
        self.write("rolled_back")
