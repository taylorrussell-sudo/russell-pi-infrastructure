"""Build a local test asset from the exact accepted Calendar page."""

import hashlib
from pathlib import Path


def build(source, target):
    data = Path(source).read_bytes()
    if (
        hashlib.sha256(data).hexdigest()
        != "514460332dbb2201aecfe087e4ca9d47ffb796f4bfbc63bb5bedae6b357188fd"
    ):
        raise ValueError("Calendar source differs from accepted release")
    text = data.decode()
    hooks = (
        (
            "    const response = await fetch('/api/weather'",
            "    const next = await response.json();",
            "    const next = await window.frameElement.calendarRead('weather');",
        ),
        (
            "    const url = `/api/events?",
            "    const live = await response.json();",
            "    const live = await window.frameElement.calendarRead('events', {start: start.toISOString(), end: end.toISOString()});",
        ),
    )
    for start, end, code in hooks:
        if text.count(start) != 1 or text.count(end) != 1:
            raise ValueError("Calendar transport hook moved")
        a = text.index(start)
        b = text.index(end, a) + len(end)
        text = text[:a] + code + text[b:]
    Path(target).write_text(text)
