"""Offline MiB sensitivity, never a policy engine. All built-in scenarios are fictional."""
from dataclasses import dataclass
from datetime import date
import hashlib
import json
from math import ceil
import sys

M = 1 << 20
DAYS = (30, 60, 90, (date(2027, 4, 30) - date(2026, 12, 30)).days, 365)
FLOOR = 1024
WARNING = 1536
# Cumulative repository lengths, peak stage, DB growth and full bundle in bytes
# derived from the public synthetic WW-09A.2 winter series, normal then stress.
POINTS = (30, 60, 90, 120, 121)
SAMPLES = {
    "N": [(42145096, 3488923, 3461120, 5610651), (81785287, 3603611, 6979584, 9132283),
          (125687817, 3610882, 10448896, 12601602), (167299193, 3610882, 13938688, 16092984),
          (167787944, 3610882, 14073856, 16229733)],
    "S": [(323619652, 23669916, 23642112, 25791644), (621591137, 24448156, 47304704, 49457412),
          (951216006, 24448156, 70934528, 73087241), (1258282300, 24448156, 94556160, 96710464),
          (1259500882, 24448156, 95363072, 97518961)]
}


def audit(source):
    """Optional verification using only pinned public JSONL via stdin."""
    if hashlib.sha256(source).hexdigest() != "ff36680c3fcf2fc68c490a9c8130cf463813cdf9a539959b84f2b61d47b531a0":
        raise ValueError("wrong public fixture")
    rows = [json.loads(line) for line in source.splitlines()]
    assert len(rows) == 252
    for mode in SAMPLES:
        group = [r for r in rows if r["stress"] == (mode == "S")]
        daily = [r for r in group if "day" in r]
        checks = [r for r in group if "days" in r]
        assert [x["day"] for x in daily] == list(range(1, 122))
        assert tuple(x["days"] for x in checks) == POINTS
        prev = [0] + [x["repository"] for x in daily]
        increments = [b - a for a, b in zip(prev, prev[1:])]
        assert min(increments) > 0
        for n, row, pin in zip(POINTS, checks, SAMPLES[mode], strict=True):
            assert row["writes"] == n * (20 if mode == "N" else 38)
            assert row["repo"] == sum(increments[:n])
            assert row["max_stage"] == max(r["stage"] for r in daily[:n])
            assert row["bundle"] == daily[n-1]["input"]
            assert row["growth"] == row["db_bytes"] - row["initial"]
            assert tuple(row[k] for k in ("repo", "max_stage", "growth", "bundle")) == pin
            assert len(row["roll_s"]) == sum(n > x for x in (31, 59, 90, 120))
        print(mode, "max day MiB", round(max(increments)/M, 3), "121 days checked")


def archive(mode, day):
    if mode == "-":
        return 0
    # Reserve all 5 extra stages up front at the horizon's worst peak.
    stage = ceil(max(x[1] for x in SAMPLES[mode])/M) + 1
    fixed = 4 + 5*(stage + 4)
    left = prior = 0
    for right, sample in zip(POINTS, SAMPLES[mode]):
        if day <= right:
            amount = prior + (sample[0]-prior)*(day-left)/(right-left)
            break
        left, prior = right, sample[0]
    else:
        amount = prior + (day-121)*SAMPLES[mode][3][0]/120
    return ceil(1.25*(amount/M + fixed))


@dataclass(frozen=True)
class Case:
    name: str
    gross: float
    mode: str = "-"
    other: float = 0
    recovered: float = 0
    once: float = 0
    retry: float = 0
    gates: float = 0

    def credit(self, d):
        # Steady hypotheses only. Never refund the most recent 14 days.
        settled = max(0, (d//14 - 1)*14)
        return self.once * (d >= 14) + settled*self.gross*self.recovered

    def balance(self, free, d, before=False):
        # A failed transfer every 30 days. Gate charge includes ordinary categories.
        return (free - (self.gross+self.other)*d - self.retry*(d//30)
                - archive(self.mode, d) - self.gates + self.credit(max(0, d-int(before))))


def scenarios(high=72, daily=36):
    improved = daily * .5
    return [
        Case("High", high), Case("One daily", daily), Case("One + one/week", daily*8/7),
        Case("Less elastic", high*.8), Case("One-off", high, once=960),
        Case("Cycle 75%", daily, recovered=.75), Case("Half input", improved),
        Case("Half + 75%", improved, recovered=.75),
        Case("Half + 95%", improved, recovered=.95),
        Case("Drift/retries", improved, other=2, recovered=.75, retry=60),
        Case("Monthly normal", improved, "N", 2, .75, retry=60, gates=4*improved),
        Case("Monthly stress", improved, "S", 2, .75, retry=60, gates=4*improved),
        Case("Near-flat", 2), Case("Zero + stress", 0, "S")
    ]


def report(free=2048, high=72, daily=36):
    print("|Case|30|60|90|Apr 30 (121)|365|Warning|Floor|Empty|")
    print("|---|" + "---:|"*8)
    for case in scenarios(high, daily):
        row = [case.name] + [f"{case.balance(free,d):.1f}" for d in DAYS]
        for threshold in (WARNING, FLOOR, 0):
            crossing = next((d for d in range(366) if case.balance(free,d,True) <= threshold), ">365")
            row.append(str(crossing))
        print("|" + "|".join(row) + "|")
    print("\n|Days|Normal budget|Stress budget|No v2 rate|Normal rate|Stress rate|")
    print("|---:|---:|---:|---:|---:|---:|")
    for d in DAYS:
        rates = [(free-FLOOR-archive(k,d))/d for k in ("-", "N", "S")]
        print(f"|{d}|{archive('N',d)}|{archive('S',d)}|" + "|".join(f"{n:.2f}" for n in rates) + "|")


def checks():
    assert DAYS[3] == 121
    assert archive("N", 121) == 262 and archive("S", 121) == 1688
    for mode, expected in (("N", [112,159,212,261,262]), ("S", [566,928,1321,1687,1688])):
        for row, expected_budget in zip(SAMPLES[mode], expected, strict=True):
            assert ceil(1.25*(row[0]/M + 4 + 5*(ceil(row[1]/M)+5))) == expected_budget
    c = Case("test", 10, recovered=.5)
    assert c.credit(27) == 0 and c.credit(28) == 70
    assert c.balance(1200, 28, True) == 920 and c.balance(1200,28) == 990
    assert Case("test", 10).balance(100, 10) == 0
    assert Case("test", 0, "S").balance(2048, 121) < FLOOR


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("assertions required")
    checks()
    if sys.argv[1:] == ["--audit-public"]:
        audit(sys.stdin.buffer.read(1000000))
    elif sys.argv[1:]:
        raise SystemExit("use no arguments or --audit-public")
    else:
        report()
