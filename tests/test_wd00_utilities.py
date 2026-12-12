"""Optional smoke test using real local Restic and rsync, never user credentials."""
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import tempfile
import unittest

from test_wd00 import make_config, RECORDER
from artifacts import atomic_json, hash_file, tree_hash
from host import Host
from transaction import verify_bundle


@unittest.skipUnless(shutil.which("restic") and shutil.which("rsync"),
                     "real Restic and rsync are not both available")
class UtilitySmoke(unittest.TestCase):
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
