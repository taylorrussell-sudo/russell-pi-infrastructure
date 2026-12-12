"""Snapshot selector regressions with a large, slow synthetic repository."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "wd00"))

from artifacts import Refuse
from host import Host
from snapshots import CATEGORIES, HA, HA_FILES, SYSTEM, discover


class SlowRepository:
    def __init__(self):
        self.clock = 0.0
        self.calls = []
        self.rows = [self.row(i, CATEGORIES[i % 4], i * 60) for i in range(1, 284)]
        self.metadata_seconds = 51.6
        self.archive_seconds = 57
        self.missing = False

    @staticmethod
    def row(i, category, timestamp):
        return {"id": f"{i:064x}", "tags": [category],
                "time": datetime.fromtimestamp(timestamp, timezone.utc).isoformat(),
                "paths": ["/example/randomized-source"]}

    def operation(self, operation, timeout, duration):
        self.calls.append((operation, timeout))
        self.clock += min(timeout, duration)
        if duration >= timeout:
            raise Refuse(f"restic timed out at its {timeout:.1f}s limit.")

    def snapshots(self, category, *, latest, timeout):
        self.operation(("tag", category), timeout, self.metadata_seconds)
        rows = [row for row in reversed(self.rows) if category in row["tags"]]
        return rows[:2] if latest else rows

    def snapshot(self, identifier, *, timeout):
        self.operation(("exact", identifier), timeout, 3)
        return next(row for row in self.rows if row["id"] == identifier)

    def archive_paths(self, identifier, required, *, timeout):
        self.operation(("paths", identifier), timeout, self.archive_seconds)
        return required - {min(required)} if self.missing else required


class Selection(unittest.TestCase):
    def setUp(self):
        self.repo = SlowRepository()
        patcher = patch("snapshots.time.monotonic", side_effect=lambda: self.repo.clock)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_four_category_guard_selects_one_id_before_targeted_checks(self):
        for category in CATEGORIES:
            self.repo.calls.clear()
            row = next(row for row in reversed(self.repo.rows) if category in row["tags"])
            timestamp = datetime.fromisoformat(row["time"]).timestamp()
            identifier = discover(self.repo, {"started": timestamp, "ended": timestamp}, category=category)
            self.assertEqual(identifier, row["id"])
            self.assertEqual([call[0][0] for call in self.repo.calls], ["tag", "paths"])

    def test_guarded_duplicates_fail_without_inspecting_either(self):
        self.repo.rows += [self.repo.row(284, HA, 18000), self.repo.row(285, HA, 18000)]
        receipt = {"started": 18000, "ended": 18000}
        with self.assertRaisesRegex(Refuse, "Multiple home-assistant"):
            discover(self.repo, receipt)
        self.assertEqual(len(self.repo.calls), 1)
        exact = self.repo.rows[-1]["id"]
        self.assertEqual(discover(self.repo, receipt, snapshot=exact), exact)

    def test_unscoped_latest_tie_refuses_ambiguity(self):
        self.repo.rows += [self.repo.row(284, HA, 18000), self.repo.row(285, HA, 18000)]
        with self.assertRaisesRegex(Refuse, "Multiple home-assistant"):
            discover(self.repo)
        self.assertEqual(len(self.repo.calls), 1)

    def test_missing_archive_path_does_not_fall_back(self):
        self.repo.missing = True
        with self.assertRaisesRegex(Refuse, "missing required archive files"):
            discover(self.repo)
        self.assertEqual(len(self.repo.calls), 2)

    def test_explicit_full_id_checks_categories_and_skips_general_listing(self):
        exact = self.repo.rows[3]["id"]
        self.assertEqual(discover(self.repo, snapshot=exact), exact)
        self.assertEqual(self.repo.calls[0][0][0], "exact")
        with self.assertRaisesRegex(Refuse, "lacks the raspberry-pi-system tag"):
            discover(self.repo, snapshot=exact, category=SYSTEM)
        with self.assertRaisesRegex(Refuse, "full lowercase"):
            discover(self.repo, snapshot=exact[:8])

    def test_timeout_reports_step_and_remaining_total_budget(self):
        with self.assertRaisesRegex(Refuse, r"category snapshot metadata failed after 40\.0s"):
            discover(self.repo, timeout=40, budget=100)
        self.repo.calls.clear()
        seen = []
        with self.assertRaisesRegex(Refuse, r"exact archived paths failed after 48\.4s"):
            discover(self.repo, timeout=80, budget=100, progress=seen.append)
        self.assertAlmostEqual(self.repo.calls[-1][1], 48.4)
        self.assertTrue(any("completed in 51.6s" in line for line in seen))

    def test_restic_command_targeting_caching_and_exact_header(self):
        host = Host()
        identifier = self.repo.rows[3]["id"]
        records = [{"id": identifier}] + [{"path": path, "type": "file"} for path in HA_FILES]
        with patch.object(host, "run", return_value=b"[]") as run:
            host.snapshots(HA, latest=True, timeout=100)
            args = run.call_args.args
            self.assertIn("--tag", args)
            self.assertIn("--latest", args)
            self.assertNotIn("--no-cache", args)
        with patch.object(host, "run", return_value="\n".join(map(json.dumps, records)).encode()) as run:
            self.assertEqual(host.archive_paths(identifier, HA_FILES, timeout=60), HA_FILES)
            self.assertEqual(set(run.call_args.args[5:]), HA_FILES)
            self.assertNotIn("--no-cache", run.call_args.args)
            with self.assertRaisesRegex(Refuse, "different snapshot"):
                host.archive_paths("0" * 64, HA_FILES, timeout=60)

    def test_restic_timeout_omits_private_command_and_stderr(self):
        host = Host()
        with patch("subprocess.run", side_effect=subprocess.TimeoutExpired(
                ["restic", "secret"], 3, stderr=b"private backend")):
            with self.assertRaisesRegex(Refuse, r"^restic timed out at its 3\.0s limit\.$"):
                host.run("restic", "secret", timeout=3)
