"""Reason-only exercise over generated records. No paths, inventory input or Restic interface."""
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from random import Random
import re
import unittest
from zoneinfo import ZoneInfo

CATS = ("music", "ha", "calendar", "system")
ZONE = ZoneInfo("America/Los_Angeles")  # synthetic DST fixture only
FULL = re.compile("[a-f0-9]{64}")


def fake(label):
    return sha256(("simulation/" + label).encode()).hexdigest()


REPO = fake("repo")


@dataclass(frozen=True)
class Member:
    sid: str
    category: str
    job: str
    end: str
    host: str = "new"
    layout: str = "reviewed"
    status: str = "verified"
    extra_tag: bool = False


def job(label, end, **changes):
    return [Member(fake(label + c), c, label, end, **changes) for c in CATS]


def season():
    return [m for day in range(210) for hour in (10, 18)
            for m in job(f"{day}-{hour}", (datetime(2026, 1, 1, hour, tzinfo=timezone.utc)
                                            + timedelta(days=day)).isoformat())]


def fingerprint(repo, members, protected, policy):
    rows = sorted((asdict(m) for m in members), key=lambda x: x["sid"])
    payload = [repo, rows, sorted(protected), policy, ZONE.key]
    return fake(json.dumps(payload, sort_keys=True, separators=(",", ":")))


def periods(when):
    local = when.astimezone(ZONE)
    return local.date(), tuple(local.isocalendar()[:2]), (local.year, local.month)


def simulate(members, protected, expected, *, policy=(14, 8, 6), repo=REPO,
             anchor=None, all_four=False):
    def require(test, message):
        if not test:
            raise ValueError(message)

    require(repo == REPO, "repository mismatch")
    require(len(policy) == 3 and all(type(n) is int and n > 0 for n in policy), "policy")
    digest = fingerprint(repo, members, protected, (policy, all_four))
    require(anchor is None or anchor == digest, "drift")
    require(Counter(m.category for m in members) == expected, "counts")
    by_id = {m.sid: m for m in members}
    require(len(by_id) == len(members) and all(FULL.fullmatch(k) for k in by_id), "IDs")
    require(protected and len(protected) == len(set(protected)), "protection ledger")
    for sid, category in protected:
        require(sid in by_id and by_id[sid].category == category, "missing/wrong protection")
    reasons = defaultdict(set)
    jobs = defaultdict(list)
    for m in members:
        jobs[m.job].append(m)
    dated = defaultdict(list)
    for label, group in jobs.items():
        if (not label or Counter(x.category for x in group) != Counter(CATS)
                or len({(x.end, x.host) for x in group}) != 1
                or any(x.layout != "reviewed" or x.host != "new" or x.extra_tag
                       or x.status != "verified" for x in group)):
            reasons[label].add("quarantine")
            continue
        try:
            end = datetime.fromisoformat(group[0].end)
            if end.utcoffset() is None:
                raise ValueError
        except (ValueError, TypeError):
            reasons[label].add("undated")
            continue
        dated[end.astimezone(timezone.utc)].append(label)
    for sid, _ in protected:
        reasons[by_id[sid].job].add("protected cohort")
    used = [set(), set(), set()]
    for end in sorted(dated, reverse=True):
        labels = dated[end]
        if len(labels) > 1:
            for label in labels:
                reasons[label].add("ambiguous")
            continue  # no bucket credit
        for i, key in enumerate(periods(end)):
            if len(used[i]) < policy[i] and key not in used[i]:
                used[i].add(key)
                reasons[labels[0]].add(("daily", "weekly", "monthly")[i])
    preview = {}
    for sid, m in sorted(by_id.items()):
        why = set(reasons[m.job])
        if not all_four and m.category in ("calendar", "system"):
            why.add("category hold")
        preview[sid] = sorted(why) or ["outside union, review only"]
    assert all("protected cohort" in preview[k] for k, _ in protected)
    return digest, preview


def counts(rows):
    return Counter(m.category for m in rows)


class Synthetic(unittest.TestCase):
    def setUp(self):
        self.rows = season()
        self.pins = [(self.rows[0].sid, "music")]
        self.expected = counts(self.rows)

    def test_permutation_cohorts_and_overlap(self):
        args = (self.pins, self.expected)
        first = simulate(self.rows, *args)
        Random(9).shuffle(self.rows)
        self.assertEqual(first, simulate(self.rows, *args))
        other = simulate(self.rows, *args, all_four=True)[1]
        by_job = defaultdict(set)
        for m in self.rows:
            by_job[m.job].add(tuple(other[m.sid]))
            if m.category in CATS[2:]:
                self.assertIn("category hold", first[1][m.sid])
        self.assertTrue(all(len(v) == 1 for v in by_job.values()))
        for reason, amount in zip(("daily", "weekly", "monthly", "protected cohort"), (14, 8, 6, 1)):
            self.assertEqual(sum(reason in v for v in other.values()), 4 * amount)
        self.assertTrue(any(v == ["outside union, review only"] for v in other.values()))

    def test_pins(self):
        for bad in ([], self.pins * 2, [(self.rows[0].sid[:8], "music")],
                    [(fake("absent"), "music")], [(self.rows[0].sid, "system")]):
            with self.assertRaises(ValueError):
                simulate(self.rows, bad, self.expected)

    def test_ambiguous_or_incomplete(self):
        end = "2020-01-04T00:00:00Z"
        special = (job("tie1", end) + job("tie2", end) + job("partial", end)[:3]
                   + job("legacy", end, host="previous") + job("tag", end, extra_tag=True)
                   + job("v0", end, layout="old") + job("failed", end, status="failed")
                   + job("missing", "") + job("naive", "2026-01-02T02:30:00")
                   + [Member(fake("u"), "unknown", "", "")])
        special += job("dup", end) + [replace(job("dup", end)[0], sid=fake("duplicate"))]
        rows = self.rows + special
        result = simulate(rows, self.pins, counts(rows), all_four=True)[1]
        for m in special:
            self.assertTrue(set(result[m.sid]) & {"quarantine", "ambiguous", "undated"})

    def test_drift_and_duplicates(self):
        a = self.rows
        args = (self.pins, self.expected)
        digest, _ = simulate(a, *args)
        for rows in (a[:-1], a + a[:1], a[:-1] + [replace(a[-1], status="failed")],
                     a[:-1] + [replace(a[-1], sid=fake("race"))]):
            with self.assertRaisesRegex(ValueError, "drift"):
                simulate(rows, *args, anchor=digest)
        with self.assertRaisesRegex(ValueError, "drift"):
            simulate(a, *args, anchor=digest, policy=(7, 4, 3))
        with self.assertRaisesRegex(ValueError, "repository mismatch"):
            simulate(a, *args, repo=fake("other"))
        with self.assertRaisesRegex(ValueError, "IDs"):
            simulate(a+a[:1], self.pins, counts(a+a[:1]))
        with self.assertRaisesRegex(ValueError, "counts"):
            simulate(a[:-1], *args)

    def test_local_boundaries(self):
        keys = lambda s: periods(datetime.fromisoformat(s))
        self.assertEqual(keys("2026-11-01T01:30:00-07:00"), keys("2026-11-01T01:30:00-08:00"))
        self.assertEqual(keys("2026-03-08T09:59:59Z"), keys("2026-03-08T10:00:00Z"))
        before, after = keys("2027-01-01T07:59:59Z"), keys("2027-01-01T08:00:00Z")
        self.assertNotEqual(before[0], after[0])
        self.assertNotEqual(before[2], after[2])
        self.assertEqual(after[1], (2026, 53))

    def test_all_protected(self):
        pins = [(m.sid, m.category) for m in self.rows if m.category == "ha"]
        result = simulate(self.rows, pins, self.expected, all_four=True)[1]
        self.assertTrue(all("protected cohort" in v for v in result.values()))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("assertions required")
    rows = season()
    for p in ((14, 8, 6), (7, 4, 3), (30, 12, 12)):
        for expanded in (False, True):
            _, decisions = simulate(rows, [(rows[0].sid, "music")], counts(rows),
                                    policy=p, all_four=expanded)
            kept = Counter(m.category for m in rows if decisions[m.sid] != ["outside union, review only"])
            print(p, "four" if expanded else "pair", [kept[c] for c in CATS], flush=True)
    unittest.main(verbosity=2)
