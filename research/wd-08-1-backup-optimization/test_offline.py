"""Offline synthetic tests. Run from the WD-08.1 directory with python3 -EB."""
from collections import Counter
from dataclasses import replace
import io
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import unittest
from contextlib import redirect_stdout

import diagnostic as diag
from lab.classes import classify, Record
from lab.cohorts import ledger, example, micro, ident, history
from lab.fixture import example as packet
from lab.model import archive, cases, Case, rate_limit, resources, report, APRIL, HORIZONS

ROOT = Path(__file__).resolve().parent
M = 1048576


class Diagnostic(unittest.TestCase):
    def test_changes(self):
        rows = diag.evaluate(*packet())["samples"]
        self.assertEqual([r["hour"] for r in rows], [0, 24, 72, 168])
        self.assertEqual(rows[-1]["since_start_mib_day"], dict(drive=5, other=3, consumed=8, trash=0))
        self.assertEqual(rows[-1]["delta_mib"]["consumed"], 32)
        self.assertEqual(rows[-1]["days_to_floor"], 115)
        self.assertEqual(diag.evaluate(*packet("prefix"))["samples"][1]["delta_mib"]["visible"], 28)
        self.assertEqual(diag.evaluate(*packet("local"))["samples"][2]["delta_mib"]["ha_main"], 2)

    def test_identity_scope_drift(self):
        for field, value in (("repo", "1"*64), ("repo", ident("other")), ("repo", "ab12"),
                             ("elapsed_min", 9), ("after", ident("changed")),
                             ("binding", ident("scope")), ("path", "../private"),
                             ("filename", "/not-approved"), ("type", "symlink")):
            ref, case = packet()
            case["samples"][1][field] = value
            with self.assertRaises(ValueError):
                diag.evaluate(ref, case)
        ref, case = packet()
        case["mode"] = "prefix"
        with self.assertRaises(ValueError):
            diag.evaluate(ref, case)

    def test_guards_and_concurrent_maintenance(self):
        ref, case = packet("local")
        guards = case["samples"][0]["guards"]
        for field in guards:
            for value in (False, 1, None):
                guards[field] = value
                with self.assertRaises(ValueError):
                    diag.evaluate(ref, case)
            guards[field] = True

    def test_unavailable_quota_and_malformed_fields(self):
        for value in (None, -1, True, "unknown", 1.2, 1 << 60, 5):
            ref, case = packet()
            case["samples"][0]["data"]["free"] = value
            with self.assertRaises(ValueError):
                diag.evaluate(ref, case)
        for mode in ("local", "prefix", "quota"):
            ref, case = packet(mode)
            case["samples"][0]["data"].popitem()
            with self.assertRaises(ValueError):
                diag.evaluate(ref, case)

    def test_no_growth_and_thresholds(self):
        ref, case = packet()
        end = case["samples"][-1]["data"]
        for free, status in ((900, "floor"), (1500, "urgent"), (2200, "sample")):
            end.update(free=free*M, used=12000*M-end["other"]-free*M)
            result = diag.evaluate(ref, case)["samples"][-1]
            self.assertEqual(result["status"], status)
            if free == 2200:
                self.assertIsNone(result["days_to_floor"])

    def test_incomplete_and_resource_pressure(self):
        ref, case = packet("local")
        data = case["samples"][0]["data"]
        data["jobs"]["members"][1] = 2
        with self.assertRaises(ValueError):
            diag.evaluate(ref, case)
        data["jobs"]["incomplete"] = 1
        self.assertEqual(diag.evaluate(ref, case)["samples"][0]["status"], "review")
        ref, case = packet("local")
        case["samples"][0]["data"]["memory"]["swap_in_mib"] = 1
        self.assertEqual(diag.evaluate(ref, case)["samples"][0]["status"], "review")

    def test_reject_parser(self):
        for raw in (b'{"same":1,"same":1}', b'{} bad', b'\xff', b'x'*(diag.LIMIT+1)):
            with self.assertRaises(ValueError):
                diag.parse(raw)

    def invoke(self, control, raw):
        readfd, writefd = os.pipe()
        try:
            with os.fdopen(writefd, "wb") as f:
                f.write(json.dumps(control).encode())
            return subprocess.run(["/bin/bash", "--noprofile", "--norc", "-c",
                                   f'exec 3<&{readfd} && exec "$@"', "test",
                                   sys.executable, "-I", "-S", "-B", ROOT/"diagnostic.py"],
                                  input=raw, capture_output=True, env={}, pass_fds=(readfd,), timeout=8)
        finally:
            os.close(readfd)

    def test_pipe_cli_no_leak(self):
        for mode in ("local", "quota", "prefix"):
            control, data = packet(mode)
            proc = self.invoke(control, json.dumps(data).encode())
            self.assertEqual(proc.returncode, 0)
            self.assertEqual(json.loads(proc.stdout), diag.evaluate(control, data))
            self.assertNotIn(control["binding"].encode(), proc.stdout)
            self.assertNotIn(control["repo"].encode(), proc.stdout)
            data["samples"][-1]["data"]["sensitive"] = "example.invalid/DO-NOT-ECHO"
            for raw in (json.dumps(data).encode(), b'{}\nDO-NOT-ECHO', b'['*1100,
                        b'X'*(diag.LIMIT+1)):
                failed = self.invoke(control, raw)
                self.assertEqual(failed.returncode, 2)
                self.assertEqual(failed.stdout, b'{"status":"refused"}\n')
                self.assertFalse(failed.stderr)

    def test_refuse_file_and_arguments(self):
        for argv in ([], ["../forbidden"]):
            with (ROOT/"evidence/budget.md").open("rb") as f:
                p = subprocess.run([sys.executable, "-I", "-S", "-B", ROOT/"diagnostic.py", *argv],
                                   stdin=f, capture_output=True, env={}, timeout=6)
            self.assertEqual(p.returncode, 2)
            self.assertEqual(p.stdout, b'{"status":"refused"}\n')
            self.assertFalse(p.stderr)


class Safety(unittest.TestCase):
    def test_classification(self):
        for name in ("cache_db", "queue", "history", "provider", "auth", "sidecar", "integration"):
            self.assertEqual(classify(Record(name)), "essential")
        for name in ("cache", "random.log", "audio", "generated", "snapshot.db"):
            self.assertEqual(classify(Record(name)), "unknown")
        r = Record("rendered_thumbnail", writer_verified=True, source_verified=True)
        self.assertEqual(classify(r), "conditional")
        self.assertIn("demonstrated", classify(replace(r, restored=True)))
        d = replace(r, role="duplicate", restored=True)
        self.assertEqual(classify(d), "conditional")
        self.assertIn("equivalence", classify(replace(d, matched_cutoff=True)))

    def test_virtual_symlink_traversal_and_race(self):
        for r in (Record("queue", approved_root=False), Record("queue", kind="symlink"),
                  Record("duplicate", kind="traversal"), Record("duplicate", single_link=False),
                  Record("cache_db", stable=False)):
            self.assertEqual(classify(r), "stop")

    def test_cohorts(self):
        rows, pins, edges, counts = example()
        result = ledger(rows, pins, edges, counts)
        random.Random(10).shuffle(rows)
        self.assertEqual(result, ledger(rows, pins[::-1], edges[::-1], counts))
        self.assertEqual(result["retained"], [50, 50, 420, 420])
        self.assertEqual(result["via_links"], 3)
        self.assertEqual(micro()["retained"], [3, 3, 5, 5])
        self.assertEqual(len({(x.host, x.tags, x.source) for x in rows}), len(rows))
        self.assertEqual(len({(x.host, x.tags) for x in rows}), 8)

    def test_missing_shared_or_duplicate_identifier(self):
        rows, pins, edges, counts = example()
        for bad in ([], pins*2, pins+[(ident("missing"), "Music", "release")],
                    [(pins[0][0], "System", "auth")]):
            with self.assertRaises(ValueError):
                ledger(rows, bad, edges, counts)
        with self.assertRaises(ValueError):
            ledger(rows, pins, edges+[(rows[0].full, ident("missing"))], counts)
        with self.assertRaises(ValueError):
            ledger(rows[:-1]+[rows[0]], pins, edges, Counter(x.category for x in rows[:-1]+[rows[0]]))

    def test_legacy_incomplete_metadata_and_time_tie(self):
        rows, pins, edges, counts = example()
        for defect in (dict(status="failed"), dict(schema=0), dict(repo=ident("wrong")),
                       dict(host=""), dict(source=None), dict(tags=("HA", "extra")),
                       dict(end=None), dict(end=rows[0].end.replace(tzinfo=None))):
            with self.assertRaises(ValueError):
                ledger([replace(rows[0], **defect)]+rows[1:], pins, edges, counts)
        with self.assertRaises(ValueError):
            ledger(rows[:-1], pins, edges, Counter(x.category for x in rows[:-1]))
        with self.assertRaises(ValueError):
            ledger([replace(r, end=rows[4].end) for r in rows[:4]]+rows[4:], pins, edges, counts)

    def test_saturation(self):
        rows, _, edges, counts = example()
        pins = [(r.full, "HA", "permanent") for r in rows if r.category == "HA"]
        self.assertEqual(ledger(rows, pins, edges, counts)["outside_union_pairs"], 0)


class Capacity(unittest.TestCase):
    def test_horizons_and_scenarios(self):
        self.assertEqual(HORIZONS, (30, 60, 90, 121, 365))
        self.assertEqual(archive("stress", APRIL)[1], 1688)
        self.assertEqual(archive("monthly", APRIL)[1], 262)
        self.assertAlmostEqual(archive("v1", 30)[0], 46238189/M)
        self.assertLess(rate_limit(2048, APRIL, "stress"), 0)
        for c in cases():
            pts, crossings = c.trajectory()
            self.assertEqual(len(pts), 366)
            self.assertTrue(all(p[3] <= p[2] for p in pts))
            for idx, threshold in enumerate((1536, 1024, 0)):
                days = [d for d, p in enumerate(pts) if p[3] <= threshold]
                self.assertEqual(crossings[idx], min(days) if days else ">365")

    def test_negative_inputs_and_insufficient_space(self):
        for invalid in (True, -3, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                Case("invalid", invalid)
        with self.assertRaises(ValueError):
            Case("unearned", 1, validated_credit=15)
        self.assertEqual(Case("low", 1).trajectory(500)[1][:2], [0, 0])
        c = Case("peak", 32, validated_credit=320, transient=128)
        self.assertEqual(c.point(28)[2:], (1472, 1024))
        self.assertEqual(c.trajectory()[1][1], 28)

    def test_resource_exhaustion(self):
        result = resources(20, 5, 20, 5, 512, 700, 256, 60, 36.25, 118.75, .5, .5, 140, 60)
        self.assertFalse(result["timing_ok"])
        self.assertLess(result["incremental_ram_margin"], 0)
        self.assertEqual(result["temporary_mib"], 50)
        with self.assertRaises(ValueError):
            resources(1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 1, 1, 1)

    def test_published_outputs(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            report()
        self.assertEqual(buf.getvalue(), (ROOT/"evidence/budget.md").read_text())
        data = json.loads((ROOT/"evidence/replay.json").read_text())
        arms = data["arms"]
        self.assertEqual(sum(map(len, arms.values())), 75)
        self.assertEqual(data["run"]["restores"], 33)
        for rows in arms.values():
            for item in rows:
                self.assertEqual(item["after"]-item["before"], item["total"])
                self.assertEqual(item["total"], sum(item[k] for k in ("packs","index","snapshots","other")))
        delta = lambda name: sum(x["total"] for x in arms[name])
        self.assertEqual(delta("identical_copy") - delta("online"), 222)
        self.assertEqual(delta("dual") - delta("online"), 1702831)
        self.assertEqual(delta("full") - delta("held_only"), 269752)


if __name__ == "__main__":
    unittest.main(verbosity=2)
