"""Optional smoke test using real local Restic and rsync, never user credentials."""
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import time

from test_wd00 import make_config, RECORDER
from artifacts import atomic_json, hash_file, tree_hash
from host import Host
from transaction import verify_bundle
from snapshots import HA_FILES, discover
from system_recovery import export_system, verify_system


@unittest.skipUnless(shutil.which("restic") and shutil.which("rsync"),
                     "real Restic and rsync are not both available")
class UtilitySmoke(unittest.TestCase):
    def test_random_staging_archive_and_bounded_system_restore(self):
        with tempfile.TemporaryDirectory() as path:
            root = Path(path)
            host = object.__new__(Host)
            host.deadline = None
            password = root / "secret"
            password.write_text(secrets.token_hex(32))
            host.environment = {key: value for key, value in os.environ.items()
                                if key in {"PATH", "LD_LIBRARY_PATH"}}
            host.environment.update(RESTIC_REPOSITORY=str(root / "repo"), RESTIC_PASSWORD_FILE=str(password),
                                    RESTIC_CACHE_DIR=str(root / "cache"))
            host.run("restic", "init")
            program = root / "program"
            program.mkdir(mode=0o700)
            tool = program / "wd00.py"
            tool.write_text("# Exact synthetic program.")
            tool.chmod(0o700)
            atomic_json(program / "revision.json", {"revision": "a" * 40,
                        "files": {"wd00.py": hash_file(tool)}})
            dropin = root / "backup.conf"
            dropin.write_text("[Service]\n")
            dropin.chmod(0o600)
            site = {"dropin": str(dropin), "system_archive": "/raspberry-pi-system/wd00"}
            atomic_json(root / "site.json", site)
            atomic_json(root / "enrollment.json", {"fixture": True})
            media = {"mount": "/example/disconnected-usb", "repository": "d" * 64,
                     "uuid": "fixture-uuid", "serial": "fixture-serial"}
            software = {**media, "snapshot": "e" * 64, "offline": {"frontend": True}}
            atomic_json(root / "receipt-A.json", {"image_media": software})
            atomic_json(root / "removable.json", media)
            atomic_json(root / "transaction.json", {"plan": {"run": "fixture"}, "phase": "prepared",
                                                    "image_media": software})
            support = root / "fixture/support"
            support.mkdir(parents=True)
            for name in ("original", "rollback", "final", "candidate"):
                path = support / f"{name}.compose.yaml"
                path.write_text("fixture")
                path.chmod(0o600)
            (root / "large-image.tar").write_text("excluded")
            with patch("deployment.TOOL", tool):
                digest = export_system(root, host, site)
            self.assertFalse((root / "system-export/large-image.tar").exists())
            self.assertTrue((root / "system-export/removable.json").is_file())
            stage = root / "random-tmp-44bb"
            stage.mkdir()
            ha = stage / "home-assistant"
            ha.mkdir()
            make_config(ha / "config", "A")
            (ha / "docker").mkdir()
            (ha / "docker/compose.yaml").write_text("synthetic")
            system = stage / "raspberry-pi-system"
            system.mkdir()
            shutil.copytree(root / "system-export", system / "wd00")
            started = time.time()
            for category in (ha.name, system.name, "music-assistant", "russell-calendar"):
                (stage / category).mkdir(exist_ok=True)
                subprocess.run(["restic", "backup", "--tag", category, category], cwd=stage, env=host.environment,
                               capture_output=True, check=True)
            receipt = {"started": started, "ended": time.time(), "system": digest}
            snapshot = discover(host, receipt)
            self.assertTrue(HA_FILES.issubset(host.archive_paths(snapshot, HA_FILES, timeout=30)))
            self.assertNotIn("/home-assistant/config", host.snapshot(snapshot, timeout=30)["paths"])
            self.assertEqual(discover(host), snapshot)
            self.assertEqual(discover(host, snapshot=snapshot), snapshot)
            cli = Path(__file__).resolve().parents[1] / "tools/wd00/wd00.py"
            result = subprocess.run([sys.executable, str(cli), "--socket", str(root / "missing.sock"),
                                     "qualify-snapshot", "--snapshot", snapshot], env=host.environment,
                                    capture_output=True, text=True, check=True)
            self.assertIn("PASS    encrypted HA archive selector", result.stdout)
            self.assertNotIn(snapshot, result.stderr)
            restore = root / "archive-restore"
            restore.mkdir()
            host.restore(snapshot, Path("/home-assistant"), restore)
            self.assertEqual((restore / "docker/compose.yaml").read_text(), "synthetic")
            proof = verify_system(root, host, site, receipt)
            self.assertEqual(proof["revision"], "a" * 40)
            from runtime_capture import comparable

            self.assertEqual(json.loads((root / "system-proof.json").read_text())["removable"],
                             comparable(software))

    def test_encrypted_checkpoint_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            original = root / "original"
            make_config(original, "A")
            (original / "www/link.js").symlink_to("fixture.js")
            os.link(original / "www/fixture.js", original / "www/hard.js")
            os.setxattr(original / "www/fixture.js", "user.wd00-fixture", b"value")
            bundle = root / "bundle"
            bundle.mkdir()
            (bundle / "config").mkdir()
            support = bundle / "support"
            support.mkdir()
            (support / "launch").write_text("synthetic")
            password = root / "password"
            password.write_text(secrets.token_hex(32))
            password.chmod(0o600)
            host = object.__new__(Host)
            host.deadline = None
            host.environment = {key: value for key, value in os.environ.items()
                                if key in {"PATH", "LD_LIBRARY_PATH"}}
            host.environment.update(RESTIC_REPOSITORY=str(root / "test-repository"),
                                    RESTIC_PASSWORD_FILE=str(password), RESTIC_CACHE_DIR=str(root / "cache"))
            host.copy(original, bundle / "config")
            digest = tree_hash(original)
            self.assertEqual(tree_hash(bundle / "config"), digest)
            record = bundle / "pair.json"
            atomic_json(record, {"format": 1, "role": "A", "versions": ["2026.10.2", "9.2.0"],
                                 "uids": [os.geteuid()], "config_sha256": digest, "schema": 53,
                                 "support_sha256": tree_hash(support), "recorder": RECORDER,
                                 "required": [".storage/taskmate", ".storage/lovelace"]})
            host.run("restic", "init")
            created = host.restic_backup(bundle, "wd00-synthetic")
            snapshot, = json.loads(host.run("restic", "snapshots", "--json", "--tag", "wd00-synthetic"))
            self.assertEqual(created, snapshot["id"])
            restore = root / "restore"
            restore.mkdir()
            restored = host.restore(snapshot["id"], bundle, restore)
            self.assertEqual(verify_bundle(restored, role="A", expected=hash_file(record))["schema"], 53)

            wrong_password = root / "wrong-password"
            wrong_password.write_text(secrets.token_hex(32))
            host.environment["RESTIC_PASSWORD_FILE"] = str(wrong_password)
            rejected = subprocess.run(["restic", "snapshots"], env=host.environment, capture_output=True)
            self.assertNotEqual(rejected.returncode, 0)
