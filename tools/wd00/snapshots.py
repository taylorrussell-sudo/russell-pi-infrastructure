"""Bounded Restic selection by category, exact ID and archive contents."""
from datetime import datetime
from pathlib import PurePosixPath
import re
import time

from artifacts import HEX, Refuse, need


HA = "home-assistant"
SYSTEM = "raspberry-pi-system"
CATEGORIES = (HA, "music-assistant", "russell-calendar", SYSTEM)
HA_FILES = {"/home-assistant/config/configuration.yaml",
            "/home-assistant/config/home-assistant_v2.db", "/home-assistant/docker/compose.yaml"}
DEFAULT_TIMEOUT = 180
DEFAULT_BUDGET = 240


def snapshot_time(row):
    try:
        when = datetime.fromisoformat(row["time"])
    except (KeyError, TypeError, ValueError):
        raise Refuse("Restic returned an invalid snapshot timestamp.") from None
    need(when.tzinfo is not None, "Restic snapshot time has no offset.")
    return when.timestamp()


def recent(snapshot, receipt):
    return receipt["started"] - 1 <= snapshot_time(snapshot) <= receipt["ended"] + 1


def discover(host, receipt=None, *, category=HA, snapshot=None, required=HA_FILES,
             timeout=DEFAULT_TIMEOUT, budget=DEFAULT_BUDGET, progress=None):
    started = time.monotonic()
    deadline = started + budget

    def report(message):
        if progress is not None:
            progress(message)

    def step(label, fn, *args, **kwargs):
        began = time.monotonic()
        remaining = min(timeout, deadline - began)
        need(remaining > 0, f"{category} discovery budget exhausted after {began - started:.1f}s.")
        report(f"{category}: {label} (up to {remaining:.1f}s)")
        try:
            value = fn(*args, timeout=remaining, **kwargs)
        except Refuse as exc:
            raise Refuse(f"{category}: {label} failed after {time.monotonic() - began:.1f}s. {exc}") from None
        except (KeyError, TypeError, ValueError):
            raise Refuse(f"{category}: {label} returned invalid data after {time.monotonic() - began:.1f}s.") from None
        finished = time.monotonic()
        need(finished <= deadline, f"{category} discovery budget exhausted after {finished - started:.1f}s.")
        report(f"{category}: {label} completed in {finished - began:.1f}s")
        return value

    def tagged(row):
        need(isinstance(row, dict), "Restic returned invalid snapshot metadata.")
        tags = row.get("tags") or []
        need(isinstance(tags, list), "Restic returned invalid snapshot tags.")
        return category in tags

    need(category in CATEGORIES, "Unknown backup category.")
    need(0 < timeout <= 1800 and 0 < budget <= 3600, "Invalid discovery time limits.")
    if snapshot is not None:
        need(re.fullmatch(HEX, snapshot), "Supply the full lowercase Restic snapshot ID.")
        row = step("read exact snapshot metadata", host.snapshot, snapshot)
        need(tagged(row), f"The exact snapshot lacks the {category} tag.")
        if receipt is not None:
            need(recent(row, receipt), f"The exact {category} snapshot is outside the guarded backup interval.")
    else:
        rows = step("list category snapshot metadata", host.snapshots, category, latest=receipt is None)
        need(isinstance(rows, list) and all(tagged(row) for row in rows), "Restic returned a snapshot outside the requested category.")
        if receipt is not None:
            rows = [row for row in rows if recent(row, receipt)]
        elif rows:
            newest = max(map(snapshot_time, rows))
            rows = [row for row in rows if snapshot_time(row) == newest]
        need(rows, f"No {category} snapshot matches the selection.")
        need(len(rows) == 1, f"Multiple {category} snapshots match. Use a verified full snapshot ID.")
        snapshot = rows[0].get("id", "")
        need(isinstance(snapshot, str) and re.fullmatch(HEX, snapshot), "Restic returned an invalid full snapshot ID.")

    found = step("check exact archived paths", host.archive_paths, snapshot, required)
    need(required.issubset(found), f"The selected {category} snapshot is missing required archive files.")
    report(f"{category}: selector verified in {time.monotonic() - started:.1f}s")
    return snapshot


def system_path(value):
    path = PurePosixPath(value)
    need(path.is_absolute() and path != PurePosixPath("/") and ".." not in path.parts
         and str(path) == value, "Use the actual absolute System archive subtree.")
    return path
