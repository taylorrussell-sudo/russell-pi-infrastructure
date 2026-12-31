"""Deterministic offline budget. Inputs are MiB, MiB/day, seconds and MiB/s."""
from dataclasses import dataclass
from datetime import date
from math import ceil, isfinite

APRIL = (date(2027, 4, 30) - date(2026, 12, 30)).days
HORIZONS = (30, 60, 90, APRIL, 365)
M = 1048576
# Public, empty-repository synthetic histories. Values are cumulative encrypted bytes.
SERIES = {
    "v1": {30: 46238189, 90: 230215186, 120: 362997472, 180: 672349479},
    "v1-high": {30: 131312441, 90: 869527775, 120: 1390719192, 180: 2632070735},
    "monthly": {30: 42145096, 60: 81785287, 90: 125687817, 120: 167299193, 121: 167787944},
    "stress": {30: 323619652, 60: 621591137, 90: 951216006, 120: 1258282300, 121: 1259500882},
}


def nonnegative(*args):
    if any(type(a) not in (int, float) or not isfinite(a) or a < 0 for a in args):
        raise ValueError("invalid input")


def archive(mode, day):
    """Return physical estimate and a separate planning charge, never sum these two."""
    nonnegative(day)
    if mode == "included":
        return 0, 0
    lab = SERIES[mode]
    t = previous = 0
    for d, value in lab.items():
        if day <= d:
            amount = previous + (value-previous)*(day-t)/(d-t)
            break
        t, previous = d, value
    else:
        slope = ((lab[180]-lab[120])/60 if mode.startswith("v1") else lab[120]/120)
        amount = previous + (day-t)*slope
    physical = amount/M
    if mode.startswith("v1"):
        return physical, physical
    stage = 5 if mode == "monthly" else 25
    return physical, ceil(1.25*(physical + 4 + 5*(stage+4)))


@dataclass(frozen=True)
class Case:
    label: str
    daily: float
    archive_mode: str = "included"
    extra_every: int = 0
    extra_mib: float = 0
    other_daily: float = 0
    retry_monthly: float = 0
    exceptional: float = 0
    validated_credit: float = 0
    transient: float = 0

    def __post_init__(self):
        nonnegative(self.daily, self.extra_every, self.extra_mib, self.other_daily,
                    self.retry_monthly, self.exceptional, self.validated_credit, self.transient)
        if (type(self.extra_every) is not int or self.archive_mode not in (*SERIES, "included")
                or self.validated_credit > self.daily*14 or bool(self.extra_every) != bool(self.extra_mib)):
            raise ValueError("inconsistent assumptions")

    def point(self, day, free=2048):
        nonnegative(day, free)
        if type(day) is not int:
            raise ValueError("whole days only")
        actual, allowance = archive(self.archive_mode, day)
        extra = day//self.extra_every*self.extra_mib if self.extra_every else 0
        uploads = self.daily*day + extra + self.exceptional + day//30*self.retry_monthly
        # Sensitivity only. First verified settlement at day 28. Check peak BEFORE credit.
        paid = max(0, day//14-1)*self.validated_credit
        new = self.validated_credit if day >= 28 and day % 14 == 0 else 0
        other = day*self.other_daily
        settled = free - uploads - allowance + paid - other
        return (uploads+actual-paid, other, settled, settled-new-self.transient)

    def trajectory(self, free=2048, floor=1024, warning=1536):
        nonnegative(free, floor, warning)
        if not 0 < floor < warning:
            raise ValueError("invalid floor")
        points = [self.point(day, free) for day in range(366)]
        crossings = [next((d for d, pt in enumerate(points) if pt[3] <= threshold), ">365")
                     for threshold in (warning, floor, 0)]
        return points, crossings


def cases(daily=32, second=28):
    return [
        Case("A development", daily, extra_every=1, extra_mib=second),
        Case("B daily", daily),
        Case("C plus weekly", daily, extra_every=7, extra_mib=second),
        Case("D identical copy", daily-222/(7*M)),
        Case("D2 dual sensitivity", daily-1702831/(7*M)),
        Case("E review only", daily, transient=128),
        Case("E sensitivity", daily, validated_credit=daily*10, transient=128),
        Case("F low base + v1", 4, "v1"),
        Case("F low base + high v1", 4, "v1-high"),
        Case("G low base + monthly", 4, "monthly", exceptional=16),
        Case("H low base + stress", 4, "stress", exceptional=16),
        Case("I v1 + drift/retry", 4, "v1", other_daily=2, retry_monthly=48),
        Case("I monthly + drift/retry", 4, "monthly", other_daily=2, retry_monthly=48, exceptional=16),
        Case("J flat low all-in", 2),
    ]


def rate_limit(free, days, mode="included", floor=1024, fixed=0, other=0):
    nonnegative(free, days, floor, fixed, other)
    if days <= 0:
        raise ValueError("interval")
    return (free-floor-archive(mode, days)[1]-fixed)/days-other


def resources(stage, copies, restore, scratch, available, peak, margin, fixed, up, down,
              upload_rate, download_rate, outer, verify):
    nonnegative(stage, copies, restore, scratch, available, peak, margin, fixed,
                up, down, upload_rate, download_rate, outer, verify)
    if not upload_rate or not download_rate:
        raise ValueError("no transfer evidence")
    call = fixed + up/upload_rate + down/download_rate
    return dict(temporary_mib=stage+copies+restore+scratch,
                incremental_ram_margin=available-peak-margin, callout_seconds=call,
                service_seconds=call+outer, independent_restore_seconds=down/download_rate+verify,
                timing_ok=call+60 <= 295 and outer <= 150 and call+outer <= 900)


def report():
    print("# Fictional headroom · MiB and first day at threshold\n")
    print("|Case|30|60|90|Apr 30|365|Warning|Floor|Zero|")
    print("|---|"+"---:|"*8)
    for c in cases():
        points, crossing = c.trajectory()
        print("|"+c.label+"|"+"".join(f"{points[d][2]:.1f}|" for d in HORIZONS)
              +"|".join(map(str, crossing))+"|")
    print("\n## Day 121 components\n")
    print("|Case|Repository growth estimate|Other|Additional archive provision|Extra peak exposure|Lowest free through day 121|")
    print("|---|"+"---:|"*5)
    for c in cases():
        pts, _ = c.trajectory()
        a, b, _, _ = pts[APRIL]
        real, charge = archive(c.archive_mode, APRIL)
        print(f"|{c.label}|{a:.1f}|{b:.1f}|{charge-real:.1f}|{c.transient:.1f}|{min(x[3] for x in pts[:APRIL+1]):.1f}|")
    print("\n## Remaining daily allowance after floor · MiB/day before gate work and unrelated usage\n")
    print("|Days|Included|Separate v1|High v1|Monthly|Stress|")
    print("|"+"---:|"*6)
    for h in HORIZONS:
        print(f"|{h}|"+"".join(f"{rate_limit(2048,h,k):.2f}|" for k in ("included", *SERIES)))
    print("\n## Illustrative resource checks\n")
    print("|Available|Rate each way|Local MiB|RAM margin|Callout s|Whole job s|Separate restore s|Timing screen|")
    print("|"+"---:|"*8)
    for memory, rate in ((512, 1), (1280, 1), (1280, .5)):
        result = resources(4096, 2048, 4096, 1024, memory, 700, 256, 60, 36.25, 118.75,
                           rate, rate, 140, 60)
        print(f"|{memory}|{rate}|"+"|".join(map(str, result.values()))+"|")


if __name__ == "__main__":
    report()
