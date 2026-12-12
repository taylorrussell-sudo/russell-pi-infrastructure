"""Synthetic USB, runtime, and utility replacement checks."""
from contextlib import contextmanager
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import shutil
import stat
import tarfile
import tempfile
import unittest
from unittest.mock import Mock, patch

import test_wd00

OLD = test_wd00.OLD
from artifacts import OCI, Refuse, atomic_json, hash_file
from host import Host
from removable import (REPOSITORY, enroll_medium, inspect_medium, read_enrollment,
                       repository, require_room, restore_image)
from runtime_capture import (capture, comparable, draft_review, file_record, inspect_source,
                             software_path, verify_image_delta, verify_source)
from system_recovery import switch_program


def private(path):
    path.mkdir(mode=0o700)
    return path


class DeviceChecks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.mount = private(Path(self.tmp.name) / "mounted")
        self.device = self.mount.stat().st_dev
        self.host = Mock()
        major = f"{os.major(self.device)}:{os.minor(self.device)}"
        self.entry = {"target": str(self.mount), "source": "/dev/example1", "maj:min": major,
                      "fsroot": "/", "fstype": "ext4", "vfs-options": "rw,nosuid"}
        self.partition = {"path": "/dev/example1", "type": "part", "maj:min": major, "uuid": "test-uuid",
                          "fstype": "ext4"}
        self.disk = {"path": "/dev/example", "type": "disk", "maj:min": "8:0", "tran": "usb",
                     "serial": "example-device", "children": [self.partition]}
        self.host.run.side_effect = lambda prog, *_, **__: json.dumps(
            {"filesystems": [self.entry]} if prog == "findmnt" else {"blockdevices": [self.disk]}).encode()

    def test_mount_and_enrolled_device_qualification(self):
        actual, device = inspect_medium(self.host, self.mount)
        self.assertEqual(device, self.device)
        self.assertEqual(actual["uuid"], "test-uuid")
        self.assertEqual(actual["serial"], "example-device")
        self.assertIn("--tree", self.host.run.call_args.args)

    def test_untrusted_transport_bind_mount_and_ambiguous_uuid_refused(self):
        self.disk["tran"] = "nvme"
        with self.assertRaisesRegex(Refuse, "USB disk"):
            inspect_medium(self.host, self.mount)
        self.disk["tran"] = "usb"
        self.entry["fsroot"] = "/subdirectory"
        with self.assertRaisesRegex(Refuse, "directly mounted"):
            inspect_medium(self.host, self.mount)
        self.entry["fsroot"] = "/"
        self.disk["children"].append({**self.partition, "maj:min": "8:99"})
        with self.assertRaisesRegex(Refuse, "unique filesystem UUID"):
            inspect_medium(self.host, self.mount)

    def test_wrong_confirmation_does_not_initialize_repository(self):
        with self.assertRaisesRegex(Refuse, "serial or filesystem UUID"):
            enroll_medium(Path(self.tmp.name), self.host, self.mount, "wrong", "example-device", None)
        self.assertFalse((self.mount / REPOSITORY).exists())

    def test_capacity_refuses_image_without_reserve(self):
        with self.assertRaisesRegex(Refuse, "including reserve"):
            require_room(350_000_000, 349_000_000)


@unittest.skipUnless(shutil.which("restic"), "real Restic is unavailable")
class ResticRemovable(unittest.TestCase):
    def test_encrypted_archive_cycle_uses_isolated_repository_and_detects_wrong_id(self):
        with tempfile.TemporaryDirectory() as work:
            base = Path(work)
            home = private(base / "control")
            mount = private(base / "usb")
            medium = {"mount": str(mount), "uuid": "fixture", "serial": "fixture-serial", "fstype": "ext4"}
            device = mount.stat().st_dev
            key = base / "password"
            key.write_text(secrets.token_hex(25))
            key.chmod(0o600)
            host = Host()
            host.environment.update(RESTIC_REPOSITORY="intentionally-invalid:cloud",
                                    RESTIC_PASSWORD="not-the-local-test-password")
            original_fstat = os.fstat

            def mock_disk(fd):
                info = original_fstat(fd)
                # Fixture files are colocated. Only model the off-media key device.
                if info.st_ino == key.stat().st_ino:
                    return Mock(st_dev=device + 1, st_ino=info.st_ino, st_size=info.st_size)
                return info

            original_stat = Path.stat

            def mock_stat(path, *args, **kwargs):
                info = original_stat(path, *args, **kwargs)
                if path in (key, home):
                    values = list(info)
                    values[2] = device + 1
                    return os.stat_result(values)
                return info

            # Keep PATH and library settings, but the actual Restic command strips backend credentials.
            with patch("removable.inspect_medium", return_value=(medium, device)), \
                 patch.object(Path, "stat", mock_stat), patch("removable.os.fstat", side_effect=mock_disk):
                record = enroll_medium(home, host, mount, "fixture", "fixture-serial", key)
                self.assertEqual(read_enrollment(home), record)
                source = private(base / "image")
                version = "2026.10.2"
                pin = test_wd00.Workflow.make_pin(version)
                archive = source / "image.tar"
                test_wd00.Workflow.write_archive(archive, pin)
                info = {"id": pin["config"], "pin": pin, "sha256": hash_file(archive), "bytes": archive.stat().st_size}
                atomic_json(source / "image.json", info)
                with repository(home, host, record, key) as (repo, _):
                    snapshot = repo.backup(source, "synthetic-image", info["bytes"])
                receipt = {"snapshot": snapshot, "source": str(source), "uuid": record["uuid"],
                           "serial": record["serial"], "repository": record["repository"], "image": info}
                with self.assertRaisesRegex(Refuse, "differs from enrollment"):
                    with repository(home, host, {**record, "serial": "wrong-usb"}, key):
                        pass
                with self.assertRaisesRegex(Refuse, "repository identity mismatch"):
                    with repository(home, host, {**record, "repository": "d" * 64}, key):
                        pass
                restored = restore_image(home, host, receipt, key, private(base / "restored"))
                self.assertEqual(hash_file(restored), info["sha256"])
                with self.assertRaisesRegex(Refuse, "does not match the exact"):
                    restore_image(home, host, {**receipt, "image": {**info, "sha256": "0" * 64}},
                                  key, private(base / "bad-restore"))


def tar_bytes(entries):
    result = io.BytesIO()
    with tarfile.open(fileobj=result, mode="w") as bundle:
        for name, data in entries.items():
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            bundle.addfile(entry, io.BytesIO(data))
    return result.getvalue()


class RuntimeChecks(unittest.TestCase):
    def test_runtime_stream_copies_only_approved_paths_and_counts_packages(self):
        entries = {"etc/local-software": b"needed", "config/private": b"excluded",
                   "usr/lib/python3.14/site-packages/example-1.0.dist-info/METADATA":
                   b"Name: Example\nVersion: 1.0\n"}

        @contextmanager
        def stream(_identifier):
            yield io.BytesIO(tar_bytes(entries))

        host = Mock(export_container=stream)
        output = io.BytesIO()
        with tarfile.open(fileobj=output, mode="w") as overlay:
            payload, packages = inspect_source(host, OLD, ("etc/local-software",), overlay)
        self.assertEqual(set(payload), {"etc/local-software"})
        self.assertEqual(packages["example"][0], "1.0")
        with tarfile.open(fileobj=io.BytesIO(output.getvalue())) as result:
            self.assertEqual(result.getnames(), ["etc/local-software"])
        for unsafe in ("/config/auth", "etc/ssh/key", "usr/lib/.env", "../relative", "var/log/app"):
            with self.subTest(unsafe=unsafe), self.assertRaises(Refuse):
                software_path(unsafe)

    def test_complete_live_capture_counts_added_and_modified_packages(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            destination = private(root / "build")
            baseline = {f"example-{i}": "1.0" for i in range(1627)}
            live = {**baseline, **{f"example-{i}": "2.0" for i in range(25)},
                    **{f"extra-{i}": "1.0" for i in range(22)}}
            atomic_json(root / "base.json", baseline)
            atomic_json(root / "live.json", live)
            atomic_json(root / "config.json", {"config": {"Cmd": ["core"]}})
            entries = {f"usr/lib/python3.14/site-packages/{name}-{version}.dist-info/METADATA":
                       f"Name: {name}\nVersion: {version}\n".encode() for name, version in live.items()}
            delta = {path: "A" for path in entries
                     if "extra-" in path or "-2.0." in path}
            delta["etc/test-policy"] = "C"
            delta["config/secret"] = "C"
            entries.update({"etc/test-policy": b"required", "config/secret": b"excluded"})
            review = {**draft_review(delta), "reviewed_no_secrets": True}
            atomic_json(root / "review.json", review)
            version = "2026.10.2"
            index, manifest, config = ("sha256:" + value for value in OCI[version])
            layer = ["sha256:" + "a" * 64]

            @contextmanager
            def source(_identifier):
                yield io.BytesIO(tar_bytes(entries))

            host = Mock(export_container=source)
            host.container.return_value = {"Image": index, "Mounts": [{"Destination": "/config"}]}
            host.image_details.return_value = (index, {"Os": "linux", "Architecture": "arm64",
                    "Config": {"Labels": {"io.hass.version": version}}, "RootFS": {"Layers": layer}})
            host.run.return_value = "".join(f"{code} /{path}\n" for path, code in delta.items()).encode()
            with patch("runtime_capture.verify_oci",
                       return_value={"image": config, "manifest": manifest, "diff_ids": layer}):
                counts = capture(host, OLD, root, version, root / "review.json", root / "base.json",
                                 root / "live.json", destination)
            self.assertEqual(counts, {"base": 1627, "live": 1649, "added": 22, "modified": 25, "removed": 0})
            receipt = json.loads((destination / "runtime.json").read_text())
            with tarfile.open(destination / "overlay.tar") as overlay:
                self.assertNotIn("config/secret", overlay.getnames())
                self.assertIn("etc/test-policy", overlay.getnames())
            verify_source(host, OLD, receipt)
            entries["etc/test-policy"] = b"changed after review"
            with self.assertRaisesRegex(Refuse, "software bytes"):
                verify_source(host, OLD, receipt)

    def test_image_delta_rejects_hidden_payload_and_wrong_diff_identity(self):
        with tempfile.TemporaryDirectory() as path:
            archive = Path(path) / "image.tar"
            contents = {"usr/local/bin/example": b"recovered!", "usr/local/bin/.wh.old": b""}
            entry = tarfile.TarInfo("usr/local/bin/example")
            entry.size = len(contents[entry.name])
            launch = {"Cmd": ["core"]}
            base = "sha256:" + "a" * 64
            receipt = {"format": 1, "base_layers": [base], "launch": comparable(launch),
                       "payload": {entry.name: file_record(entry, io.BytesIO(contents[entry.name]), entry.name)},
                       "deleted": ["usr/local/bin/old"]}

            def write(layer, digest=None):
                manifest = json.dumps([{"Config": "cfg", "Layers": ["base", "delta"]}]).encode()
                config = json.dumps({"config": launch, "rootfs": {"diff_ids": [
                    base, digest or "sha256:" + hashlib.sha256(layer).hexdigest()]}}).encode()
                archive.write_bytes(tar_bytes({"manifest.json": manifest, "cfg": config, "delta": layer}))

            write(tar_bytes(contents))
            verify_image_delta(archive, receipt)
            write(tar_bytes(contents), "sha256:" + "b" * 64)
            with self.assertRaisesRegex(Refuse, "uncompressed digest"):
                verify_image_delta(archive, receipt)
            write(tar_bytes({**contents, "config/hidden": b"bad"}))
            with self.assertRaisesRegex(Refuse, "unreviewed path"):
                verify_image_delta(archive, receipt)


class TransactionChecks(unittest.TestCase):
    def test_removable_proof_gates_freeze_and_cloud_remains_state_store(self):
        example = test_wd00.Workflow()
        example.setUp()
        self.addCleanup(example.doCleanups)
        from offline_image import qualify_image
        from wd00 import prepare

        example.plan["image_store"] = "removable"
        expected = example.old_pin
        original_details = example.host.image_details

        def details(reference):
            identity, selected = original_details(reference)
            return identity, {**selected, "Size": 10240}

        example.host.image_details = details
        record = {"format": 1, "repository": "d" * 64, "uuid": "usb-uuid", "serial": "usb-serial"}
        atomic_json(example.root / "removable.json", record)
        calls = []
        media_snapshot = "e" * 64

        class Repo:
            mount_fd = 0

            def backup(self, source, tag, size):
                calls.append((source.name, tag))
                return media_snapshot

        @contextmanager
        def mount(*_args, **_kwargs):
            yield Repo(), record["repository"]

        t = example.transaction()
        with patch("wd00.repository", mount), patch("transaction.repository", mount), \
             patch("wd00.free_bytes", return_value=4 * 1024**3):
            prepared = prepare(t, example.plan, example.base / "private-key")
        self.assertEqual(prepared["removable_snapshot"], media_snapshot)
        self.assertEqual(calls, [("image", "wd00-fixture-image")])
        self.assertNotIn("image_snapshot", t.state)
        with self.assertRaisesRegex(Refuse, "native offline boot"):
            t.freeze()

        archive = example.run / "image/image.tar"
        with patch("offline_image.platform.machine", return_value="aarch64"), \
             patch("offline_image.os.sysconf", return_value=16384), \
             patch("offline_image.isolated_host", return_value=Mock()), \
             patch("offline_image.restore_image", return_value=archive), \
             patch("offline_image.import_archive", return_value=[expected["config"]]) as imported, \
             patch("offline_image.boot_smoke", side_effect=Refuse("synthetic boot failed")) as boot:
            with self.assertRaisesRegex(Refuse, "synthetic boot failed"):
                qualify_image(t, "test.sock", 42, None, 30)
            self.assertNotIn("offline", t.state["image_media"])
            boot.side_effect = None
            qualify_image(t, "test.sock", 42, None, 30)
            self.assertTrue(imported.call_args.kwargs["clean"])

        with self.assertRaisesRegex(Refuse, "encrypted System recovery"):
            t.freeze()
        atomic_json(example.root / "system-proof.json", {
            "transaction": ["fixture", "prepared"], "removable": comparable(t.state["image_media"])})
        # Device is no longer opened. All subsequent state snapshots use the existing cloud host adapter.
        with patch("transaction.repository", side_effect=AssertionError("USB must remain unused")):
            t.freeze()
            t.seal()
            state = example.host.restic_backup(t.run / "checkpoint", "wd00-state")
            t.verify_state(state)
            receipt = json.loads((example.root / "receipt-A.json").read_text())
            self.assertEqual(receipt["image_media"]["snapshot"], media_snapshot)
            self.assertEqual(receipt["state_snapshot"], test_wd00.STATE_SNAPSHOT)
            self.assertNotIn("image_snapshot", receipt)
            t.stage()
            t.start()
            t.rollback()
            t.guard()
            self.assertEqual(t.state["phase"], "rolled_back")



class UpgradeChecks(unittest.TestCase):
    def test_atomic_install_preserves_previous_and_rollback_is_repeatable(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            versions = ("a" * 40, "b" * 40)
            for name, sha in zip(("program", "program-inactive"), versions):
                target = private(root / name)
                tool = target / "wd00.py"
                tool.write_text(f"# {sha}")
                tool.chmod(stat.S_IRUSR | stat.S_IWUSR | stat.S_IXUSR)
                atomic_json(target / "revision.json", {"revision": sha, "files": {"wd00.py": hash_file(tool)}})
            host = Mock()
            self.assertEqual(switch_program(host, root, *versions)["active"], versions[1])
            self.assertEqual(switch_program(host, root, *versions)["retained"], versions[0])
            self.assertEqual(switch_program(host, root, *reversed(versions))["active"], versions[0])
