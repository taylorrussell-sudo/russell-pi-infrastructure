"""Synthetic toolkit contracts. No Docker daemon, credentials or network required."""
import copy
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
from unittest.mock import patch

TOOL = Path(__file__).resolve().parents[1] / "tools" / "wd00"
sys.path.insert(0, str(TOOL))

from artifacts import OCI, Refuse, atomic_json, hash_file, sqlite_check, tree_hash, verify_oci
from host import Host
from deployment import TOOL as ENTRYPOINT
from images import import_archive, pin, verify_local
from transaction import Transaction, locked, verify_bundle

OLD = "a" * 64
NEW = "b" * 64
RESTORED = "c" * 64
LIVE_SNAPSHOT = "3" * 64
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
    if role != "A":
        (path / ".storage/core.config_entries").write_text(
            '{"data":{"entries":[{"domain":"marketplace"}]}}')
    (path / MCP).write_text(json.dumps({"domain": "ha_mcp_tools", "version": "9.2.0"}))
    if role == "A":
        (path / "custom_components/hacs").mkdir()
        (path / "custom_components/hacs/manifest.json").write_text("{}")
    db = sqlite3.connect(path / RECORDER)
    db.executescript("create table schema_changes (schema_version);"
                     "insert into schema_changes values (53);"
                     "create table states (state_id integer primary key, last_updated_ts real);"
                     "insert into states values (1, 100);")
    db.close()


class FakeHost:
    socket = "/run/example/docker.sock"

    def __init__(self, case):
        self.case = case
        self.canonical = case.state
        self.selected = OLD
        self.images = {case.old_image: case.old_pin, case.new_image: case.new_pin}
        self.refs = {"fixture/old:stable": case.old_image,
                     "fixture/old:pinned": case.old_image, "fixture/new:pinned": case.new_image}
        self.containers = {}
        self.events = []
        self.snapshots = {}
        self.fail_start = False
        self.interrupt_start = False
        self.fail_policy = None
        self.writers = False
        self.ungated = False
        self.ready = True
        self.fail_compose_create = False
        self.abandon_image = None
        self.make_container(OLD, case.compose, running=True)

    def make_container(self, identifier, compose, *, running):
        model = json.loads(compose.read_text())
        service = model["services"]["homeassistant"]
        self.containers[identifier] = {
            "Id": identifier, "Image": self.refs[service["image"]],
            "State": {"Running": running, "Status": "running" if running else "created",
                      "Restarting": False, "OOMKilled": False, "ExitCode": 0},
            "Config": {"Labels": {"com.docker.compose.project": "fixture",
                                 "com.docker.compose.service": "homeassistant",
                                 "com.docker.compose.config-hash": self.compose_hash(None, compose, None)}},
            "HostConfig": {"AutoRemove": False, "NetworkMode": "none",
                           "RestartPolicy": {"Name": "unless-stopped"}},
            "Mounts": [{"Destination": "/config", "Source": str(self.canonical), "Type": "bind", "RW": True}],
        }
        if running:
            self.containers[identifier]["mounted_inode"] = Transaction.inode(self.canonical)

    def container(self, identifier):
        return copy.deepcopy(self.containers[identifier])

    def image_details(self, identifier):
        identifier = self.refs.get(identifier, identifier)
        image = self.images[identifier]
        return identifier, {"Os": "linux", "Architecture": "arm64", "RootFS": {"Layers": image["layers"]},
                            "Config": {"Labels": {"io.hass.version": image["version"]}}}

    def image_ids(self):
        return set(self.images)

    def compose_model(self, _args, path):
        return json.loads(path.read_text())

    def compose_hash(self, _args, path, _service):
        return hash_file(path)

    def compose_id(self, _args, _path, _service):
        return self.selected

    def compose_create(self, _args, path, _service, *, recreate):
        self.events.append(("compose-create", recreate))
        if self.fail_compose_create:
            raise KeyboardInterrupt
        self.selected = RESTORED if json.loads(path.read_text())["services"]["homeassistant"][
            "image"] == "fixture/old:pinned" else NEW
        self.make_container(self.selected, path, running=False)

    def unit_property(self, unit, prop):
        if prop == "NeedDaemonReload":
            return "no"
        if prop == "KillMode":
            return "control-group"
        if prop == "Unit":
            return "example-backup.service"
        if prop == "ActiveState":
            return "active"
        if self.ungated:
            return "unguarded"
        kind = "backup" if unit == "example-backup.service" else ("launch" if prop == "ExecStart" else "stop")
        return ("{ argv[]=" + f"{ENTRYPOINT} --root {self.case.root} --socket {self.socket} guard {kind}"
                + " ; ignore_errors=no ; }")

    def mounted_inode(self, container):
        return container["mounted_inode"]

    def policy(self, identifier, policy):
        self.events.append(("policy", identifier, policy))
        self.containers[identifier]["HostConfig"]["RestartPolicy"]["Name"] = policy
        if self.fail_policy == policy:
            raise KeyboardInterrupt

    def stop(self, identifier, _grace):
        self.events.append(("stop", identifier))
        self.containers[identifier]["State"].update(Running=False, Status="exited")

    def start(self, identifier):
        self.events.append(("start", identifier))
        self.containers[identifier]["State"].update(Running=not self.fail_start,
                                                    Status="exited" if self.fail_start else "running")
        self.containers[identifier]["mounted_inode"] = Transaction.inode(self.canonical)
        if self.interrupt_start:
            raise KeyboardInterrupt

    def diff(self, _identifier):
        return 0, EMPTY_DIFF

    def no_writers(self, _dirs, *, allowed=()):
        if self.writers or any(c["State"]["Running"] and c["Id"] not in allowed
                              for c in self.containers.values()):
            raise Refuse("Unexpected writer.")

    def readiness(self, _url, _token, version):
        if not self.ready:
            raise Refuse("Authenticated readiness failed.")
        self.events.append(("ready", version))

    def backup(self, _argv):
        self.events.append(("backup", self.selected))
        dest = self.case.base / "live-snapshot"
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(self.canonical, dest)
        self.snapshots[LIVE_SNAPSHOT] = dest
        self.snapshot_time = datetime.now(timezone.utc).isoformat()

    def snapshot(self, _id):
        return {"time": self.snapshot_time, "paths": [str(self.canonical)]}

    @staticmethod
    def copy(source, dest):
        shutil.copytree(source, dest, symlinks=True, dirs_exist_ok=True)

    def save(self, image, archive):
        self.case.write_archive(archive, self.images[image])

    def load(self, archive):
        self.events.append(("load", archive.name))
        if self.abandon_image:
            self.images[self.abandon_image] = self.case.old_pin

    def run(self, *_args, **_kwargs):
        pass

    def restic_backup(self, path, _tag):
        snapshot = SNAPSHOT if path.name == "image" else STATE_SNAPSHOT
        self.snapshots[snapshot] = path
        return snapshot

    def restore(self, snapshot, _source, target):
        return shutil.copytree(self.snapshots[snapshot], target, symlinks=True, dirs_exist_ok=True)


class Workflow(unittest.TestCase):
    role = "A"
    use_index = False

    @staticmethod
    def raw_config(version):
        return json.dumps({"os": "linux", "architecture": "arm64",
                           "config": {"Labels": {"io.hass.version": version}},
                           "rootfs": {"diff_ids": ["sha256:" + "e" * 64]}}).encode()

    @classmethod
    def make_pin(cls, version):
        config = "sha256:" + hashlib.sha256(cls.raw_config(version)).hexdigest()
        index, child, _ = OCI[version]
        return {"ids": ["sha256:" + index, "sha256:" + child, config], "config": config,
                "version": version, "manifest": "sha256:" + child, "layers": ["sha256:" + "e" * 64]}

    @classmethod
    def write_archive(cls, path, expected):
        with tarfile.open(path, "w") as bundle:
            for name, data in (("manifest.json", b'[{"Config":"config.json"}]'),
                               ("config.json", cls.raw_config(expected["version"]))):
                member = tarfile.TarInfo(name)
                member.size = len(data)
                bundle.addfile(member, io.BytesIO(data))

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
        support = self.support = self.run / "support"
        support.mkdir(mode=0o700)
        for name in ("launch", "proxy"):
            (support / name).write_text("synthetic evidence")
        self.compose = self.base / "compose.yaml"
        self.backup_script = self.base / "backup"
        self.backup_script.write_text("synthetic backup")
        self.old_pin = self.make_pin("2026.10.2" if self.role == "A" else "2026.12.2")
        self.new_pin = self.make_pin("2026.12.2")
        key = 0 if self.use_index else 2
        self.old_image, self.new_image = (self.old_pin["ids"][key], self.new_pin["ids"][key])
        self.patches = patch("transaction.pin", side_effect=self.fake_pin)
        self.patches.start()
        self.addCleanup(self.patches.stop)
        uid, gid = os.geteuid(), os.getegid()
        self.plan = {
            "run": "fixture", "from": {"role": self.role, "id": OLD, "image": self.old_image,
                                         "config": str(self.state), "uid": uid, "gid": gid},
            "to": {"role": "B" if self.role == "A" else "C", "image": self.new_image,
                   "ref": "fixture/new:pinned"},
            "uids": [uid], "recorder": RECORDER, "recovery_image": self.old_image,
            "rollback_ref": "fixture/old:pinned",
            "required": [".storage/taskmate", ".storage/lovelace"], "reviewed_diff": EMPTY_DIFF,
            "writable_layer": "clean", "window_seconds": 600, "reserve_seconds": 120, "stop_grace": 15,
            "deployment": {"compose": str(self.compose), "project": "fixture",
                           "service": "homeassistant", "backup_argv": [str(self.backup_script)],
                           "backup_inputs": {str(self.backup_script): hash_file(self.backup_script)},
                           "launch_unit": "example.service", "backup_unit": "example-backup.service",
                           "backup_timer": "example-backup.timer", "snapshot_config": str(self.state),
                           "readiness": "http://127.0.0.1:8123/api/config"},
        }
        for path, image in ((self.compose, "fixture/old:stable"),
                            (support / "candidate.compose.yaml", "fixture/new:pinned"),
                            (support / "rollback.compose.yaml", "fixture/old:pinned")):
            service = {"image": image, "restart": "unless-stopped",
                       "volumes": [{"source": str(self.state), "target": "/config", "type": "bind"}]}
            if path != self.compose:
                service.update(platform="linux/arm64", pull_policy="never")
            atomic_json(path, {"name": "fixture", "services": {"homeassistant": service}})
        if self.role == "B":
            source = self.run / "mcp95"
            source.mkdir()
            (source / "manifest.json").write_text(json.dumps({"domain": "ha_mcp_tools", "version": "9.5.0"}))
            self.plan["mcp_sha256"] = tree_hash(source)
        self.host = FakeHost(self)

    def fake_pin(self, _support, endpoint):
        return self.old_pin if endpoint["role"] == "A" else self.new_pin

    def transaction(self):
        return Transaction(self.root, self.host)

    def prepare(self):
        from wd00 import prepare
        t = self.transaction()
        prepare(t, self.plan)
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

    def migrate(self, *, progress=True):
        if self.role == "A":
            shutil.rmtree(self.state / "custom_components/hacs")
            (self.state / ".storage/core.config_entries").write_text(
                '{"data":{"entries":[{"domain":"marketplace"}]}}')
        (self.state / "configuration.yaml").write_text("candidate-only state")
        if progress:
            with sqlite3.connect(self.state / RECORDER) as db:
                db.execute("insert into states values (2, 200)")

    def evidence(self):
        token = self.base / "readiness"
        token.write_text("synthetic")
        report = self.base / "evidence.json"
        atomic_json(report, {"run": self.plan["run"], "role": self.plan["to"]["role"], "container": NEW,
                             **dict.fromkeys(("marketplace", "recorder", "dashboard", "mcp", "launch"), "reviewed")})
        return token, report

    def test_normal_cutover_and_post_acceptance_rollback(self):
        from wd00 import promote
        t = self.prepare()
        canonical_inode = Transaction.inode(self.state)
        promote(t)
        self.migrate()
        t.guard("backup")
        t.accept(LIVE_SNAPSHOT, *self.evidence())
        self.assertEqual(t.state["phase"], "accepted")
        self.assertFalse(self.host.container(OLD)["State"]["Running"])
        self.assertEqual(self.host.container(NEW)["HostConfig"]["RestartPolicy"]["Name"], "unless-stopped")
        with self.assertRaises(Refuse):
            self.host.stop(NEW, 15)
            t.guard("backup")
        self.transaction().guard("launch")
        self.transaction().guard("backup")
        self.assertEqual((self.host.snapshots[LIVE_SNAPSHOT] / "configuration.yaml").read_text(),
                         "candidate-only state")
        self.assertNotEqual(Transaction.inode(self.state), canonical_inode)
        self.assertIn("fixture/new:pinned", self.compose.read_text())
        self.transaction().rollback()
        self.assertEqual(self.transaction().state["phase"], "rolled_back")
        self.assertTrue(self.host.container(RESTORED)["State"]["Running"])
        self.assertFalse(self.host.container(NEW)["State"]["Running"])
        self.assertEqual(Transaction.inode(self.state), canonical_inode)
        self.assertIn("fixture/old:pinned", self.compose.read_text())
        self.transaction().guard("backup")
        self.assertEqual((self.host.snapshots[LIVE_SNAPSHOT] / "configuration.yaml").read_text(), "fixture")
        self.assertEqual((self.target / "configuration.yaml").read_text(), "candidate-only state")

    def test_guard_requires_actual_mount_and_compose_selection(self):
        t = self.stage()
        t.start()
        self.migrate()
        active = self.host.containers[NEW]
        mounted = active["mounted_inode"]
        active["mounted_inode"] = t.state["selections"]["original"]["inode"]
        with self.assertRaisesRegex(Refuse, "canonical directory inode"):
            t.guard("backup")
        active["mounted_inode"] = mounted
        active["Config"]["Labels"]["com.docker.compose.config-hash"] = "other"
        with self.assertRaisesRegex(Refuse, "canonical Compose service"):
            t.guard("backup")
        self.assertFalse(any(event[0] == "backup" for event in self.host.events))

    def test_existing_backup_program_drift_blocks_scheduled_run(self):
        t = self.stage()
        t.start()
        self.backup_script.write_text("unreviewed selection")
        with self.assertRaisesRegex(Refuse, "backup entrypoint or input files changed"):
            self.transaction().guard("backup")

    def test_pinned_image_and_guard_contract_fail_closed(self):
        actual = self.host.containers[OLD]["Image"]
        self.host.containers[OLD]["Image"] = "sha256:" + "0" * 64
        with self.assertRaises(Refuse):
            self.transaction().begin(self.plan)
        self.host.containers[OLD]["Image"] = actual
        self.host.ungated = True
        with self.assertRaisesRegex(Refuse, "missing the exact WD-00 guard"):
            self.transaction().begin(self.plan)
        self.assertEqual(self.host.events, [])

    def test_incomplete_encrypted_restore_blocks_staging(self):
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

    def test_interrupted_reconciliation_recovers_previous_paths_and_selection(self):
        t = self.stage()
        self.host.fail_compose_create = True
        with self.assertRaises(KeyboardInterrupt):
            t.start()
        self.assertEqual(self.transaction().state["phase"], "reconciling")
        self.assertIn("fixture/new:pinned", self.compose.read_text())
        with self.assertRaises(Refuse):
            self.transaction().guard("backup")
        with self.assertRaises(Refuse):
            self.transaction().guard("launch")
        self.host.fail_compose_create = False
        self.transaction().rollback()
        self.assertEqual(self.transaction().state["phase"], "rolled_back")
        self.assertIn("fixture/old:pinned", self.compose.read_text())
        self.assertTrue(self.host.container(RESTORED)["State"]["Running"])

    def test_resume_crash_after_directory_exchange(self):
        t = self.stage()
        from deployment import Deployment
        with patch.object(Deployment, "publish", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                t.start()
        self.assertEqual(self.transaction().state["phase"], "reconciling")
        self.assertEqual(Transaction.inode(self.state), t.state["stage_inode"])
        self.assertIn("fixture/old:stable", self.compose.read_text())
        self.transaction().start()
        self.assertTrue(self.host.container(NEW)["State"]["Running"])
        self.assertEqual(Transaction.inode(self.state), t.state["stage_inode"])

    def test_failed_and_interrupted_start_refuses_resume(self):
        for fault in ("fail_start", "interrupt_start"):
            with self.subTest(fault=fault):
                instance = Workflow()
                instance.setUp()
                try:
                    t = instance.stage()
                    setattr(instance.host, fault, True)
                    with self.assertRaises((Refuse, KeyboardInterrupt)):
                        t.start()
                    self.assertEqual(instance.transaction().state["phase"], "starting")
                    with self.assertRaises(Refuse):
                        instance.transaction().start()
                    setattr(instance.host, fault, False)
                    instance.transaction().rollback()
                    self.assertTrue(instance.host.container(RESTORED)["State"]["Running"])
                finally:
                    instance.doCleanups()

    def test_no_accept_without_readiness_progress_or_scheduled_coverage(self):
        t = self.stage()
        t.start()
        self.migrate(progress=False)
        evidence = self.evidence()
        self.host.ready = False
        with self.assertRaisesRegex(Refuse, "Authenticated readiness"):
            t.accept(LIVE_SNAPSHOT, *evidence)
        self.host.ready = True
        with self.assertRaisesRegex(Refuse, "guarded backup job"):
            t.accept(LIVE_SNAPSHOT, *evidence)
        t.guard("backup")
        with self.assertRaisesRegex(Refuse, "persisted writes"):
            t.accept(LIVE_SNAPSHOT, *evidence)
        self.assertEqual(self.transaction().state["phase"], "candidate")

    def test_stale_or_incomplete_backup_refuses_acceptance(self):
        t = self.stage()
        t.start()
        self.migrate()
        t.guard("backup")
        real_time = self.host.snapshot_time
        self.host.snapshot_time = datetime(2000, 1, 1, tzinfo=timezone.utc).isoformat()
        with self.assertRaisesRegex(Refuse, "Snapshot does not belong"):
            t.accept(LIVE_SNAPSHOT, *self.evidence())
        self.host.snapshot_time = real_time
        (self.host.snapshots[LIVE_SNAPSHOT] / "www").rename(self.base / "lost-www")
        with self.assertRaisesRegex(Refuse, "Frontend resource directory"):
            t.accept(LIVE_SNAPSHOT, *self.evidence())

    def test_interrupt_after_acceptance_intent_and_restart_policy(self):
        t = self.stage()
        t.start()
        self.migrate()
        t.guard("backup")
        evidence = self.evidence()
        self.host.fail_policy = "unless-stopped"
        with self.assertRaises(KeyboardInterrupt):
            t.accept(LIVE_SNAPSHOT, *evidence)
        self.assertEqual(self.transaction().state["phase"], "committing")
        with self.assertRaises(Refuse):
            self.transaction().guard("backup")
        self.host.stop(NEW, 15)
        self.host.fail_policy = None
        with self.assertRaises(Refuse):
            self.transaction().accept(STATE_SNAPSHOT, *evidence)
        self.transaction().accept(LIVE_SNAPSHOT, *evidence)
        self.assertTrue(self.host.container(NEW)["State"]["Running"])
        self.assertEqual(self.transaction().state["phase"], "accepted")

    def test_unexpected_writer_or_path_blocks_switch(self):
        t = self.stage()
        self.host.writers = True
        with self.assertRaisesRegex(Refuse, "writer"):
            t.start()
        self.host.writers = False
        (self.target / "configuration.yaml").write_text("incompatible replacement")
        with self.assertRaisesRegex(Refuse, "configuration differs"):
            self.transaction().start()
        self.assertFalse(any(action[0] == "start" for action in self.host.events))

    def test_snapshot_only_recovers_exact_release(self):
        t = self.seal()
        with self.assertRaises(Refuse):
            verify_bundle(self.run / "checkpoint", role="B", expected=t.state["seal"])
        pair = verify_bundle(self.run / "checkpoint", role="A", expected=t.state["seal"])
        self.assertEqual(pair["image"], self.plan["from"]["image"])

    def test_deadline_and_reboot_prevent_start(self):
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

    def test_index_digest_runtime_and_config_digest_import(self):
        instance = Workflow()
        instance.use_index = True
        instance.setUp()
        try:
            t = instance.stage()
            t.start()
            instance.migrate()
            t.guard("backup")
            t.accept(LIVE_SNAPSHOT, *instance.evidence())
            self.assertEqual(instance.host.container(NEW)["Image"], instance.new_pin["ids"][0])
            archive = instance.run / "image/image.tar"
            instance.host.images = {}
            instance.host.abandon_image = instance.old_pin["config"]
            self.assertEqual(import_archive(instance.host, archive, instance.old_pin, clean=True),
                             [instance.old_pin["config"]])
            with self.assertRaises(Refuse):
                import_archive(instance.host, archive, instance.old_pin, clean=True)
        finally:
            instance.doCleanups()

    def test_platform_must_match_even_for_known_index(self):
        identifier = self.old_pin["ids"][0]
        variant = copy.deepcopy(self.old_pin)
        variant["layers"] = ["sha256:" + "0" * 64]
        self.host.images[identifier] = variant
        with self.assertRaisesRegex(Refuse, "selected ARM64"):
            verify_local(self.host, identifier, self.old_pin)

    def test_pin_recognizes_the_specific_published_index(self):
        version = "2026.10.2"
        index, manifest, config = ["sha256:" + item for item in OCI[version]]
        with patch("images.verify_oci", return_value={"manifest": manifest, "image": config,
                                                     "diff_ids": self.old_pin["layers"]}):
            resolved = pin(self.support, {"role": "A", "image": index})
        self.assertEqual(resolved["ids"], [index, manifest, config])
        self.assertEqual(resolved["config"], config)


class MCPWorkflow(unittest.TestCase):
    def test_c_stages_component_and_rolls_back_to_canonical_b(self):
        example = Workflow()
        example.role = "B"
        example.setUp()
        try:
            t = example.stage()
            self.assertIn("9.5.0", (example.target / MCP).read_text())
            self.assertIn("9.2.0", (example.state / MCP).read_text())
            t.start()
            example.migrate()
            t.guard("backup")
            t.accept(LIVE_SNAPSHOT, *example.evidence())
            example.transaction().rollback()
            self.assertEqual(example.transaction().state["selection"]["role"], "B")
            self.assertIn("9.2.0", (example.state / MCP).read_text())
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

    def test_authenticated_readiness_requires_normal_expected_release(self):
        host = object.__new__(Host)
        host.deadline = None
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "token"
            path.write_text("synthetic-auth")
            normal = {"state": "RUNNING", "version": "2026.12.2",
                      "safe_mode": False, "recovery_mode": False}
            with patch("host.request.build_opener") as create:
                opener = create.return_value
                response = opener.open.return_value.__enter__.return_value
                response.read.return_value = json.dumps(normal).encode()
                host.readiness("http://127.0.0.1:8123/api/config", path, "2026.12.2")
                query = opener.open.call_args.args[0]
                self.assertEqual(query.get_header("Authorization"), "Bearer synthetic-auth")
                for change in ({"state": "STARTING"}, {"safe_mode": True}, {"version": "2026.10.2"}):
                    response.read.return_value = json.dumps(normal | change).encode()
                    with self.assertRaises(Refuse):
                        host.readiness("http://127.0.0.1:8123/api/config", path, "2026.12.2")
                opener.open.reset_mock()
                with self.assertRaises(Refuse):
                    host.readiness("https://example.invalid/api/config", path, "2026.12.2")
                opener.open.assert_not_called()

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
