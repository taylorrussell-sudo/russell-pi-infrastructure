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
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
from unittest.mock import patch
from types import SimpleNamespace

TOOL = Path(__file__).resolve().parents[1] / "tools" / "wd00"
sys.path.insert(0, str(TOOL))

from artifacts import OCI, Refuse, atomic_json, hash_file, sqlite_check, tree_hash, verify_oci
from host import Host
from deployment import TOOL as ENTRYPOINT, shared_lock, trust_file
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
        self.snapshot_files = {}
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
            "Config": {"Labels": {"com.docker.compose.project": "homeassistant",
                                 "com.docker.compose.project.config_files": str(self.case.compose),
                                 "com.docker.compose.service": "homeassistant",
                                 "com.docker.compose.config-hash": self.compose_hash(None, compose, None)}},
            "Name": "/homeassistant",
            "HostConfig": {"AutoRemove": False, "NetworkMode": "host",
                           "RestartPolicy": {"Name": service["restart"]}},
            "Mounts": [{"Destination": "/config", "Source": str(self.canonical), "Type": "bind", "RW": True}],
        }
        if running:
            self.containers[identifier]["mounted_inode"] = Transaction.inode(self.canonical)

    def container(self, identifier):
        return copy.deepcopy(self.containers[identifier])

    def named_container(self, name):
        assert name == "homeassistant"
        return self.container(self.selected)

    def versions(self):
        return "29.9.3", "5.7.1"

    def source_model(self, args, path):
        return self.compose_model(args, path)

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
        if getattr(self, "interrupt_create", False):
            raise KeyboardInterrupt

    def reboot(self):
        for identifier, container in self.containers.items():
            was_running = container["State"]["Running"]
            container["State"].update(Running=False, Status="exited")
            if was_running and container["HostConfig"]["RestartPolicy"]["Name"] == "unless-stopped":
                self.start(identifier)

    def unit_property(self, unit, prop):
        if prop == "NeedDaemonReload":
            return "no"
        if prop == "KillMode":
            return "control-group"
        if prop == "Type":
            return "oneshot"
        if prop == "User":
            return "root"
        if prop == "TimeoutStartUSec":
            return "30min"
        if prop == "Unit":
            return "example-backup.service"
        if prop == "ActiveState":
            return "active"
        if prop == "TimersCalendar":
            return "{ OnCalendar=*-*-* 03:00:00 ; }"
        if self.ungated:
            return "{ argv[]=" + str(self.case.backup_script) + " ; ignore_errors=no ; }"
        assert unit == "example-backup.service"
        return ("{ argv[]=" + f"{ENTRYPOINT} --root {self.case.root} --socket {self.socket} guard backup"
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
        dest.mkdir()
        shutil.copytree(self.canonical, dest / "config")
        (dest / "docker").mkdir()
        shutil.copy2(self.case.compose, dest / "docker/compose.yaml")
        self.snapshot_files[LIVE_SNAPSHOT] = dest
        self.snapshot_time = datetime.now(timezone.utc).isoformat()

    def snapshot(self, _id, *, timeout):
        return {"time": self.snapshot_time, "paths": ["/tmp/example-random-staging/abcd"], "tags": ["home-assistant"]}

    def snapshots(self, category, *, latest, timeout):
        assert category == "home-assistant"
        return [{"id": LIVE_SNAPSHOT, **self.snapshot(LIVE_SNAPSHOT, timeout=timeout)}]

    def archive_paths(self, _id, required, *, timeout):
        from snapshots import HA_FILES

        return HA_FILES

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
        self.snapshot_files[snapshot] = path
        return snapshot

    def restore(self, snapshot, _source, target, *, timeout=1800):
        return shutil.copytree(self.snapshot_files[snapshot], target, symlinks=True, dirs_exist_ok=True)


def mapped_root_ownership():
    """The cloud sandbox exposes these ancestors as unmapped host UID/GID."""
    original = Path.stat

    def path_stat(path, *args, **kwargs):
        result = original(path, *args, **kwargs)
        if str(path) in ("/tmp", "/") and result.st_uid == 65534:
            values = list(result)
            values[4:6] = [0, 0]
            return os.stat_result(values)
        return result

    return patch.object(Path, "stat", path_stat)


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
        ownership = mapped_root_ownership()
        ownership.start()
        self.addCleanup(ownership.stop)
        self.base = Path(self.temp.name)
        self.root = self.base / "private"
        self.root.mkdir(mode=0o700)
        system = patch("system_recovery.export_system", return_value="fixture-system-receipt")
        system.start()
        self.addCleanup(system.stop)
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
            "deployment": {"compose": str(self.compose), "project": "homeassistant",
                           "compose_owner": [uid, gid],
                           "service": "homeassistant", "backup_argv": [str(self.backup_script)],
                           "backup_inputs": {str(self.backup_script): hash_file(self.backup_script)},
                           "backup_unit": "example-backup.service",
                           "backup_timer": "example-backup.timer",
                           "readiness": "http://127.0.0.1:8123/api/config"},
        }
        for path, image in ((self.compose, "fixture/old:stable"),
                            (support / "candidate.compose.yaml", "fixture/new:pinned"),
                            (support / "final.compose.yaml", "fixture/new:pinned"),
                            (support / "rollback.compose.yaml", "fixture/old:pinned")):
            service = {"image": image, "restart": "unless-stopped", "container_name": "homeassistant",
                       "volumes": [{"source": str(self.state), "target": "/config", "type": "bind"}]}
            if path != self.compose:
                service.update(platform="linux/arm64", pull_policy="never")
            if path.name == "candidate.compose.yaml":
                service["restart"] = "no"
            atomic_json(path, {"name": "homeassistant", "services": {"homeassistant": service}})
        self.compose.chmod(0o664)
        self.state.chmod(0o775)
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
        self.host.snapshot_files[STATE_SNAPSHOT] = self.run / "checkpoint"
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
        t.guard()
        t.accept(LIVE_SNAPSHOT, *self.evidence())
        self.assertEqual(t.state["phase"], "accepted")
        self.assertFalse(self.host.container(OLD)["State"]["Running"])
        self.host.reboot()
        self.assertTrue(self.host.container(NEW)["State"]["Running"])
        self.assertEqual(self.host.container(NEW)["HostConfig"]["RestartPolicy"]["Name"], "unless-stopped")
        with self.assertRaises(Refuse):
            self.host.stop(NEW, 15)
            t.guard()
        self.host.start(NEW)
        self.transaction().guard()
        self.assertEqual((self.host.snapshot_files[LIVE_SNAPSHOT] / "config/configuration.yaml").read_text(),
                         "candidate-only state")
        self.assertNotEqual(Transaction.inode(self.state), canonical_inode)
        self.assertIn("fixture/new:pinned", self.compose.read_text())
        self.assertEqual(stat.S_IMODE(self.compose.stat().st_mode), 0o664)
        self.assertEqual(stat.S_IMODE(self.state.stat().st_mode), 0o775)
        self.transaction().rollback()
        self.assertEqual(self.transaction().state["phase"], "rolled_back")
        self.assertTrue(self.host.container(RESTORED)["State"]["Running"])
        self.assertFalse(self.host.container(NEW)["State"]["Running"])
        self.assertEqual(Transaction.inode(self.state), canonical_inode)
        self.assertIn("fixture/old:pinned", self.compose.read_text())
        self.transaction().guard()
        self.assertEqual((self.host.snapshot_files[LIVE_SNAPSHOT] / "config/configuration.yaml").read_text(), "fixture")
        self.assertEqual((self.target / "configuration.yaml").read_text(), "candidate-only state")

    def test_guard_requires_actual_mount_and_compose_selection(self):
        t = self.stage()
        t.start()
        self.migrate()
        active = self.host.containers[NEW]
        mounted = active["mounted_inode"]
        active["mounted_inode"] = t.state["selections"]["original"]["inode"]
        with self.assertRaisesRegex(Refuse, "canonical directory inode"):
            t.guard()
        active["mounted_inode"] = mounted
        active["Config"]["Labels"]["com.docker.compose.config-hash"] = "other"
        with self.assertRaisesRegex(Refuse, "canonical Compose service"):
            t.guard()
        self.assertFalse(any(event[0] == "backup" for event in self.host.events))

    def test_existing_backup_program_drift_blocks_scheduled_run(self):
        t = self.stage()
        t.start()
        self.backup_script.write_text("unreviewed selection")
        with self.assertRaisesRegex(Refuse, "backup entrypoint or input files changed"):
            self.transaction().guard()

    def test_pinned_image_and_guard_contract_fail_closed(self):
        actual = self.host.containers[OLD]["Image"]
        self.host.containers[OLD]["Image"] = "sha256:" + "0" * 64
        with self.assertRaises(Refuse):
            self.transaction().begin(self.plan)
        self.host.containers[OLD]["Image"] = actual
        self.host.ungated = True
        with self.assertRaisesRegex(Refuse, "backup command differs"):
            self.transaction().begin(self.plan)
        self.assertEqual(self.host.events, [])

    def test_interrupted_create_and_reboot_never_start_unaccepted_core(self):
        t = self.stage()
        self.host.interrupt_create = True
        with self.assertRaises(KeyboardInterrupt):
            t.start()
        self.assertEqual(self.host.container(NEW)["HostConfig"]["RestartPolicy"]["Name"], "no")
        self.host.reboot()
        self.assertFalse(self.host.container(NEW)["State"]["Running"])
        self.assertFalse(self.host.container(OLD)["State"]["Running"])
        self.host.interrupt_create = False
        self.transaction().rollback()
        self.host.reboot()
        self.assertTrue(self.host.container(RESTORED)["State"]["Running"])

    def test_snapshot_discovery_automated_without_staging_path_assumption(self):
        t = self.stage()
        t.start()
        self.migrate()
        t.guard()
        t.accept(None, *self.evidence())
        self.assertEqual(t.state["acceptance"]["snapshot"], LIVE_SNAPSHOT)

    def test_owner_private_group_preserved_and_other_group_member_refused(self):
        uid, gid = os.geteuid(), os.getegid()
        self.assertEqual(stat.S_IMODE(trust_file(self.compose, uid, gid).st_mode), 0o664)
        with self.assertRaisesRegex(Refuse, "owner/group"):
            trust_file(self.compose, uid + 1, gid)
        with patch("deployment.grp.getgrgid") as group, patch("deployment.pwd.getpwnam") as member:
            group.return_value.gr_mem = ["synthetic-untrusted-member"]
            member.return_value.pw_uid = uid + 1
            with self.assertRaisesRegex(Refuse, "group write"):
                trust_file(self.compose, uid, gid)

    def test_qualification_inventory_has_no_journal_or_backup_side_effect(self):
        from qualification import qualify

        args = SimpleNamespace(owner=[os.geteuid(), os.getegid()], metadata=self.root,
                               snapshots=False, backup_unit=None, timer=None, shared_lock=None,
                               token_file=None)
        with patch("qualification.pin", return_value=self.old_pin):
            report = qualify(self.host, self.root, args, None)
        self.assertEqual(report["canonical Docker deployment"], "PASS")
        self.assertEqual(report["release pins and critical configuration"], "PASS")
        self.assertEqual(report["encrypted HA archive selector"], "BLOCKED")
        self.assertFalse((self.root / "transaction.json").exists())
        self.assertEqual(self.host.events, [])

    def test_plan_generation_uses_canonical_ids_and_creates_pending_policy(self):
        from qualification import generate

        (self.root / "oci").mkdir()
        proxy = self.base / "proxy-evidence"
        proxy.write_text("synthetic")
        proxy.chmod(0o600)
        args = SimpleNamespace(run="generated-ab", to="B", candidate_ref="fixture/new:pinned",
                               rollback_ref="fixture/old:pinned", image_receipts=None,
                               layer="clean", diff=None, uid=[], window=600, reserve=120, proxy=proxy)
        with patch("qualification.pin", side_effect=self.fake_pin):
            result = generate(self.root, self.host, self.plan["deployment"], args)
        plan = json.loads(Path(result["plan"]).read_text())
        self.assertEqual(plan["from"]["id"], OLD)
        self.assertEqual(plan["from"]["config"], str(self.state))
        self.assertEqual(plan["to"]["image"], self.new_image)
        self.assertIn(".storage/taskmate", plan["required"])
        private = self.root / "generated-ab/support"
        for side, policy in (("candidate", "no"), ("final", "unless-stopped"), ("rollback", "unless-stopped")):
            service = json.loads((private / f"{side}.compose.yaml").read_text())["services"]["homeassistant"]
            self.assertEqual(service["restart"], policy)
            self.assertEqual(service["volumes"][0]["source"], str(self.state))
        self.assertFalse((self.root / "transaction.json").exists())

    def test_operator_backup_does_not_hold_either_lock(self):
        from wd00 import main

        atomic_json(self.root / "site.json", self.plan["deployment"])
        atomic_json(self.root / "enrollment.json", {"config": str(self.state)})
        args = SimpleNamespace(command="run-backup", root=self.root, socket=self.host.socket, confirmed=True)
        with patch("wd00.Host", return_value=self.host), patch("wd00.locked") as journal, \
             patch("wd00.shared_lock") as shared, patch.object(self.host, "run") as run:
            self.assertEqual(main(args)["backup"], "completed")
        journal.assert_not_called()
        shared.assert_not_called()
        run.assert_called_once_with("systemctl", "start", "example-backup.service", timeout=1900)

    def test_incomplete_encrypted_restore_blocks_staging(self):
        t = self.seal()
        incomplete = self.base / "incomplete"
        shutil.copytree(self.run / "checkpoint", incomplete)
        (incomplete / "config/.storage/taskmate").unlink()
        self.host.snapshot_files[STATE_SNAPSHOT] = incomplete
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
            self.transaction().guard()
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
        t.guard()
        with self.assertRaisesRegex(Refuse, "persisted writes"):
            t.accept(LIVE_SNAPSHOT, *evidence)
        self.assertEqual(self.transaction().state["phase"], "candidate")

    def test_stale_or_incomplete_backup_refuses_acceptance(self):
        t = self.stage()
        t.start()
        self.migrate()
        t.guard()
        real_time = self.host.snapshot_time
        self.host.snapshot_time = datetime(2000, 1, 1, tzinfo=timezone.utc).isoformat()
        with self.assertRaisesRegex(Refuse, "outside the guarded backup interval"):
            t.accept(LIVE_SNAPSHOT, *self.evidence())
        self.host.snapshot_time = real_time
        (self.host.snapshot_files[LIVE_SNAPSHOT] / "config/www").rename(self.base / "lost-www")
        with self.assertRaisesRegex(Refuse, "Frontend resource directory"):
            t.accept(LIVE_SNAPSHOT, *self.evidence())

    def test_interrupt_after_acceptance_intent_and_restart_policy(self):
        t = self.stage()
        t.start()
        self.migrate()
        t.guard()
        evidence = self.evidence()
        self.host.fail_policy = "unless-stopped"
        with self.assertRaises(KeyboardInterrupt):
            t.accept(LIVE_SNAPSHOT, *evidence)
        self.assertEqual(self.transaction().state["phase"], "committing")
        with self.assertRaises(Refuse):
            self.transaction().guard()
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
            t.guard()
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
            t.guard()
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

    def test_shared_backup_lock_is_distinct_and_fail_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shared = root / "existing-backup.lock"
            shared.touch(mode=0o600)
            with locked(root), shared_lock(shared, owner=os.geteuid()):
                child = subprocess.run(["flock", "-n", str(shared), "true"], capture_output=True)
                self.assertNotEqual(child.returncode, 0)
                with self.assertRaisesRegex(Refuse, "shared backup or maintenance lock is busy"):
                    with shared_lock(shared, owner=os.geteuid()):
                        self.fail("Two writers acquired the same flock.")
            with locked(root):
                # The existing backup job can still acquire its own lock while WD-00 is held.
                subprocess.run(["flock", "-n", str(shared), "true"], capture_output=True, check=True)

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
            with self.assertRaisesRegex(Refuse, "^restic command failed"):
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
