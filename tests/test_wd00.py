"""Synthetic toolkit contracts. No Docker daemon, credentials or network required."""
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

TOOL = Path(__file__).resolve().parents[1] / "tools" / "wd00"
sys.path.insert(0, str(TOOL))

from artifacts import OCI, Refuse, atomic_json, hash_file, sqlite_check, tree_hash, verify_oci
from host import Host
from transaction import Transaction, locked, verify_bundle

OLD = "a" * 64
NEW = "b" * 64
SNAPSHOT = "1" * 64
STATE_SNAPSHOT = "2" * 64
RECORDER = "home-assistant_v2.db"
EMPTY_DIFF = hashlib.sha256(b"").hexdigest()
MCP = Path("custom_components/ha_mcp_tools/manifest.json")


def make_config(path, role):
    for name in (".storage", "custom_components/ha_mcp_tools", "www"):
        (path / name).mkdir(parents=True, mode=0o700)
    for name in ("configuration.yaml", ".storage/auth", ".storage/core.config_entries",
                 ".storage/taskmate", ".storage/lovelace", "www/fixture.js"):
        (path / name).write_text("fixture")
    (path / MCP).write_text(json.dumps({"domain": "ha_mcp_tools", "version": "9.2.0"}))
    if role == "A":
        (path / "custom_components/hacs").mkdir()
        (path / "custom_components/hacs/manifest.json").write_text("{}")
    db = sqlite3.connect(path / RECORDER)
    db.executescript("create table schema_changes (schema_version);"
                     "insert into schema_changes values (53);"
                     "create table states (marker); insert into states values ('baseline');")
    db.close()


class FakeHost:
    def __init__(self, plan, target):
        self.containers = {}
        self.events = []
        self.snapshots = {}
        self.fail_start = False
        self.interrupt_start = False
        self.fail_policy = False
        self.writers = False
        for endpoint, path, running in ((plan["from"], plan["from"]["config"], True),
                                         (plan["to"], target, False)):
            self.containers[endpoint["id"]] = {
                "Id": endpoint["id"], "Image": endpoint["image"],
                "State": {"Running": running, "Status": "running" if running else "created",
                          "Restarting": False, "OOMKilled": False, "ExitCode": 0},
                "HostConfig": {"AutoRemove": False, "NetworkMode": "none",
                               "RestartPolicy": {"Name": "unless-stopped" if running else "no"}},
                "Mounts": [{"Destination": "/config", "Source": str(path), "Type": "bind", "RW": True}],
            }

    def container(self, identifier):
        return copy.deepcopy(self.containers[identifier])

    def image(self, identifier, version):
        return ["sha256:" + "e" * 64]

    def policy(self, identifier, policy):
        self.events.append(("policy", identifier, policy))
        if self.fail_policy:
            raise KeyboardInterrupt
        self.containers[identifier]["HostConfig"]["RestartPolicy"]["Name"] = policy

    def stop(self, identifier, _grace):
        self.events.append(("stop", identifier))
        self.containers[identifier]["State"].update(Running=False, Status="exited")

    def start(self, identifier):
        self.events.append(("start", identifier))
        self.containers[identifier]["State"].update(Running=not self.fail_start,
                                                    Status="exited" if self.fail_start else "running")
        if self.interrupt_start:
            raise KeyboardInterrupt

    def diff(self, _identifier):
        return 0, EMPTY_DIFF

    def no_writers(self, _dirs, stopped):
        if self.writers or any(self.container(c)["State"]["Running"] for c in stopped):
            raise Refuse("Unexpected writer.")

    @staticmethod
    def copy(source, dest):
        shutil.copytree(source, dest, symlinks=True, dirs_exist_ok=True)

    def save(self, image, archive):
        archive.write_text(image)

    def load(self, archive):
        self.events.append(("load", archive.read_text()))

    def run(self, *_args, **_kwargs):
        pass

    def restore(self, snapshot, source, target):
        restored = target / source.relative_to("/")
        shutil.copytree(self.snapshots[snapshot], restored, symlinks=True)
        return restored


class Workflow(unittest.TestCase):
    role = "A"

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / "private"
        self.root.mkdir(mode=0o700)
        self.run = self.root / "fixture"
        self.run.mkdir(mode=0o700)
        self.state = self.base / "baseline"
        make_config(self.state, self.role)
        self.target = self.run / "candidate"
        self.target.mkdir(mode=0o700)
        support = self.run / "support"
        support.mkdir(mode=0o700)
        for name in ("launch", "proxy"):
            (support / name).write_text("synthetic evidence")
        old = "sha256:" + OCI["2026.10.2" if self.role == "A" else "2026.12.2"][2]
        new = "sha256:" + OCI["2026.12.2"][2]
        uid, gid = os.geteuid(), os.getegid()
        self.plan = {
            "run": "fixture", "from": {"role": self.role, "id": OLD, "image": old,
                                         "config": str(self.state), "uid": uid, "gid": gid},
            "to": {"role": "B" if self.role == "A" else "C", "id": NEW,
                   "image": new, "uid": uid, "gid": gid},
            "uids": [uid], "recorder": RECORDER, "recovery_image": old,
            "required": [".storage/taskmate", ".storage/lovelace"], "reviewed_diff": EMPTY_DIFF,
            "writable_layer": "clean",
            "window_seconds": 600, "reserve_seconds": 120, "stop_grace": 15,
        }
        if self.role == "B":
            source = self.run / "mcp95"
            source.mkdir()
            (source / "manifest.json").write_text(json.dumps({"domain": "ha_mcp_tools", "version": "9.5.0"}))
            self.plan["mcp_sha256"] = tree_hash(source)
        self.host = FakeHost(self.plan, self.target)

    def transaction(self):
        return Transaction(self.root, self.host)

    def prepare(self):
        t = self.transaction()
        t.begin(self.plan)
        t.archive()
        self.host.snapshots[SNAPSHOT] = self.run / "image"
        t.verify_image(SNAPSHOT)
        return t

    def seal(self):
        t = self.prepare()
        t.freeze()
        t.seal()
        self.host.snapshots[STATE_SNAPSHOT] = self.run / "checkpoint"
        return t

    def stage(self):
        t = self.seal()
        t.verify_state(STATE_SNAPSHOT)
        t.stage()
        return t

    def migrate(self):
        shutil.rmtree(self.target / "custom_components/hacs")
        (self.target / "configuration.yaml").write_text("candidate-only state")

    def test_normal_cutover_and_post_acceptance_rollback(self):
        t = self.stage()
        t.start()
        self.migrate()
        t.accept()
        self.assertEqual(t.state["phase"], "accepted")
        self.assertFalse(self.host.container(OLD)["State"]["Running"])
        self.assertEqual(self.host.container(NEW)["HostConfig"]["RestartPolicy"]["Name"], "unless-stopped")
        self.transaction().rollback()
        self.assertEqual(self.transaction().state["phase"], "rolled_back")
        self.assertTrue(self.host.container(OLD)["State"]["Running"])
        self.assertFalse(self.host.container(NEW)["State"]["Running"])
        self.assertEqual((self.state / "configuration.yaml").read_text(), "fixture")
        self.assertEqual((self.target / "configuration.yaml").read_text(), "candidate-only state")

    def test_image_mount_and_launch_identity_mismatch(self):
        for field, replacement in (("Image", "sha256:" + "0" * 64),
                                   ("Mounts", []),
                                   ("HostConfig", {"AutoRemove": True, "RestartPolicy": {"Name": "no"}})):
            with self.subTest(field=field):
                current = self.host.containers[NEW][field]
                self.host.containers[NEW][field] = replacement
                with self.assertRaises(Refuse):
                    self.transaction().begin(self.plan)
                self.host.containers[NEW][field] = current
        self.assertEqual(self.host.events, [])

    def test_incomplete_and_corrupt_encrypted_restore(self):
        t = self.seal()
        incomplete = self.base / "incomplete"
        shutil.copytree(self.run / "checkpoint", incomplete)
        (incomplete / "config/.storage/taskmate").unlink()
        self.host.snapshots[STATE_SNAPSHOT] = incomplete
        with self.assertRaises(Refuse):
            t.verify_state(STATE_SNAPSHOT)
        with self.assertRaises(Refuse):
            t.stage()
        self.assertEqual(self.transaction().state["phase"], "sealed")

    def test_failed_start_leaves_recoverable_intent(self):
        t = self.stage()
        self.host.fail_start = True
        with self.assertRaises(Refuse):
            t.start()
        self.assertEqual(self.transaction().state["phase"], "starting")
        self.host.fail_start = False
        self.transaction().rollback()
        self.assertTrue(self.host.container(OLD)["State"]["Running"])

    def test_interrupted_start_returns_only_to_baseline(self):
        t = self.stage()
        self.host.interrupt_start = True
        with self.assertRaises(KeyboardInterrupt):
            t.start()
        self.host.interrupt_start = False
        with self.assertRaises(Refuse):
            self.transaction().start()
        self.transaction().rollback()
        actions = [action for action in self.host.events if action[0] in ("start", "stop")]
        self.assertEqual(actions, [("stop", OLD), ("start", NEW), ("stop", NEW), ("start", OLD)])

    def test_interrupted_freeze_requires_explicit_recovery(self):
        t = self.prepare()
        self.host.fail_policy = True
        with self.assertRaises(KeyboardInterrupt):
            t.freeze()
        self.host.fail_policy = False
        self.assertEqual(self.transaction().state["phase"], "freezing")
        self.transaction().freeze()
        self.assertEqual(self.transaction().state["phase"], "frozen")
        self.transaction().rollback()
        self.assertTrue(self.host.container(OLD)["State"]["Running"])

    def test_partial_stage_and_foreign_writer_fail_closed(self):
        t = self.seal()
        t.verify_state(STATE_SNAPSHOT)
        t.write("staging")
        (self.target / "partial").touch()
        with self.assertRaises(Refuse):
            t.stage()
        self.host.writers = True
        with self.assertRaises(Refuse):
            self.transaction().rollback()
        self.assertFalse(self.host.container(OLD)["State"]["Running"])

    def test_incompatible_candidate_or_baseline_state_never_started(self):
        t = self.stage()
        (self.target / "configuration.yaml").write_text("unexpected candidate write")
        with self.assertRaises(Refuse):
            t.start()
        (self.state / "configuration.yaml").write_text("unexpected baseline write")
        with self.assertRaises(Refuse):
            self.transaction().rollback()
        self.assertFalse(any(action[0] == "start" for action in self.host.events))

    def test_replaced_path_and_wrong_owner_refused(self):
        t = self.stage()
        self.target.rename(self.run / "moved")
        self.target.mkdir(mode=0o700)
        with self.assertRaises(Refuse):
            self.transaction().start()
        self.plan["from"]["uid"] += 1
        self.plan["uids"].append(self.plan["from"]["uid"])
        with self.assertRaises(Refuse):
            t.begin(self.plan)

    def test_wrong_checkpoint_selection_fails_with_valid_seal(self):
        t = self.seal()
        with self.assertRaises(Refuse):
            verify_bundle(self.run / "checkpoint", role="B", expected=t.state["seal"])
        pair = verify_bundle(self.run / "checkpoint", role="A", expected=t.state["seal"])
        self.assertEqual(pair["image"], self.plan["from"]["image"])

    def test_deadline_and_after_reboot_block_start(self):
        t = self.stage()
        t.write(boot_id="earlier boot")
        with self.assertRaisesRegex(Refuse, "rebooted"):
            t.start()
        t.write(boot_id=t.boot_id(), decision_monotonic=0)
        with self.assertRaisesRegex(Refuse, "deadline"):
            t.start()
        self.transaction().rollback()

    def test_required_layer_capture_rejects_original_image(self):
        self.plan["writable_layer"] = "captured"
        with self.assertRaisesRegex(Refuse, "Writable-layer disposition"):
            self.transaction().begin(self.plan)
        self.assertEqual(self.host.events, [])

    def test_corrupt_image_restore_prevents_freeze(self):
        t = self.transaction()
        t.begin(self.plan)
        t.archive()
        corrupt = self.base / "image"
        shutil.copytree(self.run / "image", corrupt)
        (corrupt / "image.tar").write_text("wrong")
        self.host.snapshots[SNAPSHOT] = corrupt
        with self.assertRaises(Refuse):
            t.verify_image(SNAPSHOT)
        with self.assertRaises(Refuse):
            t.freeze()


class MCPWorkflow(unittest.TestCase):
    def test_c_stages_new_component_and_rolls_back_to_b(self):
        example = Workflow()
        example.role = "B"
        example.setUp()
        try:
            t = example.stage()
            self.assertIn("9.5.0", (example.target / MCP).read_text())
            self.assertIn("9.2.0", (example.state / MCP).read_text())
            t.start()
            t.accept()
            example.transaction().rollback()
            self.assertEqual(example.transaction().plan["from"]["role"], "B")
            self.assertTrue(example.host.container(OLD)["State"]["Running"])
        finally:
            example.doCleanups()


class Artifacts(unittest.TestCase):
    def test_flock_blocks_a_second_process(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with locked(root):
                cp = subprocess.run([sys.executable, str(TOOL / "wd00.py"), "--root", directory,
                                     "status"], capture_output=True, text=True)
            self.assertNotEqual(cp.returncode, 0)
            self.assertIn("holds the transaction lock", cp.stderr)

    def test_secret_safe_cli_and_adapter_diagnostics(self):
        with tempfile.TemporaryDirectory(prefix="synthetic-secret-marker-") as directory:
            path = Path(directory) / "missing"
            cp = subprocess.run([sys.executable, str(TOOL / "wd00.py"), "tree-hash", str(path)],
                                capture_output=True, text=True)
            self.assertNotEqual(cp.returncode, 0)
            self.assertNotIn("synthetic-secret-marker", cp.stderr)
            self.assertNotIn("Traceback", cp.stderr)
        host = object.__new__(Host)
        host.environment, host.deadline = {}, None
        with patch("subprocess.run", side_effect=subprocess.CalledProcessError(
                1, ["restic", "synthetic-token"], output=b"synthetic-stdout", stderr=b"synthetic-error")):
            with self.assertRaisesRegex(Refuse, "^restic command failed or timed out"):
                host.run("restic", "synthetic-token")

    def test_tree_rejects_escape_and_owner(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "escape").symlink_to("/tmp")
            with self.assertRaises(Refuse):
                tree_hash(root)
            (root / "escape").unlink()
            with self.assertRaises(Refuse):
                tree_hash(root, [os.geteuid() + 1])

    def test_wal_is_checked_without_changing_original(self):
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory)
            root = parent / "config"
            root.mkdir()
            make_config(root, "A")
            conn = sqlite3.connect(root / RECORDER)
            try:
                conn.execute("PRAGMA journal_mode=WAL")
                conn.execute("PRAGMA wal_autocheckpoint=0")
                conn.execute("insert into schema_changes values (54)")
                conn.commit()
                wal = root / (RECORDER + "-wal")
                before = hash_file(wal)
                self.assertEqual(sqlite_check(root, RECORDER, full=True), 54)
                self.assertEqual(hash_file(wal), before)
            finally:
                conn.close()

    def test_oci_raw_identity_and_descriptor_mismatch(self):
        sha = "sha256:"
        media = "application/vnd.oci.image."
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / "config.json"
            manifest = root / "manifest.json"
            index = root / "index.json"
            atomic_json(config, {"architecture": "arm64", "os": "linux",
                                 "rootfs": {"diff_ids": [sha + "a" * 64]},
                                 "config": {"Labels": {"io.hass.version": "fixture"}}})
            atomic_json(manifest, {"schemaVersion": 2, "mediaType": media + "manifest.v1+json",
                                   "config": {"digest": sha + hash_file(config), "size": config.stat().st_size,
                                              "mediaType": media + "config.v1+json"},
                                   "layers": [{"digest": sha + "b" * 64, "size": 123}]})
            data = {"schemaVersion": 2, "mediaType": media + "index.v1+json",
                    "manifests": [{"platform": {"architecture": "arm64", "os": "linux"},
                                   "digest": sha + hash_file(manifest), "size": manifest.stat().st_size,
                                   "mediaType": media + "manifest.v1+json"}]}
            atomic_json(index, data)
            identities = lambda: {"fixture": tuple(hash_file(p) for p in (index, manifest, config))}
            expected = identities()
            self.assertEqual(verify_oci(root, "fixture", expected)["compressed_bytes"], 123)
            data["manifests"][0]["size"] += 1
            atomic_json(index, data)
            with self.assertRaisesRegex(Refuse, "pinned digests"):
                verify_oci(root, "fixture", expected)
            with self.assertRaisesRegex(Refuse, "ARM64 descriptor"):
                verify_oci(root, "fixture", identities())


if __name__ == "__main__":
    unittest.main()
