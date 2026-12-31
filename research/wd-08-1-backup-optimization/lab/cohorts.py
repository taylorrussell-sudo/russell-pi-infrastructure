"""Generated histories only. Return counts, not an action list."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from zoneinfo import ZoneInfo
import json
import re

CATS = ("HA", "Music", "Calendar", "System")
ZONE = ZoneInfo("America/New_York")  # deliberately synthetic
REPO = sha256(b"fictional-ledger").hexdigest()


def require(condition):
    if not condition:
        raise ValueError("unreconciled")


def ident(name):
    return sha256(("wd081-simulation/" + name).encode()).hexdigest()


@dataclass(frozen=True)
class Row:
    full: str
    job: int
    end: datetime
    category: str
    host: str
    source: str
    tags: tuple
    status: str = "complete"
    schema: int = 1
    repo: str = REPO


def history(jobs=420):
    for j in range(jobs):
        stamp = datetime(2026, 3, 1, 9, tzinfo=timezone.utc) + timedelta(hours=j*12)
        for c in CATS:
            yield Row(ident(str(j)+c), j, stamp, c, "first" if j < jobs//2 else "second",
                      ident("stage"+str(j)+c), (c,))


def ledger(rows, protected, edges, expected, limits=(14, 8, 6)):
    """Each verified lineage has separate buckets. Missing evidence blocks the entire case."""
    require(expected == Counter(r.category for r in rows) and protected and len(limits) == 3)
    require(all(type(n) is int and n > 0 for n in limits))
    by_id = {r.full: r for r in rows}
    require(len(by_id) == len(rows))
    groups = defaultdict(list)
    for r in rows:
        require(r.repo == REPO and re.fullmatch("[0-9a-f]{64}", r.full)
                and r.job is not None and r.source and r.tags and r.host and r.end
                and r.end.utcoffset() is not None)
        groups[r.job].append(r)
    require(len(protected) == len(set(protected)))
    for sid, cat, role in protected:
        require(role and sid in by_id and by_id[sid].category == cat)
    graph = defaultdict(set)
    for a, b in edges:
        require(a in by_id and b in by_id)
        left, right = by_id[a].job, by_id[b].job
        graph[left].add(right)
        graph[right].add(left)

    held = {by_id[sid].job for sid, _, _ in protected}
    dated = defaultdict(list)
    for j, group in groups.items():
        first = group[0]
        require(Counter(r.category for r in group) == Counter(CATS))
        require(all(r.status == "complete" and r.tags == (r.category,) and r.schema == 1
                    and r.host == first.host and r.end == first.end for r in group))
        dated[first.end.astimezone(timezone.utc)].append(j)
    used = defaultdict(lambda: [set(), set(), set()])
    for instant, jobs in sorted(dated.items(), reverse=True):
        require(len(jobs) == 1)
        j = jobs[0]
        local = instant.astimezone(ZONE)
        for key, bucket, limit in zip((local.date(), tuple(local.isocalendar()[:2]),
                                       (local.year, local.month)), used[groups[j][0].host], limits):
            if key not in bucket and len(bucket) < limit:
                bucket.add(key)
                held.add(j)
    before = len(held)
    stack = list(held)
    while stack:
        for peer in graph[stack.pop()] - held:
            held.add(peer)
            stack.append(peer)
    require(all(by_id[sid].job in held for sid, _, _ in protected))
    require(all(graph[j] <= held for j in held))
    require(all(len(groups[j]) == 4 for j in held))
    return dict(complete=len(groups), held_complete=len(held), via_links=len(held)-before,
                retained=[len(held), len(held), len(groups), len(groups)],
                outside_union_pairs=len(groups)-len(held))


def example():
    rows = list(history())
    pins = [(rows[0].full, "HA", "auth"), (rows[1].full, "Music", "rollback"),
            (rows[40].full, "HA", "integration"), (rows[411].full, "System", "archive"),
            (rows[802].full, "Calendar", "deployment")]
    edges = [(rows[i].full, rows[j].full) for i, j in ((0, 8), (8, 16), (16, 0), (40, 87))]
    return rows, pins, edges, Counter(r.category for r in rows)


def micro():
    # One day, same approved host, protect first + last and one cross-job predecessor.
    from dataclasses import replace
    rows = [replace(r, host="fixture", end=datetime(2026, 1, 4, 10+r.job, tzinfo=timezone.utc))
            for r in history(5)]
    outcome = ledger(rows, [(rows[0].full, "HA", "security")],
                     [(rows[0].full, rows[11].full)], Counter(r.category for r in rows))
    require(outcome["retained"] == [3, 3, 5, 5] and outcome["via_links"] == 1)
    return outcome


if __name__ == "__main__":
    runs = {str(p): ledger(*example(), limits=p) for p in ((7, 4, 3), (14, 8, 6), (30, 12, 12))}
    print(json.dumps(dict(season=runs, micro=micro()), indent=2))
