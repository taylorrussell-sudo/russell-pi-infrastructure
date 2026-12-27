"""Adapt one audited, privately staged Calendar release in memory."""

import base64
import hashlib
import re
from pathlib import Path

RENDERER_SHA256 = "514460332dbb2201aecfe087e4ca9d47ffb796f4bfbc63bb5bedae6b357188fd"


def compile_view(source: Path) -> str:
    with source.open("rb") as f:
        data = f.read(512 * 1024 + 1)
    if hashlib.sha256(data).hexdigest() != RENDERER_SHA256:
        raise ValueError("Unrecognized Calendar renderer")
    page = data.decode()

    def replace(first, last, replacement):
        nonlocal page
        if page.count(first) != 1 or page.count(last) != 1:
            raise ValueError("Calendar renderer contract changed")
        a = page.index(first)
        b = page.index(last, a) + len(last)
        page = page[:a] + replacement + page[b:]

    replace(
        "const WALL_HA_ORIGIN =",
        ";\nconst WALL_THEME_VERSION",
        "const WALL_HA_ORIGIN = window.parent.location.origin;\nconst WALL_THEME_VERSION",
    )
    replace(
        "    const response = await fetch('/api/weather'",
        "    const next = await response.json();",
        "    const next = await window.frameElement.calendarRead('weather');",
    )
    # Normal navigation uses one read. For distant dates, fetch only the actual
    # view and today's agenda and record the two coverage intervals separately.
    replace(
        "    const url = `/api/events?",
        "    const live = await response.json();",
        """
    const ranges = end - start <= 60 * 86400000
      ? [[start, end]]
      : [[new Date(cal.view.activeStart), new Date(cal.view.activeEnd)], [addDays(today, -2), addDays(today, 8)]];
    const batches = await Promise.all(ranges.map(([from, to]) =>
      window.frameElement.calendarRead('events', {start: from.toISOString(), end: to.toISOString()})));
    const live = batches.flat();
""",
    )
    page = page.replace(
        "calendarSnapshot = { start, end, retrievedAt:",
        "calendarSnapshot = { start, end, ranges, retrievedAt:",
    )
    page = page.replace(
        "calendarSnapshot.start <= start && calendarSnapshot.end >= end",
        "calendarSnapshot.ranges.some(([a,b]) => a <= start && b >= end)",
    )
    page = page.replace(
        "calendarSnapshot.start < cal.view.activeEnd &&\n        calendarSnapshot.end > cal.view.activeStart",
        "calendarSnapshot.ranges.some(([a,b]) => a < cal.view.activeEnd && b > cal.view.activeStart)",
    )
    # Deduplicate a multi-day event present in both responses without collapsing
    # distinct recurrences. Keep all entries for a single returned range.
    page = page.replace(
        "const nextEvents = live.map(compactEvent);",
        """const seen = new Set();
    const nextEvents = (ranges.length === 1 ? live : live.filter(e => {
      const key = JSON.stringify([e.id, e.start, e.end, e.title]);
      if (seen.has(key)) return false;
      seen.add(key); return true;
    })).map(compactEvent);""",
    )
    page = page.replace(
        "return `${format(calendarSnapshot.start)} – ${format(addDays(calendarSnapshot.end, -1))}`;",
        "return calendarSnapshot.ranges.map(([a,b]) => `${format(a)} – ${format(addDays(b, -1))}`).join(' / ');",
    )
    page = page.replace(
        "initialView: MODE_TO_VIEW[selectedMode],",
        "initialView: MODE_TO_VIEW[selectedMode],\n  initialDate: window.frameElement.calendarInitialDate || undefined,",
    )
    page = page.replace(
        "  datesSet(info) {",
        "  datesSet(info) {\n    window.frameElement.calendarRememberDate(iso(info.view.calendar.getDate()), iso(new Date()));",
    )
    scripts = re.findall(r"<script\b[^>]*>(.*?)</script>", page, flags=re.S)
    if len(scripts) != 2:
        raise ValueError("Unexpected Calendar script inventory")
    hashes = " ".join(
        "'sha256-"
        + base64.b64encode(hashlib.sha256(s.encode()).digest()).decode()
        + "'"
        for s in scripts
    )
    policy = (
        "default-src 'none'; script-src "
        + hashes
        + "; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'; connect-src 'none'"
    )
    return page.replace(
        "<head>",
        '<head><meta http-equiv="Content-Security-Policy" content="' + policy + '">',
        1,
    )
