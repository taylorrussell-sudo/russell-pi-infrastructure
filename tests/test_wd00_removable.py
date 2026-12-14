"""Synthetic USB, runtime, and utility replacement checks."""
from contextlib import contextmanager, redirect_stderr, redirect_stdout
import base64
from datetime import datetime
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import secrets
import shutil
import stat
import sys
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
from runtime_capture import (capture, comparable, file_record, inspect_source, package_file, runtime_audit,
                             software_path, verify_image_delta, verify_source)
from system_recovery import switch_program, verify_program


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


SITE_PACKAGES = "usr/local/lib/python3.14/site-packages"
CERTIFI_PATH = f"{SITE_PACKAGES}/certifi/cacert.pem"
CERTIFI_DIST = f"{SITE_PACKAGES}/certifi-2026.11.20.dist-info"
# Synthetic public CA certificate for wd00-fixture.example. The key was discarded.
PUBLIC_CA = b"""-----BEGIN CERTIFICATE-----
MIIBQDCB86ADAgECAgIQkjAFBgMrZXAwHzEdMBsGA1UEAwwUd2QwMC1maXh0dXJl
LmV4YW1wbGUwHhcNMjYxMjEzMjM0ODIwWhcNMzYxMjEwMjM0ODIwWjAfMR0wGwYD
VQQDDBR3ZDAwLWZpeHR1cmUuZXhhbXBsZTAqMAUGAytlcAMhAD7NnvUt0u8oKsfO
WR13xCYQn20L2iXU+wajE5S6YPNEo1MwUTAdBgNVHQ4EFgQUo2x5T5X9fKcjf3Xj
28XmhkaRy48wHwYDVR0jBBgwFoAUo2x5T5X9fKcjf3Xj28XmhkaRy48wDwYDVR0T
AQH/BAUwAwEB/zAFBgMrZXADQQAK/q4rmKOjy+t7NLrrC7hLTezWXhM9JQTFJGYY
qeZSTz77PbtX+NNGYETytAR9ioMZ6zqzPULcobenVOYd6igE
-----END CERTIFICATE-----
"""
PRIVATE_KEY_MARKER = b"-----BEGIN PRIVATE KEY-----\nZml4dHVyZQ==\n-----END PRIVATE KEY-----\n"


def certifi_entries(bundle, *, claimed=None, record_path=f"{CERTIFI_DIST}/RECORD"):
    digest = hashlib.sha256(bundle if claimed is None else claimed).digest()
    encoded = base64.urlsafe_b64encode(digest).decode().rstrip("=")
    return {CERTIFI_PATH: bundle,
            f"{CERTIFI_DIST}/METADATA": b"Name: certifi\nVersion: 2026.11.20\n",
            record_path: f"certifi/cacert.pem,sha256={encoded},{len(bundle)}\n".encode()}


class RuntimeChecks(unittest.TestCase):
    def test_runtime_audit_cli_persists_private_report(self):
        from deployment import shared_lock

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            program = private(root / "program") / "wd00.py"
            source = Path(__file__).resolve().parents[1] / "tools/wd00/wd00.py"
            shutil.copyfile(source, program)
            program.chmod(0o700)
            atomic_json(program.parent / "revision.json", {
                "revision": "a" * 40, "files": {"wd00.py": hash_file(program)}})
            lock = root / "backup.lock"
            lock.touch(mode=0o600)
            atomic_json(root / "site.json", {"shared_lock": str(lock), "service": "homeassistant"})
            atomic_json(root / "enrollment.json", {"config": str(private(root / "config"))})
            report = private(root / "review") / "audit.json"
            path = "etc/example-software"
            data = b"synthetic software"

            @contextmanager
            def export(_identifier):
                yield io.BytesIO(tar_bytes({path: data}))

            host = Mock(export_container=export)
            host.named_container.return_value = {"Id": OLD, "State": {"Running": True}}
            host.run.return_value = f"C /{path}\n".encode()
            argv = [str(program), "--root", str(root), "runtime-audit", "--output", str(report)]
            stdout = io.StringIO()
            umask = os.umask(0o077)
            try:
                with patch.object(sys, "argv", argv), patch("host.Host", return_value=host), \
                     patch("deployment.shared_lock", side_effect=lambda file: shared_lock(file, owner=os.geteuid())), \
                     redirect_stdout(stdout), redirect_stderr(io.StringIO()):
                    runpy.run_path(str(program), run_name="__main__")
            finally:
                os.umask(umask)

            self.assertEqual(json.loads(stdout.getvalue()),
                             {"changes": 1, "owners": 0, "exceptions": 1, "excluded": 0})
            self.assertEqual(stat.S_IMODE(report.stat().st_mode), 0o600)
            persisted = json.loads(report.read_text())
            self.assertEqual(persisted["source"], OLD)
            self.assertEqual(persisted["payload"][path]["sha256"], hashlib.sha256(data).hexdigest())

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
        for unsafe in ("/config/auth", "etc/ssh/key", "usr/lib/.env", "../relative", "var/log/app",
                       "etc/ssl/example.PEM", CERTIFI_PATH):
            with self.subTest(unsafe=unsafe), self.assertRaises(Refuse):
                software_path(unsafe)

    def test_complete_live_capture_counts_added_and_modified_packages(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            destination = private(root / "build")
            baseline = {"certifi": ["2026.7.22"], **{f"example-{i}": ["1.0"] for i in range(1, 1627)}}
            live = {**baseline, "certifi": ["2026.11.20"], **{f"example-{i}": ["2.0"] for i in range(1, 25)},
                    **{f"extra-{i}": ["1.0"] for i in range(22)}}
            atomic_json(root / "base.json", baseline)
            atomic_json(root / "live.json", live)
            atomic_json(root / "config.json", {"config": {"Cmd": ["core"]}})
            entries = {f"usr/lib/python3.14/site-packages/{name}-{versions[0]}.dist-info/METADATA":
                       f"Name: {name}\nVersion: {versions[0]}\n".encode()
                       for name, versions in live.items() if name != "certifi"}
            delta = {path: "A" for path in entries if "extra-" in path or "-2.0." in path}
            certifi = certifi_entries(PUBLIC_CA)
            entries.update(certifi)
            delta.update(dict.fromkeys(certifi, "A"))
            delta[CERTIFI_PATH] = "C"
            delta["etc/test-policy"] = "C"
            delta["config/secret"] = "C"
            entries.update({"etc/test-policy": b"required", "config/secret": b"excluded"})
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
                       return_value={"image": config, "manifest": manifest, "diff_ids": layer}), \
                 patch.multiple("runtime_capture", CERTIFI_SHA256=hashlib.sha256(PUBLIC_CA).hexdigest(),
                                CERTIFI_BYTES=len(PUBLIC_CA)):
                def approve_audit():
                    review = runtime_audit(host, OLD)
                    atomic_json(root / "review.json", review)
                    approvals = {
                        path: {"fingerprint": entry["fingerprint"], "action": "include", "reason": "fixture"}
                        for path, entry in review["exceptions"].items()
                    }
                    atomic_json(root / "approvals.json", approvals)
                    return review, hash_file(root / "review.json")

                entries.update(certifi_entries(PUBLIC_CA + PRIVATE_KEY_MARKER))
                invalid, invalid_sha256 = approve_audit()
                self.assertIn(CERTIFI_PATH, invalid["exceptions"])
                with self.assertRaisesRegex(Refuse, "Only the pinned public Certifi bundle"):
                    capture(host, OLD, root, version, root / "review.json", root / "base.json",
                            root / "live.json", destination, invalid_sha256, root / "approvals.json")
                entries.update(certifi)
                review, audit_sha256 = approve_audit()
                self.assertEqual(review["owners"][CERTIFI_PATH], CERTIFI_DIST)
                self.assertNotIn(CERTIFI_PATH, review["exceptions"])
                with self.assertRaisesRegex(Refuse, "approved audit SHA-256"):
                    capture(host, OLD, root, version, root / "review.json", root / "base.json",
                            root / "live.json", destination, "0" * 64, root / "approvals.json")
                entries[CERTIFI_PATH] = PRIVATE_KEY_MARKER.ljust(len(PUBLIC_CA))
                with self.assertRaisesRegex(Refuse, "Certifi bundle bytes differ"):
                    capture(host, OLD, root, version, root / "review.json", root / "base.json",
                            root / "live.json", destination, audit_sha256, root / "approvals.json")
                self.assertFalse(any(destination.iterdir()))
                entries[CERTIFI_PATH] = PUBLIC_CA
                entries["etc/test-policy"] = b"changed!"
                with self.assertRaisesRegex(Refuse, "changed after"):
                    capture(host, OLD, root, version, root / "review.json", root / "base.json",
                            root / "live.json", destination, audit_sha256, root / "approvals.json")
                self.assertFalse(any(destination.iterdir()))
                entries["etc/test-policy"] = b"required"
                counts = capture(host, OLD, root, version, root / "review.json", root / "base.json",
                                 root / "live.json", destination, audit_sha256, root / "approvals.json")
            self.assertEqual(counts, {"base": 1627, "live": 1649, "added": 22, "modified": 25, "removed": 0})
            receipt = json.loads((destination / "runtime.json").read_text())
            with tarfile.open(destination / "overlay.tar") as overlay:
                self.assertNotIn("config/secret", overlay.getnames())
                self.assertIn("etc/test-policy", overlay.getnames())
                self.assertEqual(overlay.extractfile(CERTIFI_PATH).read(), PUBLIC_CA)
            verify_source(host, OLD, receipt)
            entries[CERTIFI_PATH] = PUBLIC_CA + PRIVATE_KEY_MARKER
            with self.assertRaisesRegex(Refuse, "software bytes"):
                verify_source(host, OLD, receipt)
            entries[CERTIFI_PATH] = PUBLIC_CA
            entries["etc/test-policy"] = b"changed after review"
            with self.assertRaisesRegex(Refuse, "software bytes"):
                verify_source(host, OLD, receipt)

    def test_certifi_audit_refuses_private_mixed_unexpected_and_unattributed_pem(self):
        cases = {
            "private key": certifi_entries(PRIVATE_KEY_MARKER),
            "mixed certificates and key": certifi_entries(PUBLIC_CA + PRIVATE_KEY_MARKER),
            "unexpected text": certifi_entries(PUBLIC_CA + b"# unexpected local addition\n"),
            "mismatched hash": certifi_entries(PUBLIC_CA, claimed=b"other bundle"),
            "wrong package": certifi_entries(PUBLIC_CA, record_path=f"{SITE_PACKAGES}/other-1.dist-info/RECORD"),
            "wrong installation root": certifi_entries(
                PUBLIC_CA, record_path=f"opt/lib/site-packages/certifi-2026.11.20.dist-info/RECORD"),
        }
        with patch.multiple("runtime_capture", CERTIFI_SHA256=hashlib.sha256(PUBLIC_CA).hexdigest(),
                            CERTIFI_BYTES=len(PUBLIC_CA)):
            for scenario, entries in cases.items():
                with self.subTest(scenario=scenario):
                    entries[f"{SITE_PACKAGES}/other/local.pem"] = PUBLIC_CA

                    @contextmanager
                    def source(_identifier):
                        yield io.BytesIO(tar_bytes(entries))

                    host = Mock(export_container=source)
                    host.run.return_value = "".join(f"C /{path}\n" for path in entries).encode()
                    report = runtime_audit(host, OLD)
                    self.assertIn(CERTIFI_PATH, report["exceptions"])
                    self.assertIn(f"{SITE_PACKAGES}/other/local.pem", report["excluded"])
                    self.assertNotIn("BEGIN PRIVATE KEY", json.dumps(report))

    def test_inventory_deduplicates_agreement_and_rejects_conflicts(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "inventory.json"
            atomic_json(path, {"test_pkg": ["1", "1"], "other": ["2"]})
            self.assertEqual(package_file(path), {"test-pkg": "1", "other": "2"})
            for invalid in (["1", "2"], [], ["1", None]):
                atomic_json(path, {"test": invalid})
                with self.assertRaisesRegex(Refuse, "conflicting or invalid"):
                    package_file(path)

    def test_audit_attributes_ten_thousand_paths_and_reports_only_exceptions(self):
        prefix = "usr/lib/python3.14/site-packages/"
        metadata = prefix + "package-1.dist-info/METADATA"
        record = prefix + "package-1.dist-info/RECORD"
        entries = {metadata: b"Name: package\nVersion: 1\n"}
        entries.update({prefix + f"package/module{i}.py": b"fixture = True\n" for i in range(10_002)})
        # One file has a matching package RECORD but still needs content review.
        secret_path = prefix + "package/synthetic.py"
        entries[secret_path] = b"password = '" + b"x" * 24 + b"'"
        entries[record] = "".join(f"{path.removeprefix(prefix)},sha256="
                                  f"{base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip('=')},"
                                  f"{len(data)}\n" for path, data in entries.items()).encode()
        entries["etc/fixture"] = b"unattributed"
        entries["config/private"] = b"synthetic private state"
        source_tar = tar_bytes(entries)

        @contextmanager
        def stream(_identifier):
            yield io.BytesIO(source_tar)

        host = Mock(export_container=stream)
        host.run.return_value = "".join(f"A /{path}\n" for path in entries).encode()
        report = runtime_audit(host, OLD)
        self.assertEqual(set(report["exceptions"]), {secret_path, "etc/fixture", record})
        self.assertGreater(len(report["owners"]), 10_000)
        self.assertIn("config/private", report["excluded"])
        self.assertNotIn("xxxxxxxxxx", json.dumps(report))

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

            def backup(self, source, tag, size, *, timeout):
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
                qualify_image(t, "test.sock", None, 30)
            self.assertNotIn("offline", t.state["image_media"])
            boot.side_effect = None
            qualify_image(t, "test.sock", None, 30)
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

    def test_stopped_runtime_failure_keeps_transaction_frozen_and_reserve(self):
        example = test_wd00.Workflow()
        example.setUp()
        self.addCleanup(example.doCleanups)
        t = example.prepare()
        t.freeze()
        t.plan.update(image_store="removable", writable_layer="captured")
        t.write(runtime_verify_seconds=12)
        self.assertEqual(t.runtime_budget(), 39)
        with patch.object(t, "runtime_receipt", return_value={}), \
             patch("transaction.verify_source", side_effect=Refuse("synthetic drift")):
            with self.assertRaisesRegex(Refuse, "Select rollback"):
                t.seal()
        self.assertEqual(t.state["phase"], "frozen")
        self.assertFalse((t.run / "checkpoint").exists())
        t.write(runtime_verify_seconds=210)
        with self.assertRaisesRegex(Refuse, "rollback reserve"):
            t.runtime_budget()


class IsolationAndJobs(unittest.TestCase):
    def test_production_socket_alias_cannot_be_visible_from_lab(self):
        from lab import ensure_masked

        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            production = base / "production.sock"
            production.touch()
            process = private(base / "process")
            lab_view = process / "root" / production.relative_to("/")
            lab_view.parent.mkdir(parents=True)
            lab_view.symlink_to(production)
            with self.assertRaisesRegex(Refuse, "production Docker"):
                ensure_masked(process, [str(production)])
            lab_view.unlink()
            lab_view.touch()
            ensure_masked(process, [str(production)])

    def test_lab_uses_private_containerd_and_refuses_wrong_config_before_import(self):
        from lab import check_lab, layout

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            files = layout(root)
            atomic_json(files["docker_cfg"], {})
            primary = Mock(socket=str(root / "primary.sock"))
            files["socket"].touch()
            Path(primary.socket).touch()
            args = {"--host": "unix://" + str(files["socket"]), "--config-file": str(files["docker_cfg"]),
                    "--containerd": "/run/containerd/containerd.sock"}
            with patch("lab.lab_processes", return_value=(51, 52)), \
                 patch("lab.options", side_effect=[(root, args), (root, {"--config": str(files["ctr_cfg"])})]):
                with self.assertRaisesRegex(Refuse, "dedicated execution configuration"):
                    check_lab(primary, files["socket"], empty=True)
            primary.run.assert_not_called()

    def test_listening_socket_must_belong_to_the_selected_pid(self):
        from lab import owns_socket

        with tempfile.TemporaryDirectory() as directory:
            proc = Path(directory)
            fd = private(proc / "fd")
            net = private(proc / "net")
            (net / "unix").write_text("Num RefCount Protocol Flags Type St Inode Path\n"
                                      "000: 00000002 00000000 00010000 0001 01 12345 /example.sock\n")
            (fd / "3").symlink_to("socket:[54321]")
            self.assertFalse(owns_socket(proc, "/example.sock"))
            (fd / "4").symlink_to("socket:[12345]")
            self.assertTrue(owns_socket(proc, "/example.sock"))

    def test_job_respects_backup_slot_and_only_runs_preparation(self):
        from preparation import require_slot, submit

        for hour, minute, limit in ((2, 30, 60), (3, 59, 60), (2, 25, 300)):
            with self.subTest(hour=hour, minute=minute), self.assertRaises(Refuse):
                require_slot(limit, datetime(2026, 12, 13, hour, minute))
        require_slot(1800, datetime(2026, 12, 13, 4, 0))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            host = Mock(socket="/synthetic/docker.sock")
            with patch("preparation.require_slot"):
                with self.assertRaisesRegex(Refuse, "non-disruptive"):
                    submit(host, root, "/synthetic/wd00.py", "a" * 40, "denied", 600, ["promote"])
                result = submit(host, root, "/synthetic/wd00.py", "a" * 40, "proof", 600,
                                ["media-verify", "--confirmed"])
            self.assertEqual(result["phase"], "submitted")
            arguments = host.run.call_args.args
            self.assertIn("--property=KillMode=control-group", arguments)
            self.assertIn("--property=RuntimeMaxSec=600s", arguments)
            self.assertTrue((root / "preparation-jobs/proof.json").is_file())

    def test_job_progress_is_retained_and_revision_mismatch_refuses_execution(self):
        from preparation import run_worker, submit

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            host = Mock(socket="/synthetic/docker.sock")
            operation = ["runtime-audit", "--output", "/synthetic/audit.json"]
            revision = "a" * 40
            with patch("preparation.require_slot"):
                submit(host, root, "/synthetic/wd00.py", revision, "audit", 600, operation)
                with self.assertRaisesRegex(Refuse, "submitted preparation unit"):
                    run_worker(root, "/synthetic/wd00.py", "b" * 40, host.socket, "audit", 600, operation)

                def child(_args, **options):
                    options["stderr"].write(b"WD-00: Found one private exception\n")

                real_read = Path.read_bytes

                def read(path):
                    if path == Path("/proc/self/cgroup"):
                        return b"0::/system.slice/wd00-prep-audit.service\n"
                    return real_read(path)

                with patch.object(Path, "read_bytes", read), \
                     patch("preparation.subprocess.run", side_effect=child):
                    outcome = run_worker(root, "/synthetic/wd00.py", revision, host.socket, "audit", 600, operation)
            self.assertEqual(outcome["phase"], "passed")
            log = root / "preparation-jobs/audit.log"
            self.assertEqual(log.read_text(), "WD-00: Found one private exception\n")
            self.assertEqual(stat.S_IMODE(log.stat().st_mode), 0o600)

    def test_native_smoke_requires_integration_dependencies_and_synthetic_flows(self):
        from offline_image import boot_smoke
        from runtime_capture import SMOKE_IMPORTS

        container_id = "f" * 64
        host = Mock()
        host.run.side_effect = [container_id.encode(), b"", b""]
        host.container.return_value = {"State": {"Running": True}}
        with patch("offline_image.inspect_source", return_value=({}, {})):
            boot_smoke(host, "sha256:" + "a" * 64, {"packages": comparable({})}, 30)
        smoke = host.run.call_args.args
        for name in ("ha_mcp", "hyundai_kia_connect_api", "lennoxs30api", "authlib", "starlette", "uvicorn"):
            self.assertIn(name, smoke)
        self.assertIn("JSONRPCRequest", smoke[-len(SMOKE_IMPORTS) - 1])
        self.assertIn("jwt.decode", smoke[-len(SMOKE_IMPORTS) - 1])
        self.assertIn("none", host.run.call_args_list[0].args)
        host.stop.assert_called_once_with(container_id, 15)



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

    def test_successive_revisions_preserve_history_through_interrupted_exchange(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            a, b, c = ("a" * 40, "b" * 40, "c" * 40)

            def stage(_host, _source, sha, path):
                private(path)
                tool = path / "wd00.py"
                tool.write_text(f"# {sha}")
                tool.chmod(0o700)
                atomic_json(path / "revision.json", {"revision": sha, "files": {"wd00.py": hash_file(tool)}})

            stage(None, None, a, root / "program")
            atomic_json(root / "site.json", {"example": True})
            enrolled = hash_file(root / "site.json")
            host = Mock()
            with patch("system_recovery.install_program", side_effect=stage):
                atomic_json(root / "system-proof.json", {"revision": a, "site": enrolled})
                switch_program(host, root, a, b, source=root)
                atomic_json(root / "system-proof.json", {"revision": b, "site": enrolled})
                with patch("system_recovery.exchange", side_effect=Refuse("interrupted")):
                    with self.assertRaisesRegex(Refuse, "interrupted"):
                        switch_program(host, root, b, c, source=root)
                self.assertEqual(verify_program(root / "program")["revision"], b)
                self.assertEqual(verify_program(root / "program-history" / a)["revision"], a)
                switch_program(host, root, b, c, source=root)
            self.assertEqual(switch_program(host, root, c, b)["active"], b)
            self.assertEqual(switch_program(host, root, b, a)["active"], a)
            self.assertEqual(verify_program(root / "program-history" / c)["revision"], c)
            self.assertEqual(hash_file(root / "site.json"), enrolled)
