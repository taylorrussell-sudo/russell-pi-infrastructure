"""Synthetic WD-07 cache, encrypted restore and publication checks."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools/wd07"))

import cache_excludes as cache
import integrate
import deployment


IMAGE = "sha256:" + "a" * 64
THUMB = ".cache/thumbnails/" + "1" * 64 + "_64_v2.png"
NEW_THUMB = ".cache/thumbnails/" + "7" * 64 + "_128_v2_flat.jpg"
AUDIO = ".cache/example-music/soloist-cache/objects/example-bin"
CONNECT = ".cache/example-connect/soloist-cache/objects/example-bin"
NEW_AUDIO = ".cache/example-music/soloist-cache/objects/new-bin"
NEW_CONNECT = ".cache/example-connect/soloist-cache/objects/new-bin"
THUMB_BYTES = b"\x89PNG\r\n\x1a\nsynthetic"
JPEG_BYTES = b"\xff\xd8\xffsynthetic"
AUDIO_BYTES = b"synthetic temporary audio"
RECOVERY = (
    "settings.json", "library.db", ".cache/cache.db", ".cache/cache.db-wal", "queues.json",
    ".cache/example-music/credentials.json", ".cache/example-connect/config.yml",
    ".cache/example-connect/paired-device.json",
    "spotify/example-music/soloist-data/dbrts",
    "spotify_connect/example-connect/soloist-data/dbrts",
    ".cache/example-connect/soloist-cache/dbrts",
)
UNKNOWN = (
    ".cache/thumbnails/unknown.png", ".cache/thumbnails/" + "2" * 64 + "_64_v3.png",
    ".cache/thumbnails/sub/" + "3" * 64 + "_64_v2.png",
    ".cache/thumbnails/" + "4" * 64 + "_64_v2.png",
    ".cache/thumbnails/" + "8" * 64 + "_src",
    ".cache/example-connect/soloist-cache/objects/unknown",
    ".cache/example-music/unknown", ".cache/unknown",
)


def digest(value):
    return hashlib.sha256(value).hexdigest()


def put(root, name, data=b"synthetic durable content"):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


class CacheTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.scratch = (self.base / "scratch")
        self.scratch.mkdir(mode=0o700)
        self.stage = self.scratch / "music-assistant"
        self.live = self.base / "live"
        self.live.mkdir()
        self.live_file = put(self.live, THUMB, THUMB_BYTES)
        for name in (*RECOVERY, *UNKNOWN):
            put(self.stage, name)
        put(self.stage, THUMB, THUMB_BYTES)
        put(self.stage, AUDIO, AUDIO_BYTES)
        put(self.stage, CONNECT, AUDIO_BYTES)
        self.policy = {"image": IMAGE, "required_files": list(RECOVERY)}

    def selected(self):
        return {path.relative_to(self.stage).as_posix() for path in
                cache.exclusions(self.stage, self.scratch, self.live, self.policy, IMAGE)}

    def test_regular_cache_files_only(self):
        directory = self.stage / ".cache/thumbnails" / ("5" * 64 + "_64_v2.png")
        directory.mkdir()
        (directory / "unknown").write_bytes(THUMB_BYTES)
        symlink = self.stage / ".cache/thumbnails" / ("6" * 64 + "_64_v2.png")
        symlink.symlink_to(self.live_file)
        self.assertEqual(self.selected(), {THUMB})
        self.assertEqual(self.live_file.read_bytes(), THUMB_BYTES)
        self.assertTrue(all((self.stage / name).is_file() for name in (*RECOVERY, *UNKNOWN, AUDIO, CONNECT)))
        self.policy["required_files"].append(THUMB)
        self.assertEqual(self.selected(), set())

    def test_unknown_bytes_and_links_are_kept(self):
        thumb_shaped = self.stage / ".cache/thumbnails" / ("9" * 64 + "_64_v2.png")
        os.link(self.stage / THUMB, thumb_shaped)
        self.assertEqual(self.selected(), set())
        thumb_shaped.unlink()
        self.assertEqual(self.selected(), {THUMB})
        moved = self.stage / "moved"
        (self.stage / ".cache/thumbnails").rename(moved)
        (self.stage / ".cache/thumbnails").symlink_to(moved)
        self.assertEqual(self.selected(), set())

    def test_policy_refuses_unsafe_paths(self):
        for name in ("/example", ".cache/../cache.db", ".cache/*/soloist-cache/example"):
            with self.subTest(name=name):
                self.policy["required_files"] = [name]
                with self.assertRaises(cache.Refuse):
                    self.selected()

    def test_old_audio_policy_is_refused(self):
        for audio in ({}, {AUDIO: digest(AUDIO_BYTES)}):
            with self.subTest(audio=audio):
                self.policy["soloist_audio"] = audio
                with self.assertRaisesRegex(cache.Refuse, "thumbnail policy"):
                    self.selected()

    def test_live_root_missing_recovery_and_image_drift_refuse(self):
        with self.assertRaises(cache.Refuse):
            cache.exclusions(self.live, self.scratch, self.live, self.policy, IMAGE)
        with self.assertRaises(cache.Refuse):
            cache.exclusions(self.stage, self.scratch, self.live, self.policy, "sha256:" + "b" * 64)
        (self.stage / RECOVERY[0]).unlink()
        with self.assertRaises(cache.Refuse):
            self.selected()

    def test_helper_failure_emits_no_partial_patterns(self):
        policy = put(self.base, "policy.json", json.dumps(self.policy).encode())
        policy.chmod(0o600)
        command = [sys.executable, cache.__file__, "--stage", self.stage, "--scratch", self.scratch,
                   "--live", self.live, "--policy", policy, "--image", IMAGE]
        good = subprocess.run(command, capture_output=True, check=True, text=True)
        self.assertEqual(good.stdout.splitlines(), [str(self.stage / THUMB)])
        (self.stage / RECOVERY[0]).unlink()
        failed = subprocess.run(command, capture_output=True, check=False, text=True)
        self.assertEqual(failed.returncode, 1)
        self.assertEqual(failed.stdout, "")
        self.assertNotIn(str(self.stage), failed.stderr)

    @unittest.skipUnless(shutil.which("restic"), "real Restic is unavailable")
    def test_encrypted_backup_restore_and_category_isolation(self):
        self.check_encrypted_backup_restore(relative_source=False)

    @unittest.skipUnless(shutil.which("restic"), "real Restic is unavailable")
    def test_encrypted_backup_restore_with_relative_category_source(self):
        self.check_encrypted_backup_restore(relative_source=True)

    @unittest.skipUnless(shutil.which("restic"), "real Restic is unavailable")
    def test_encrypted_backup_restore_with_relative_parent_source(self):
        self.check_encrypted_backup_restore(relative_source=True, nested_data=True)

    def check_encrypted_backup_restore(self, *, relative_source, nested_data=False):
        music_source = self.stage
        if nested_data:
            staged_fixture = self.stage.rename(self.base / "staged-fixture")
            music_source.mkdir()
            self.stage = staged_fixture.rename(music_source / "data")
            put(music_source, THUMB, THUMB_BYTES)
        other = put(self.scratch, "system/" + THUMB, THUMB_BYTES)
        self.assertEqual(self.selected(), {THUMB})
        put(self.stage, NEW_THUMB, JPEG_BYTES)
        put(self.stage, NEW_AUDIO, AUDIO_BYTES)
        put(self.stage, NEW_CONNECT, AUDIO_BYTES)
        self.assertEqual(self.selected(), {THUMB, NEW_THUMB})
        policy = put(self.base, "policy.json", json.dumps(self.policy).encode())
        policy.chmod(0o600)
        selection = subprocess.run(
            [sys.executable, cache.__file__, "--stage", self.stage, "--scratch", self.scratch,
             "--live", self.live, "--policy", policy, "--image", IMAGE],
            check=True, capture_output=True, timeout=30,
        ).stdout
        self.assertEqual(set(selection.decode().splitlines()),
                         {str(self.stage / name) for name in (THUMB, NEW_THUMB)})
        patterns = put(self.base, "excludes", selection)
        password = put(self.base, "synthetic-password", b"synthetic test password\n")
        environment = {key: value for key, value in os.environ.items() if not key.startswith("RESTIC_")}
        common = ["restic", "-r", str(self.base / "repository"), "--password-file", str(password), "--no-cache"]

        def restic(*args, cwd=None):
            return subprocess.run([*common, *map(str, args)], check=True, capture_output=True,
                                  cwd=cwd, env=environment, text=True, timeout=60).stdout

        restic("init")
        for source, tag, flags in ((music_source, "music-assistant", ("--exclude-file", patterns)),
                                   (other.parents[2], "raspberry-pi-system", ())):
            use_relative = relative_source and source == music_source
            operand = source.name if use_relative else source
            output = restic("backup", "--json", "--tag", tag, *flags, operand,
                            cwd=self.scratch if use_relative else None)
            snapshot = [json.loads(line) for line in output.splitlines()][-1]["snapshot_id"]
            target = self.base / ("restore-" + tag)
            target.mkdir(mode=0o700)
            if use_relative:
                restic("restore", snapshot, "--target", target, "--verify")
                target = target / music_source.name
            else:
                restic("restore", f"{snapshot}:{source}", "--target", target, "--verify")
            if source == music_source:
                if nested_data:
                    self.assertEqual((target / THUMB).read_bytes(), THUMB_BYTES)
                target = target / self.stage.relative_to(music_source)
                for name in (*RECOVERY, *UNKNOWN, AUDIO, CONNECT, NEW_AUDIO, NEW_CONNECT):
                    self.assertEqual((target / name).read_bytes(), (self.stage / name).read_bytes())
                self.assertTrue(all(not (target / name).exists() for name in (THUMB, NEW_THUMB)))
            else:
                self.assertEqual((target / THUMB).read_bytes(), THUMB_BYTES)


class MockHost:
    socket = "/run/example.sock"

    def run(self, executable, *args, timeout):
        if executable == "systemctl":
            return b"synthetic unit bytes\n"
        return subprocess.run([executable, *args], check=True, capture_output=True, timeout=timeout).stdout

    def unit_property(self, unit, prop):
        return self.properties[prop]


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name)
        self.root, self.case = base / "wd00", base / "case"
        self.root.mkdir(mode=0o700)
        self.case.mkdir(mode=0o700)
        program = self.root / "program"
        program.mkdir(mode=0o700)
        self.private(program, "wd00.py", b"# synthetic installed program\n")
        revision = "1" * 40
        integrate.atomic_json(program / "revision.json", {
            "revision": revision, "files": {"wd00.py": integrate.hash_file(program / "wd00.py")}})
        compose = self.private(base, "compose.yaml", b"# synthetic compose\n")
        self.script = self.private(base, "backup.sh", b"#!/bin/bash\ntrue\n")
        self.before = self.private(self.case, "before.sh", self.script.read_bytes())
        self.after = self.private(self.case, "after.sh", b"#!/bin/bash\ntrue # synthetic change\n")
        self.helper = self.private(self.case, "helper.py", b"# synthetic helper\n")
        policy = self.private(self.case, "policy.json", b"{}\n")
        self.site_path = self.root / "site.json"
        self.journal_path = self.root / "transaction.json"
        site = {"backup_inputs": {str(self.script): integrate.hash_file(self.before)},
                "recovery_inputs": [str(self.script)], "backup_unit": "example-backup.service",
                "backup_timer": "example-backup.timer", "backup_argv": [str(self.script)],
                "compose": str(compose), "compose_owner": [os.getuid(), os.getgid()],
                "project": "example", "service": "example"}
        journal = {"phase": "accepted", "plan": {"run": "example", "deployment": site},
                   "backup": {"system": "old"}, "acceptance": {"snapshot": "preserve"}}
        integrate.atomic_json(self.site_path, site)
        integrate.atomic_json(self.journal_path, journal)
        self.initial_site = self.site_path.read_bytes()
        self.initial_journal = self.journal_path.read_bytes()
        integrate.atomic_json(self.root / "enrollment.json", {"config": str(base)})
        integrate.atomic_json(self.root / "system-proof.json", {
            "revision": revision, "site": digest(self.initial_site), "transaction": ["example", "accepted"]})
        self.review = {"script": str(self.script), "helper": str(self.helper), "policy": str(policy),
                       "before_sha256": integrate.hash_file(self.before),
                       "after_sha256": integrate.hash_file(self.after),
                       "helper_sha256": integrate.hash_file(self.helper), "policy_sha256": integrate.hash_file(policy),
                       "site_sha256": digest(self.initial_site),
                       "journal_sha256": integrate.journal_fingerprint(journal),
                       "wd00_revision": revision, "unit_sha256": digest(b"synthetic unit bytes\n"),
                       "timer_sha256": digest(b"synthetic unit bytes\n")}
        self.host = MockHost()
        self.host.properties = {
            "ExecStart": (f"{{ argv[]={program / 'wd00.py'} --root {self.root} "
                          f"--socket {self.host.socket} guard backup ; ignore_errors=no }}"),
            "NeedDaemonReload": "no", "KillMode": "control-group", "Type": "oneshot",
            "User": "root", "TimeoutStartUSec": "30min", "Unit": "example-backup.service",
            "ActiveState": "active", "TimersCalendar": "03:00:00",
        }
        # Production requires root-owned inputs. This fixture uses the test UID.
        for module in (integrate, deployment):
            mocked = patch.object(module, "trust_file", side_effect=lambda path, uid, gid: path.stat())
            mocked.start()
            self.addCleanup(mocked.stop)
        self.review["script_metadata_sha256"] = integrate.script_metadata(self.script)[3]

    def private(self, root, name, data):
        path = put(root, name, data)
        path.chmod(0o600)
        return path

    def run_step(self, name):
        integrate.transition(self.root, self.case, self.host, self.review, name)

    def assert_old(self):
        self.assertEqual(self.script.read_bytes(), self.before.read_bytes())
        self.assertEqual(self.site_path.read_bytes(), self.initial_site)
        self.assertEqual(self.journal_path.read_bytes(), self.initial_journal)

    def test_apply_and_rollback_preserve_receipts(self):
        self.run_step("check")
        self.assert_old()
        self.run_step("apply")
        self.assertEqual(self.script.read_bytes(), self.after.read_bytes())
        site = integrate.json_file(self.site_path)
        journal = integrate.json_file(self.journal_path)
        self.assertEqual(journal["plan"]["deployment"], site)
        self.assertEqual(site["backup_inputs"][str(self.helper)], self.review["helper_sha256"])
        self.assertIn(self.review["policy"], site["recovery_inputs"])
        self.assertEqual(journal["acceptance"], {"snapshot": "preserve"})
        journal["backup"] = {"system": "new"}
        integrate.atomic_json(self.journal_path, journal)
        self.run_step("rollback")
        self.assertEqual(integrate.json_file(self.journal_path)["backup"], {"system": "new"})
        self.assertEqual(self.site_path.read_bytes(), self.initial_site)
        self.assertEqual(self.script.read_bytes(), self.before.read_bytes())

    def test_unexpected_baseline_and_active_transaction_refuse(self):
        self.script.write_bytes(b"unreviewed script")
        with self.assertRaisesRegex(integrate.Refuse, "expected baseline"):
            self.run_step("apply")
        self.assertEqual(self.site_path.read_bytes(), self.initial_site)
        self.script.write_bytes(self.before.read_bytes())
        journal = integrate.json_file(self.journal_path)
        journal["phase"] = "candidate"
        integrate.atomic_json(self.journal_path, journal)
        with self.assertRaisesRegex(integrate.Refuse, "Resolve the WD-00 transaction"):
            self.run_step("apply")
        self.assertEqual(self.script.read_bytes(), self.before.read_bytes())

    def test_midpublication_failure_reverses_script_and_records(self):
        atomic_json = integrate.atomic_json

        def fail_once(path, data):
            if path == self.journal_path:
                inputs = data["plan"]["deployment"]["backup_inputs"]
                if inputs[str(self.script)] == self.review["after_sha256"]:
                    raise OSError("synthetic disk failure")
            atomic_json(path, data)

        with patch.object(integrate, "atomic_json", side_effect=fail_once):
            with self.assertRaisesRegex(integrate.Refuse, "original backup inputs were restored"):
                self.run_step("apply")
        self.assert_old()

    def test_interrupted_publication_requires_explicit_rollback(self):
        self.run_step("apply")
        self.journal_path.write_bytes(self.initial_journal)
        with self.assertRaisesRegex(integrate.Refuse, "journal and enrollment disagree"):
            self.run_step("apply")
        self.run_step("rollback")
        self.assert_old()

    def test_enrolled_site_without_journal(self):
        self.journal_path.unlink()
        self.review["journal_sha256"] = None
        integrate.atomic_json(self.root / "system-proof.json", {
            "revision": self.review["wd00_revision"], "site": self.review["site_sha256"],
            "transaction": [None, None]})
        self.run_step("apply")
        self.run_step("rollback")
        self.assertFalse(self.journal_path.exists())
        self.assertEqual(self.site_path.read_bytes(), self.initial_site)

    def test_rollback_refuses_unreviewed_edit(self):
        self.run_step("apply")
        self.script.write_bytes(b"outside the reviewed transition")
        with self.assertRaisesRegex(integrate.Refuse, "expected baseline"):
            self.run_step("rollback")
        self.assertEqual(self.script.read_bytes(), b"outside the reviewed transition")


if __name__ == "__main__":
    unittest.main()
